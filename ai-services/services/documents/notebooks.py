"""The notebooks (docs/design/notebooks.md): a collection of the sources of a person in a project, with a chat that cites
them, conversations kept in the server, notes, and a panel «Studio» that makes materials from the sources, as Gemini
Notebook. Under it, the same documents, ingestion, search and viewer as the experts (docs/design/documents.md, 2.5).

- Who creates them: the owners of a project that offers «Notebooks» and, if an owner lets them and the administration
  approves it, its members (governance.can_create). Personal: only their author uses and manages them.
- The notebooks of the project (docs/design/notebooks.md, 11): an owner shares one of theirs with all the members, as
  Gemini Notebook shares with its readers: they read its sources, its materials and its notes («The whole notebook») or
  only use its chat («Only the chat»), each one with their own conversations and private notes and, if the owner lets
  them, their own private materials, at their expense; they do not add sources. Its owners manage it, as an expert of
  the project.
- The sources are published as soon as they are converted, without the review (access.RULES).
- The materials are deferred jobs (documents/kinds.py: notebook-material and notebook-audio) with the parts the
  worker already has: "batch.run" for the model (structured output, notebook_prompts.py), and for the audio overview
  "speech.run" with the voices of the service and "speech.merge". They are paid by their person, from their part of
  the deferred quota of the project, as their conversions.
"""

from __future__ import annotations

import json
import logging
import re

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from queve_service import features

from . import access, db, governance, ingest, llm, service, storage
from .governance import record
from . import notebook_prompts as prompts
from .models import Chunk, Collection, Conversation, Document, Material, Note, Scope
from .texts import constants, t

log = logging.getLogger("documents.notebooks")

Kind = Collection.Kind
# The name of one that has none yet: that of the language of who creates it. Kept, it is known in any of them.
__getattr__ = constants(t, {
    "DEFAULT_NAME": "Untitled notebook",
})
DEFAULT_NAMES = ("Untitled notebook", "Cuaderno sin título")
# The two presenters of the audio overview: the voices of the service, never cloned (docs/design/notebooks.md, 9).
VOICES = {"A": "em_alex", "B": "ef_dora"}
AUDIO_NOTICE = ("Este resumen en audio está generado con inteligencia artificial a partir de las fuentes del cuaderno. "
                "Puede contener errores: compruébalo en las fuentes.")
# Materials that a person can be generating at once in a notebook (the overview, apart).
MAX_PENDING = 4
TEXT_KINDS = ("study_guide", "briefing", "faq", "timeline", "mind_map", "flashcards", "quiz")


class NotebookError(Exception):
    """What cannot be done, for the person, with a stable code for the API."""

    def __init__(self, message: str, code: str = "invalid_request", status: int = 400,
                 type: str = "invalid_request_error"):
        super().__init__(message)
        self.message, self.code, self.status, self.type = message, code, status, type


class LimitReached(PermissionDenied):
    """A member at their limit of notebooks (the API answers it with 409, limit_reached)."""


# -- The notebooks of a person ---------------------------------------------------------------------------------

def available() -> bool:
    return access.RULES[Kind.NOTEBOOK].available


def of_person(user, project):
    """The personal notebooks of a person in a project."""
    return Collection.objects.filter(project_id=project.id, kind=Kind.NOTEBOOK, created_by=user.username,
                                     scope=Scope.PERSONAL)


def usable(user, project) -> list[Collection]:
    """The notebooks that the person uses in a project, those of the project first: theirs and those of the project
    that they can open (one without sources, only who manages it)."""
    who = access.Identity(user, within=project.id)
    found = (Collection.objects
             .filter(Q(scope=Scope.PROJECT) | Q(created_by=user.username, scope=Scope.PERSONAL),
                     project_id=project.id, kind=Kind.NOTEBOOK)
             .order_by("-created_at"))
    found = [c for c in found if access.visible_collection(who, c.slug) is not None]
    return [c for c in found if not c.is_personal] + [c for c in found if c.is_personal]


def edits(user, collection: Collection) -> bool:
    """Who generates and deletes its materials and writes the notes of the notebook: in a personal one, its author (also
    when they no longer manage it: that is adding sources and changing its settings); in one of the project, who
    manages it."""
    if collection.is_personal:
        return governance.is_person(collection.created_by, user)
    return access.can_manage(user, collection)


def can_make(user, collection: Collection) -> bool:
    """Generating materials: who writes those of the notebook (edits) and, in one of the project shared with «The
    whole notebook» whose owner lets them, each member, their own private ones."""
    if edits(user, collection):
        return True
    return (not collection.is_personal and collection.member_materials and studio(user, collection)
            and access.is_member(access.Identity(user), collection))


def materials_of(user, collection: Collection):
    """The materials that the person sees: those of the notebook and their own private ones."""
    return collection.materials.filter(Q(private=False) | Q(created_by=governance.subject(user)))


def material_deletable(user, material: Material) -> bool:
    """A private material, its author; one of the notebook, who writes them (edits)."""
    if material.private:
        return governance.is_person(material.created_by, user)
    return edits(user, material.collection)


def studio(user, collection: Collection) -> bool:
    """Whether the person sees its sources, its materials and its notes, or only its chat (a member, when the notebook
    of the project is shared with «Only the chat»)."""
    return (collection.is_personal or collection.shared_view == Collection.SharedView.NOTEBOOK
            or access.can_manage(user, collection))


def can_share(user, collection: Collection) -> bool:
    """Sharing it with the members of the project, or no longer: an owner (or the administration) who manages it, in a
    project with members (not a personal one) that offers «Notebooks»; one already shared, also if the project no
    longer offers them, to stop sharing it. A member never shares theirs (sharing with other people, in the backlog:
    docs/backlog/notebooks.md, 10)."""
    project = collection.project
    return (collection.kind == Kind.NOTEBOOK and access.can_manage(user, collection)
            and governance.can_manage(user, project) and not project.personal and project.is_active
            and (governance.offers(project, governance.NOTEBOOKS) or not collection.is_personal))


def share(actor, collection: Collection, *, project: bool, view: str = Collection.SharedView.NOTEBOOK,
          download: bool = True, materials: bool = True) -> Collection:
    """Shares the notebook with the members of the project (`project`), with what they see, whether they download
    the originals of its sources and whether they generate their own materials; or no longer: it is again only of its
    author, and the conversations, the private notes and the private materials of the others in it are deleted."""
    if not can_share(actor, collection) or (project and collection.is_personal
                                            and not governance.offers(collection.project, governance.NOTEBOOKS)):
        raise NotebookError(t("Only an owner of the project shares their notebooks with the members, if the project offers "
                              "«Notebooks»."), "forbidden", 403)
    if view not in Collection.SharedView.values:
        raise NotebookError(t("«view» is one of {0}.", ', '.join(Collection.SharedView.values)), "invalid_body")
    was = collection.scope
    if not project:
        if was == Scope.PROJECT and not (collection.created_by and access.is_active_member(collection.created_by,
                                                                                             collection.project)):
            raise NotebookError(t("Whoever created this notebook is no longer in the project: leave it shared or delete it."),
                                "invalid_status", 409)
        with db.atomic():
            Collection.objects.filter(pk=collection.pk).update(scope=Scope.PERSONAL)
            if was == Scope.PROJECT:
                author = collection.created_by
                collection.conversations.exclude(person=author).delete()
                collection.notes.filter(private=True).exclude(created_by=author).delete()
                for material in collection.materials.filter(private=True).exclude(created_by=author):
                    remove(actor, material)
    else:
        Collection.objects.filter(pk=collection.pk).update(scope=Scope.PROJECT, shared_view=view, allow_download=download,
                                                           member_materials=materials)
    collection.refresh_from_db()
    record(actor, "documents.notebook.share", collection.slug, project=collection.project.id,
           scope=collection.scope, view=collection.shared_view, download=collection.allow_download,
           materials=collection.member_materials)
    return collection


def audio_available(project) -> bool:
    """The audio overview: with the speech jobs on and a project that offers «Speech» (docs/design/notebooks.md, 9)."""
    return features.enabled("jobs_speech") and governance.offers(project, governance.SPEECH)


def presenters() -> dict[str, str]:
    """The voice of each presenter: those of queve, or else the first two that the place says of its model of speech (JOBS_TTS_VOICES,
    as those of «Speech»); "" is the one by default of the model, where it says none."""
    said = getattr(settings, "JOBS_TTS_VOICES", None)
    names = [voice for voice, _ in said] if said is not None else list(VOICES.values())
    if set(VOICES.values()) <= set(names):
        return VOICES
    return {"A": "", "B": "", **dict(zip("BA", names * 2 if len(names) == 1 else names, strict=False))}


def audio_missing() -> str:
    """What «Studio» says where nothing reads aloud (no service of speech installed, or turned off): that the audio overview
    exists, and that this installation does not have it. "" where it may be offered."""
    return "" if features.enabled("jobs_speech") else t("The audio overview is not available in this installation: it has "
                                                        "no speech service.")


def audio_waits() -> str:
    """What «Studio» says of how long the audio overview takes, where the place says it of its model of speech (JOBS_TTS_WAITS: one that
    only makes it in a batch, in hours); "" where it does not."""
    return getattr(settings, "JOBS_TTS_WAITS", "")


def require_creation(user, project) -> None:
    """Creating a notebook: who can create in «Notebooks» (governance.can_create), and a member within their limit
    of notebooks (settings.DOCUMENTS_MEMBER_MAX_NOTEBOOKS)."""
    if not available() or not governance.can_view(user, project):
        raise Http404
    if not governance.can_create(user, project, governance.NOTEBOOKS):
        raise PermissionDenied(governance.creation_refusal(project, governance.NOTEBOOKS)
                               if not governance.can_manage(user, project)
                               else governance.refusal(project, governance.NOTEBOOKS)
                               or t("You cannot create notebooks here."))
    if access.by_member(user, project) and of_person(user, project).count() >= settings.DOCUMENTS_MEMBER_MAX_NOTEBOOKS:
        raise LimitReached(t("You already have {0} notebooks in this project, the maximum for each member. Delete one to "
                             "create another.", settings.DOCUMENTS_MEMBER_MAX_NOTEBOOKS))


def can_create(user, project) -> bool:
    try:
        require_creation(user, project)
    except (PermissionDenied, Http404):
        return False
    return True


def create(actor, project, form) -> Collection:
    """A new notebook from a valid NotebookForm: personal, of its author."""
    collection = form.save(commit=False)
    collection.project, collection.created_by = project, actor.username
    collection.kind, collection.scope = Kind.NOTEBOOK, Scope.PERSONAL
    collection.terms_accepted_at = timezone.now()
    collection.save()
    record(actor, "documents.notebook.create", collection.slug, project=collection.project_id)
    return collection


def save_settings(actor, form) -> Collection:
    collection = form.save()
    record(actor, "documents.notebook.update", collection.slug, fields=form.changed_data)
    return collection


def delete(actor, collection: Collection) -> None:
    """With its sources, conversations, notes and materials (their files go with the collection: signals.py)."""
    slug, project = collection.slug, collection.project
    for material in collection.materials.filter(status=Material.Status.PENDING).exclude(job_id=""):
        _cancel(material)
    collection.delete()
    record(actor, "documents.notebook.delete", slug, project=project.id)


# -- Conversations ---------------------------------------------------------------------------------------------

MESSAGE_KEYS = ("id", "role", "kind", "text", "sources", "status", "found", "error")
MAX_MESSAGES = 200
MAX_CONVERSATION_BYTES = 2_000_000


def clean_messages(messages) -> list[dict]:
    """The messages of a conversation as the app keeps them, with only their fields, each text cut."""
    if not isinstance(messages, list):
        raise NotebookError(t("«messages» is a list of messages."), "invalid_body")
    out = []
    for m in messages[-MAX_MESSAGES:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            raise NotebookError(t("Each message has «role» user or assistant."), "invalid_body")
        item = {k: m[k] for k in MESSAGE_KEYS if k in m}
        item["text"] = str(item.get("text") or "")[:40_000]
        if not isinstance(item.get("sources", []), list):
            item["sources"] = []
        out.append(item)
    if len(json.dumps(out, ensure_ascii=False).encode()) > MAX_CONVERSATION_BYTES:
        raise NotebookError(t("The conversation is too large: start another one."), "too_large")
    return out


def save_conversation(user, collection: Collection, key: str, title: str, messages) -> tuple[Conversation, bool]:
    from .models import conversation_key

    try:
        conversation_key(key)
    except Exception:  # noqa: BLE001 - a ValidationError of the regex
        raise NotebookError(t("The key of the conversation has between 4 and 40 letters, numbers or hyphens."),
                            "invalid_body") from None
    cleaned = clean_messages(messages)
    now = timezone.now()
    title = " ".join(str(title or "").split())[:200] or _title_of(cleaned)
    found, created = Conversation.objects.update_or_create(
        collection=collection, key=key, person=user.username,
        defaults={"title": title, "messages": cleaned, "updated_at": now},
        create_defaults={"title": title, "messages": cleaned, "updated_at": now, "created_at": now})
    return found, created


def _title_of(messages: list[dict]) -> str:
    first = next((m["text"].strip() for m in messages if m["role"] == "user" and m["text"].strip()), "")
    return (first[:57] + "…") if len(first) > 60 else first or t("Conversation")


# -- Notes -----------------------------------------------------------------------------------------------------

CITATION = re.compile(r"\s?\[\d+(?:\s*,\s*\d+)*\]")


def clean_sources(sources) -> list[dict]:
    """The sources that a note cites, with the shape of those of an answer (service.source), the text cut."""
    if not isinstance(sources, list):
        return []
    keys = ("n", "document", "section", "path", "page", "url", "chunk", "document_id", "text", "collection", "boxes")
    out = []
    for s in sources[:100]:
        if isinstance(s, dict):
            item = {k: s[k] for k in keys if k in s}
            item["text"] = str(item.get("text") or "")[:1500]
            out.append(item)
    return out


def notes_of(user, collection: Collection):
    """The notes that the person sees: those of the notebook and their own private ones."""
    return collection.notes.filter(Q(private=False) | Q(created_by=governance.subject(user)))


def note_editable(user, note: Note) -> bool:
    """A private note, its author; one of the notebook, who writes them (edits)."""
    if note.private:
        return governance.is_person(note.created_by, user)
    return edits(user, note.collection)


def create_note(actor, collection: Collection, *, title: str, text: str, sources=None,
                origin: str = Note.Origin.WRITTEN) -> Note:
    """A note of the notebook, or a private one of a member in a notebook of the project."""
    note = Note.objects.create(collection=collection, title=title.strip()[:200] or t("Note"), text=text[:100_000],
                               sources=clean_sources(sources or []), origin=origin, created_by=actor.username,
                               private=not edits(actor, collection))
    return note


def update_note(note: Note, *, title: str | None = None, text: str | None = None) -> Note:
    if title is not None:
        note.title = title.strip()[:200] or t("Note")
    if text is not None:
        note.text = text[:100_000]
    note.updated_at = timezone.now()
    note.save(update_fields=["title", "text", "updated_at"])
    return note


def without_citations(text: str) -> str:
    return CITATION.sub("", text)


MARKS = re.compile(r"(\*\*|__|`|^#+\s*)", re.M)


def plain(text: str) -> str:
    """A text of the model as plain text, for a card: without its citations nor the marks of Markdown."""
    return MARKS.sub("", without_citations(text)).strip()


def note_to_source(actor, note: Note) -> Document:
    """The note as a source of its notebook: a Markdown document, indexed and cited as any other (its citations are
    left out: they would point to nothing)."""
    if note.document_id and Document.objects.filter(pk=note.document_id).exists():
        raise NotebookError(t("This note is already a source of the notebook."), "invalid_status", 409)
    if not note.text.strip():
        raise NotebookError(t("The note is empty."), "invalid_status", 409)
    document = ingest.create_text(actor, note.collection, without_citations(note.text), note.title)
    note.document = document
    note.save(update_fields=["document"])
    return document


# -- The sources that the materials read -----------------------------------------------------------------------

def _readable(collection: Collection, user, documents=None):
    identity = access.Identity(user)
    docs = access.readable_documents(identity, [collection])
    if documents:
        docs = docs.filter(pk__in=list(documents))
    return identity, list(docs.order_by("position", "title", "pk"))


def material_input(collection: Collection, user, documents=None, limit: int | None = None) -> dict:
    """The fragments of the sources (all of them, or those marked) that a material reads, numbered as in the chat,
    within `limit` characters: if they do not fit, the same part of each source from its beginning, and `partial`."""
    limit = limit or settings.DOCUMENTS_NOTEBOOKS_MATERIALS_MAX_CHARACTERS
    identity, docs = _readable(collection, user, documents)
    by_doc: dict[int, list[Chunk]] = {d.pk: [] for d in docs}
    for chunk in (Chunk.objects.filter(version_id__in=[d.current_version_id for d in docs])
                  .select_related("document", "document__collection").order_by("seq")):
        by_doc[chunk.document_id].append(chunk)
    total = sum(len(c.text) for chunks in by_doc.values() for c in chunks)
    partial = total > limit
    if not partial:
        chosen = [c for d in docs for c in by_doc[d.pk]]
    else:
        # A fragment of each source in turn, from their beginning, while they fit: the same part of each one.
        taken: dict[int, list[Chunk]] = {d.pk: [] for d in docs}
        left, progress = limit, True
        while progress:
            progress = False
            for d in docs:
                rest = by_doc[d.pk][len(taken[d.pk]):]
                if rest and len(rest[0].text) <= left:
                    taken[d.pk].append(rest[0])
                    left -= len(rest[0].text)
                    progress = True
        chosen = [c for d in docs for c in taken[d.pk]]
    from .search import Hit, Result

    result = Result([Hit(c, 1.0) for c in chosen], confident=True, whole=True)
    sources = [{**s, "text": s["text"][:300]} for s in service.sources(result)]
    text = service.fragments_message(result, collection)
    return {"sources": sources, "text": text, "partial": partial,
            "documents": [{"id": d.pk, "title": d.title, "version": d.current_version_id} for d in docs]}


# -- Materials -------------------------------------------------------------------------------------------------

def _cancel(material: Material) -> None:
    job = governance.jobs().get(material.job_id)
    if job is not None and not job.is_final:
        governance.jobs().cancel(job.id)


def sync(collection: Collection) -> None:
    """Materials whose job ended without result (failed, cancelled, expired): failed, with its reason."""
    from datetime import timedelta

    pending = [m for m in collection.materials.filter(status=Material.Status.PENDING)
               if m.job_id or timezone.now() - m.created_at >= timedelta(minutes=1)]   # or its job is being made now
    jobs = governance.jobs().many(m.job_id for m in pending if m.job_id)
    for material in pending:
        job = jobs.get(material.job_id) if material.job_id else None
        if job is None or job.status in ("failed", "cancelled", "expired", "completed"):
            _fail(material, (job.error if job else "") or t("It could not be made."))


def _fail(material: Material, error: str) -> None:
    Material.objects.filter(pk=material.pk, status=Material.Status.PENDING).update(
        status=Material.Status.FAILED, error=error[:2000], finished_at=timezone.now())
    material.refresh_from_db()


def request(actor, collection: Collection, kind: str, options: dict | None = None, documents=None) -> Material:
    """A material of the panel «Studio», generated in a deferred job from the sources (all of them, or `documents`):
    of the notebook if who asks writes its materials (and always the overview); otherwise, private, of a member."""
    if kind not in prompts.TEMPLATES:
        raise NotebookError(t("«kind» is one of {0}.", ', '.join(prompts.TEMPLATES)), "invalid_body")
    if not collection.has_documents:
        raise NotebookError(service.NO_SOURCES, "no_documents", 409)
    project = collection.project
    if kind == Material.Kind.AUDIO and not audio_available(project):
        raise NotebookError(t("The audio overview needs the project to offer speech too."),
                            "not_offered", 403)
    if kind != Material.Kind.OVERVIEW and collection.materials.filter(
            status=Material.Status.PENDING, created_by=actor.username).exclude(kind=Material.Kind.OVERVIEW).count() >= MAX_PENDING:
        raise NotebookError(t("You already have {0} materials being generated in this notebook: wait until one of them "
                              "ends.", MAX_PENDING), "busy", 409)
    options = prompts.clean_options(kind, options or {})
    data = material_input(collection, actor, documents)
    if not data["sources"]:
        raise NotebookError(t("The sources chosen have no text yet."), "no_documents", 409)
    template = prompts.TEMPLATES[kind]
    material = Material.objects.create(
        collection=collection, kind=kind, title=t(template.title), options={**options, "partial": data["partial"]},
        sources=data["sources"], template=f"{kind}@{prompts.VERSION}", created_by=actor.username,
        private=kind != Material.Kind.OVERVIEW and not edits(actor, collection))
    try:
        _start(actor, collection, material, data["text"])
    except Exception:
        material.delete()
        raise
    return material


def _line(kind: str, options: dict, text: str) -> dict:
    """The request of a material to the model. Without reasoning, if the catalog of compute says so for its model: a
    model that reasons spends the max_tokens of the material and gives it cut (docs/design/notebooks.md, 8.4)."""
    model = settings.DOCUMENTS_NOTEBOOKS_MATERIALS_MODEL
    return {"custom_id": "line-0", "method": "POST", "url": "/v1/chat/completions",
            "body": {"model": model, "temperature": 0.4, "max_tokens": prompts.max_tokens(kind, options),
                     "response_format": prompts.response_format(kind),
                     **llm.without_reasoning(llm.NOTEBOOK_MATERIALS, model),
                     "messages": [{"role": "system", "content": prompts.instructions(kind, options)},
                                  {"role": "user", "content": text}]}}


def _start(actor, collection: Collection, material: Material, text: str) -> None:
    from queve_common.jobs import PartSpec

    from .governance import JobRefused

    kind, options = material.kind, material.options
    model = settings.DOCUMENTS_NOTEBOOKS_MATERIALS_MODEL
    line = _line(kind, options, text)
    tokens_in = len(json.dumps(line["body"]["messages"], ensure_ascii=False)) // 3
    tokens_out = line["body"]["max_tokens"]
    payer = ingest.ingest_payer(actor, collection)
    type_ = "notebook-audio" if kind == Material.Kind.AUDIO else "notebook-material"
    cost = [(model, "input", tokens_in), (model, "output", tokens_out)]
    if kind == Material.Kind.AUDIO:
        words = prompts.LENGTHS[options.get("length", "default")][1]
        cost.append(("tts", "text", words * 6 + len(AUDIO_NOTICE)))
    try:
        # The app shows it when it is ready (a silent type).
        job = governance.jobs().create(
            payer, type_, title=t("{0} of «{1}»", t(prompts.TEMPLATES[kind].title), collection.name),
            params={"material": material.pk}, cost=governance.cost(*cost),
            parts=[PartSpec(kind="batch.run", resource=model, input=json.dumps(line, ensure_ascii=False) + "\n",
                            units=tokens_in)])
    except JobRefused as e:
        if e.status == 422 or e.code in ("quota", "quota_exhausted", "quota_exceeded"):
            # The quota that ran out, as LiteLLM 1.114.1 answers a budget that ran out (custom-services.md, 4.7).
            raise NotebookError(e.message, "quota_exhausted", 422, "budget_exceeded") from e
        raise NotebookError(e.message, e.code,
                            429 if any(word in e.message.lower() for word in ("cuota", "límite", "quota", "limit")) else 409) from e
    Material.objects.filter(pk=material.pk).update(job_id=job.id)
    material.job_id = job.id


class NoAnswer(Exception):
    """The model answered nothing to a material: its request was refused, or its server failed."""


def _answer(output: bytes) -> dict:
    """The JSON of the answer of the model, from the output of a part "batch.run"."""
    line = next((json.loads(raw) for raw in output.decode("utf-8", "replace").splitlines() if raw.strip()), None)
    if not line or line.get("error"):
        message = ((line or {}).get("error") or {}).get("message") or t("the model did not answer")
        raise NoAnswer(message)
    body = (line.get("response") or {}).get("body") or {}
    content = (((body.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
    return parse_json(content)


def parse_json(content: str) -> dict:
    """The JSON object of an answer, also inside a block of code or with text around it."""
    try:
        value = json.loads(content)
    except ValueError:
        found = re.search(r"\{.*\}", content, re.S)
        try:
            value = json.loads(found.group(0)) if found else None
        except ValueError:
            value = None
    if not isinstance(value, dict):
        raise prompts.Invalid(t("the answer is not JSON"))
    return value


def material_of(job) -> Material | None:
    return Material.objects.select_related("collection").filter(pk=job.params.get("material")).first()


def script_done(job, part, output: bytes) -> list:
    """The answer of the model to a material: the result of a text material, or the script of an audio overview,
    whose parts of voice it returns (one per turn, with the voice of its presenter, after the notice that it is
    made with AI)."""
    from queve_common.jobs import PartSpec, paragraphs

    material = material_of(job)
    if material is None or material.status != Material.Status.PENDING:
        return []
    try:
        result = prompts.check(material.kind, _answer(output))
    except prompts.Invalid as e:
        _fail(material, t("The model did not give the material in the format asked for ({0}). Try again.", e))
        return []
    except NoAnswer as e:       # what the server says is for whoever runs the place, often in English
        log.warning("the model gave no answer to a material (%s): %s", material.kind, str(e)[:500])
        _fail(material, t("The model did not answer. Try again and, if it keeps happening, tell whoever administers this "
                          "site."))
        return []
    title = result.get("title") or t(prompts.TEMPLATES[material.kind].title)
    # Saved (only these columns) so that the sealed ones are encrypted (queve_service.fields: update() does not).
    material.result, material.title = result, title[:200]
    if material.kind != Material.Kind.AUDIO:
        material.status, material.finished_at = Material.Status.READY, timezone.now()
        material.save(update_fields=["result", "title", "status", "finished_at"])
        if material.kind == Material.Kind.OVERVIEW:
            _overview_ready(material, result)
        return []
    material.save(update_fields=["result", "title"])
    voices = presenters()
    specs = [PartSpec(kind="speech.run", resource="tts", input=AUDIO_NOTICE, units=len(AUDIO_NOTICE),
                      params={"voice": voices["B"]})]
    for turn in result["turns"]:
        for piece in paragraphs(turn["text"], settings.JOBS_SPEECH_PART_CHARACTERS):
            specs.append(PartSpec(kind="speech.run", resource="tts", input=piece, units=len(piece),
                                  params={"voice": voices[turn["speaker"]]}))
    return specs


def audio_done(job, output: bytes, seconds: float) -> None:
    """The audio overview, joined: into the files of its notebook, so that it stays when the job goes."""
    material = material_of(job)
    if material is None or material.status != Material.Status.PENDING:
        return
    relative = f"c{material.collection_id}/materials/m{material.pk}.mp3"
    storage.write(relative, output)
    material.audio_path, material.result = relative, {**material.result, "seconds": round(seconds, 1)}
    material.status, material.finished_at = Material.Status.READY, timezone.now()
    material.save(update_fields=["audio_path", "result", "status", "finished_at"])


def remove(actor, material: Material) -> None:
    if material.status == Material.Status.PENDING and material.job_id:
        _cancel(material)
    if material.audio_path:
        storage.remove(material.audio_path)
    material.delete()


# -- The overview of the notebook, made by itself ------------------------------------------------------------

def sources_changed(collection_id: int) -> None:
    """A source was published or removed: the overview of the notebook (its summary and three questions) is made
    again, as in Gemini Notebook. One at a time: if one is being made, it is made again when it ends."""
    collection = Collection.objects.filter(
        pk=collection_id, kind=Kind.NOTEBOOK).first()
    if collection is None or not available() or collection.author is None:
        return
    pending = collection.materials.filter(kind=Material.Kind.OVERVIEW, status=Material.Status.PENDING).first()
    if pending is not None:
        Material.objects.filter(pk=pending.pk).update(options={**pending.options, "stale": True})
        return
    if not collection.has_documents:
        collection.materials.filter(kind=Material.Kind.OVERVIEW).delete()
        return
    try:
        request(collection.author, collection, Material.Kind.OVERVIEW)
    except (NotebookError, ingest.IngestError) as e:
        log.info("overview of %s not made: %s", collection.slug, getattr(e, "message", e))


def _overview_ready(material: Material, result: dict) -> None:
    """Only the last overview stays; an untitled notebook takes the title that the model gives it; and if a source
    changed meanwhile, another one."""
    collection = material.collection
    collection.materials.filter(kind=Material.Kind.OVERVIEW, status__in=[Material.Status.READY,
                                                                         Material.Status.FAILED]) \
        .exclude(pk=material.pk).delete()
    # Without a title of its own (the model gave none, or copied that of the example), that of its first source.
    first = next((s.get("document") for s in material.sources if s.get("document")), "")
    title = ((result.get("title") or "").strip().strip("«»\"'") or first)[:200]
    if title and collection.name in DEFAULT_NAMES:
        Collection.objects.filter(pk=collection.pk, name__in=DEFAULT_NAMES).update(name=title)
    if material.options.get("stale"):
        db.on_commit(lambda: sources_changed(collection.pk))


# -- A material as a source ------------------------------------------------------------------------------------

def material_markdown(material: Material) -> str:
    """The text of a material, in Markdown and without its citations: to make a source of it."""
    r = material.result
    kind = material.kind
    if kind in ("study_guide", "briefing"):
        text = r.get("markdown", "")
    elif kind == "faq":
        text = "\n\n".join(f"## {i['question']}\n\n{i['answer']}" for i in r.get("items", []))
    elif kind == "timeline":
        rows = "\n".join(f"| {e['date']} | {e['event']} |" for e in r.get("events", []))
        people = "\n".join(f"- **{p['name']}**: {p['role']}" for p in r.get("people", []))
        text = (f"| Fecha | Hecho |\n|---|---|\n{rows}" if rows else "") + (f"\n\n## Personas\n\n{people}" if people else "")
    elif kind == "mind_map":
        def lines(node, depth):
            yield "  " * depth + f"- {node['label']}"
            for child in node.get("children", []):
                yield from lines(child, depth + 1)
        text = "\n".join(lines(r["root"], 0)) if r.get("root") else ""
    elif kind == "flashcards":
        text = "\n\n".join(f"**{c['front']}**\n\n{c['back']}" for c in r.get("cards", []))
    elif kind == "quiz":
        parts = []
        for n, q in enumerate(r.get("questions", []), start=1):
            options = "\n".join(f"{'**' if i == q['answer'] else ''}{chr(97 + i)}) {o}{'**' if i == q['answer'] else ''}"
                                for i, o in enumerate(q["options"]))
            parts.append(f"{n}. {q['question']}\n\n{options}\n\n{q.get('explanation', '')}")
        text = "\n\n".join(parts)
    elif kind == "overview":
        text = r.get("summary", "")
    else:
        text = "\n\n".join(f"**{t['speaker']}:** {t['text']}" for t in r.get("turns", []))
    return without_citations(text).strip()


def material_to_source(actor, material: Material) -> Document:
    if material.status != Material.Status.READY:
        raise NotebookError(t("The material is not ready yet."), "invalid_status", 409)
    text = material_markdown(material)
    if not text:
        raise NotebookError(t("The material is empty."), "invalid_status", 409)
    return ingest.create_text(actor, material.collection, text, material.title or t(material.get_kind_display()))
