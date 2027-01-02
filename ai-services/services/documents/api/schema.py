"""From the experts, their documents and their versions to the JSON of the API (docs/design/documents.md,
11.4 and 11.5), and from the JSON of a request to the data of the forms of the web, which stay the validators. The
links are absolute: those of the viewer of queve (`url`) and those of the API itself."""

from __future__ import annotations

import re
from contextvars import ContextVar

from django.conf import settings
from django.utils import timezone

from queve_service import QueveError, features

from .. import access, forms_json, governance, search, service, storage, textproc
from ..models import Collection, Document, DocumentVersion, Visibility
from ..texts import t

API = "/api/queve/v1/"
# The fields of the forms that are not settings: the conditions, accepted only once.
NOT_SETTINGS = ("accept_terms",)
# The address of the service as who calls reached it (base.endpoint sets it in each request): the links
# work in a test server or in portal-dev too. Without a request, PUBLIC_URL.
ORIGIN: ContextVar[str] = ContextVar("api_origin", default="")
# The family of routes by which the request came (base.endpoint sets it): the same views answer under
# experts/{e} and under collections/{c}, and the links of the API follow the one used (docs/design/documents.md,
# 11.1). Without a request, the experts.
EXPERTS, COLLECTIONS = "experts", "collections"
FAMILY: ContextVar[str] = ContextVar("api_family", default=EXPERTS)
# Who signs the links to the files (base.endpoint sets it for who calls with a token of context, callers.signed_link):
# the browser asks for them by itself, without the header. Without it, the links as they are.
LINKS: ContextVar = ContextVar("api_links", default=None)
# The pages almost without text that the conversion found (ingest.py), to lead to them.
EMPTY_PAGES = re.compile(r"^(?:Páginas casi sin texto|Pages with almost no text): ([\d, ]+)")


def absolute(url: str) -> str:
    return (ORIGIN.get() or getattr(settings, "PUBLIC_URL", "")) + url if url.startswith("/") else url


def file_link(path: str) -> str:
    """A link to a file of the API (the original, the PDF, the audio), signed for who calls if it has to be (LINKS)."""
    signer = LINKS.get()
    return signer(path) if signer is not None else path


def assets_link(path: str):
    """How the HTML of a text names its images (its assets): the route `path` of the API (…/assets) with their
    name, signed once for who calls if it has to be (file_link: the signature is of the path, and the name goes in
    the query)."""
    from urllib.parse import quote

    base = absolute(file_link(path))
    joiner = "&" if "?" in base else "?"
    return lambda src: f"{base}{joiner}name={quote(src, safe='/')}"


def when(value):
    return timezone.localtime(value).isoformat() if value else None


def megabytes(n: int) -> float:
    return round(n / (1024 * 1024), 1)


def collection_api(collection: Collection) -> str:
    """Its route in the API, in the family of the request."""
    return f"{API}{FAMILY.get()}/{collection.slug}"


def document_api(document: Document) -> str:
    return f"{collection_api(document.collection)}/documents/{document.pk}"


# -- From a form to JSON, and back -----------------------------------------------------------------------

def values(form) -> dict:
    """The values of a form as the API gives them (those of forms_json.schema): the webs of the widget as a
    list."""
    out = {f["name"]: f["value"] for f in forms_json.schema(form) if f["name"] not in NOT_SETTINGS}
    if "embed_origins" in out:
        out["embed_origins"] = [o for o in str(out["embed_origins"]).splitlines() if o.strip()]
    return out


def form_data(form, body: dict, extra: tuple[str, ...] = ()) -> dict:
    """The data for a bound form: its current values (or its starting ones) and, over them, what is sent.
    Only its fields (and `extra`); null is empty."""
    from ..apitools import check_keys

    allowed = tuple(form.fields) + extra
    check_keys(body, allowed)
    data = {f["name"]: f["value"] for f in forms_json.schema(form)}
    for name, value in body.items():
        if name == "embed_origins" and isinstance(value, list):
            value = "\n".join(str(v) for v in value)
        data[name] = "" if value is None else value
    return data


def describe(form) -> list[dict]:
    """The description of a form, to paint it (?describe=true): forms_json.schema."""
    return forms_json.schema(form)


# -- The expert ------------------------------------------------------------------------------------------

def search_notes(collection: Collection) -> list[str]:
    """What its search does without, for who manages it."""
    return search.lacking(collection) if access.rules(collection).indexed else []


def expert_json(collection: Collection, *, manage: bool, form=None, others: int | None = None) -> dict:
    """An expert. Who manages it gets its settings (the values of `form`), what is public, whether it is
    the default of its project and the space; `others`: how many other experts of the project who calls
    can ask at once (`experts` in ask)."""
    project = collection.project
    body = {
        "id": collection.slug, "kind": collection.kind, "name": collection.name, "description": collection.description,
        "project": {"id": project.id, "address": project.ref, "name": project.name},
        "url": absolute(collection.get_absolute_url()), "api": collection_api(collection),
        "template": collection.template, "norms": collection.template == Collection.Template.NORMS,
        "personal": collection.is_personal, "has_documents": collection.has_documents, "answers": collection.answers,
        "chat_open": collection.chat_open(), "model": collection.model, "contact": service.said_contact(collection),
        "allow_download": collection.allow_download, "api_access": collection.api_access, "manage": manage,
    }
    if others is not None:
        body["other_experts"] = others
    if manage:
        origins = collection.origins()
        embed = None
        if collection.public_approved and origins and features.enabled("documents_public"):
            base = f"{getattr(settings, 'PUBLIC_URL', '')}/p/{project.id}/experts/{collection.slug}"
            embed = {"script": f"{base}/widget.js", "iframe": f"{base}/embed"}
        body |= {
            "settings": values(form) if form is not None else None,
            # wanted: whether its documents are public by default (a personal expert never is).
            "public": {"requested": collection.public_requested, "approved": collection.public_approved,
                       "embed": embed, "wanted": not collection.is_personal
                       and collection.default_visibility == Visibility.PUBLIC},
            "default": collection.is_default,
            "author": collection.author.display_name if collection.author else "",
            "space": {"used_mb": megabytes(storage.collection_bytes(collection)),
                      "project_mb": megabytes(storage.project_bytes(project)),
                      # «My documents»: the room of its person in the project; those of the team, that of all of it.
                      "limit_mb": settings.DOCUMENTS_MY_DOCUMENTS_MB if collection.is_processed
                      else project.storage_mb,
                      "max_file_mb": settings.DOCUMENTS_MAX_FILE_BYTES // (1024 * 1024)},
            "can_add": governance.offers(project, access.rules(collection).service or governance.EXPERTS)
            and project.is_active,
            "search_notes": search_notes(collection),
            "created_at": when(collection.created_at),
        }
    return body


# -- Its documents ---------------------------------------------------------------------------------------

def warnings(version: DocumentVersion) -> list[dict]:
    """The warnings of the conversion, with the pages they name."""
    out = []
    for text in version.warnings or []:
        found = EMPTY_PAGES.match(text)
        out.append({"text": text, "pages": [int(p) for p in found.group(1).replace(" ", "").split(",") if p]
                    if found else []})
    return out


def version_json(document: Document, v: DocumentVersion | None) -> dict | None:
    """A version, by its state: the conversion, the PDF of the viewer and the indexation."""
    if v is None:
        return None
    return {
        "number": v.number, "status": v.status, "status_label": t(v.get_status_display()), "error": v.error,
        "warnings": warnings(v), "file": v.original_name, "source": v.source_name, "converter": v.converter,
        "pages": v.pages, "created_at": when(v.created_at), "corrected": bool(v.corrected_markdown),
        "view_pdf": v.view_pdf_status or None, "view_pdf_error": v.view_pdf_error,
        "published": document.current_version_id == v.pk, "published_at": when(v.published_at),
        "api": f"{document_api(document)}/versions/{v.number}",
        "original": file_link(f"{document_api(document)}/versions/{v.number}/original") if v.original_path else None,
        "pdf": file_link(f"{document_api(document)}/versions/{v.number}/pdf") if v.has_view_pdf else None,
    }


def original_allowed(document: Document, manage: bool) -> bool:
    """The original of the published version: to download it where the expert lets (or for who manages
    it), and to see it if it is a PDF (views_public.original)."""
    v = document.current_version
    return bool(v and v.original_path) and (document.collection.allow_download or manage or v.is_pdf)


def document_json(document: Document, *, manage: bool) -> dict:
    collection, v = document.collection, document.current_version
    base = document_api(document)
    body = {
        "id": document.pk, "slug": document.slug, "title": document.title, "folder": document.folder,
        "url": absolute(document.get_absolute_url()) if v else None, "api": base, "published": v is not None,
        "kind": v.extension if v else None, "pages": v.pages if v else None, "in_force": document.in_force,
        "public": document.is_public, "version": v.number if v else None,
        "published_at": when(v.published_at) if v else None,
        "downloadable": bool(v and v.original_path) and (collection.allow_download or manage),
        "pdf": file_link(f"{base}/pdf") if v and v.has_view_pdf else None,
        "original": file_link(f"{base}/original") if original_allowed(document, manage) else None,
    }
    if manage:
        # In a list, prefetched (documents_get, LIVE_VERSIONS): not a query for each document.
        live = getattr(document, "live_versions", None)
        last = live[0] if live else None if live is not None else \
            document.versions.exclude(status=DocumentVersion.Status.SUPERSEDED).order_by("-number").first()
        body |= {"visibility": document.visibility or None, "effective_visibility": document.effective_visibility,
                 "position": document.position, "last": version_json(document, last)}
    return body


def repeal_json(one) -> dict:
    return {"document": {"id": one.document.pk, "title": one.document.title}, "by": {"id": one.by.pk, "title": one.by.title}, "quote": one.quote}


def uploaders(collection: Collection, documents: list[Document]) -> dict[int, dict]:
    """Who brought each document of the team, by its number: `uploaded_by`, their name, or "" if it is not known; and who corrected it the
    last, `corrected_by`. Of another collection, nothing."""
    if not access.rules(collection).managers:
        return {}
    first = dict(DocumentVersion.objects.filter(document__in=documents, number=1).values_list("document_id", "created_by"))
    corrected = dict(DocumentVersion.objects.filter(document__in=documents, corrected_at__isnull=False).order_by("corrected_at")
                     .values_list("document_id", "corrected_by"))
    subjects = {who for who in [*first.values(), *corrected.values()] if who}
    try:
        people = governance.people(subjects) if subjects else {}
    except QueveError:
        people = {}
    def name(who: str) -> str:
        return people[who].display_name if who in people else ""

    return {d.pk: {"uploaded_by": name(first.get(d.pk, "")), "corrected_by": name(corrected.get(d.pk, ""))} for d in documents}


def content_json(document: Document) -> dict:
    """What the viewer shows of the published version: its HTML, its index, its source and its norm."""
    version = document.current_version
    asset = assets_link(f"{document_api(document)}/assets")
    norm = {"rank": document.norm_rank, "body": document.norm_body,
            "approved_on": document.norm_approved_on.isoformat() if document.norm_approved_on else None,
            "published_in": document.norm_published_in, "modifies": document.norm_modifies,
            "repeals": document.norm_repeals} if document.is_norm else None
    return {
        "html": textproc.render(version.text, asset_url=asset), "outline": textproc.outline(version.text, 4),
        "official": document.is_norm or bool(document.source_url),
        "source": {"url": document.source_url, "fetched_at": when(document.source_fetched_at)}
        if document.source_url else None,
        "norm": norm,
    }


def review_json(version: DocumentVersion) -> dict:
    """A version with its text: the conversion, the correction and how it will be seen."""
    document = version.document
    asset = assets_link(f"{document_api(document)}/versions/{version.number}/assets")
    collection = document.collection
    return {**version_json(document, version), "markdown": version.text, "converted": version.markdown,
            "html": textproc.render(version.text, asset_url=asset) if version.text else "",
            "outline": textproc.outline(version.text, 3) if version.text else [],
            "editable": version.status in (DocumentVersion.Status.REVIEW, DocumentVersion.Status.PUBLISHED),
            "document": {"id": document.pk, "slug": document.slug, "title": document.title,
                         "url": absolute(document.get_absolute_url())},
            "collection": {"id": collection.slug, "kind": collection.kind, "name": collection.name,
                           "url": absolute(collection.get_absolute_url())},
            # The same, by its name of before, for the programs that read it.
            "expert": {"id": collection.slug, "name": collection.name, "url": absolute(collection.get_absolute_url())}}


def sources(items: list[dict]) -> list[dict]:
    """The sources of an answer or of a search, with the absolute link to the viewer of queve."""
    return [{**s, "url": absolute(s.get("url") or "")} for s in items]


# -- The notebooks (docs/design/notebooks.md, 7) ----------------------------------------------------------------

def notebook_api(collection: Collection) -> str:
    return f"{API}notebooks/{collection.slug}"


def notebook_json(collection: Collection, *, manage: bool, user=None, form=None) -> dict:
    """A notebook: its routes (its own, and those of its sources under collections/{c}), how its chat answers, its
    space, whether the audio overview is available, whether it is of the project and what the person does in it
    (docs/design/notebooks.md, 11); to who manages it, its settings."""
    from .. import notebooks
    from ..models import Material, Scope

    project = collection.project
    overview = collection.materials.filter(kind=Material.Kind.OVERVIEW).order_by("-created_at").first()
    body = {
        "id": collection.slug, "kind": collection.kind, "name": collection.name,
        "project": {"id": project.id, "address": project.ref, "name": project.name},
        "url": absolute(collection.get_absolute_url()), "api": notebook_api(collection),
        "documents": f"{API}collections/{collection.slug}/documents", "ask": f"{API}collections/{collection.slug}/ask",
        "search": f"{API}collections/{collection.slug}/search",
        "sources": collection.documents.count(), "sources_max": settings.DOCUMENTS_NOTEBOOKS_SOURCES_MAX,
        "has_documents": collection.has_documents, "chat_goal": collection.chat_goal,
        "answer_length": collection.answer_length, "model": collection.model,
        "audio": notebooks.audio_available(project), "audio_missing": notebooks.audio_missing(),
        "audio_waits": notebooks.audio_waits(), "manage": manage,
        "words_only": search.words_only(collection) if access.rules(collection).indexed else "",
        "can_add": manage and governance.offers(project, governance.NOTEBOOKS) and project.is_active,
        "scope": collection.scope,
        "sharing": ({"view": collection.shared_view, "download": collection.allow_download,
                     "materials": collection.member_materials}
                    if collection.scope == Scope.PROJECT else None),
        "can_share": bool(user) and notebooks.can_share(user, collection),
        "edits": bool(user) and notebooks.edits(user, collection),
        "can_make": bool(user) and notebooks.can_make(user, collection),
        "studio": bool(user) and notebooks.studio(user, collection),
        "overview": material_json(overview) if overview is not None else None,
        "created_at": when(collection.created_at),
        "space": {"used_mb": megabytes(storage.collection_bytes(collection)), "limit_mb": project.storage_mb,
                  "max_file_mb": settings.DOCUMENTS_MAX_FILE_BYTES // (1024 * 1024)},
    }
    if manage and form is not None:
        body["settings"] = values(form)
    return body


def sharing_json(collection: Collection, user) -> dict:
    """Whether a notebook is of the project, what its members see and whether they download the originals of its
    sources (docs/design/notebooks.md, 11)."""
    from .. import notebooks

    return {"scope": collection.scope, "view": collection.shared_view, "download": collection.allow_download,
            "materials": collection.member_materials,
            "can_share": notebooks.can_share(user, collection), "notebook": notebook_api(collection),
            "api": f"{notebook_api(collection)}/sharing"}


def _keeper(collection: Collection) -> str:
    return notebook_api(collection) if collection.kind == Collection.Kind.NOTEBOOK else f"{API}experts/{collection.slug}"


def conversation_json(conversation, *, messages: bool = True) -> dict:
    body = {"id": conversation.key, "title": conversation.title, "created_at": when(conversation.created_at),
            "updated_at": when(conversation.updated_at),
            "api": f"{_keeper(conversation.collection)}/conversations/{conversation.key}"}
    if messages:
        body["messages"] = conversation.messages
    return body


def note_json(note, user=None) -> dict:
    """A note: of the notebook, or private (of a member in a notebook of the project); and whether the person can
    change it."""
    from .. import notebooks

    return {"id": note.pk, "title": note.title, "text": note.text, "sources": sources(note.sources),
            "origin": note.origin, "document": note.document_id, "private": note.private,
            "editable": bool(user) and notebooks.note_editable(user, note), "created_at": when(note.created_at),
            "updated_at": when(note.updated_at), "api": f"{notebook_api(note.collection)}/notes/{note.pk}"}


def material_json(material, *, results: bool = True, user=None) -> dict:
    """A material of the panel «Studio»: its state and, when it is ready, its result with the sources it cites
    ([n] in its texts) and, for the audio overview, its file; whether it is private (of a member, in a notebook of the
    project) and whether the person can delete it."""
    from .. import notebooks

    base = f"{notebook_api(material.collection)}/materials/{material.pk}"
    body = {"id": material.pk, "kind": material.kind, "kind_label": t(material.get_kind_display()),
            "title": material.title, "status": material.status, "status_label": t(material.get_status_display()),
            "error": material.error, "options": {k: v for k, v in material.options.items() if k != "stale"},
            "partial": bool(material.options.get("partial")), "template": material.template,
            "created_at": when(material.created_at), "finished_at": when(material.finished_at), "api": base,
            "audio": file_link(f"{base}/audio") if material.audio_path else None, "private": material.private,
            "deletable": bool(user) and notebooks.material_deletable(user, material)}
    if results:
        body["result"] = material.result if material.status == "ready" else None
        body["sources"] = sources(material.sources)
    return body


def material_kinds(collection: Collection) -> list[dict]:
    """The materials that the panel «Studio» offers in this notebook, with their options."""
    from .. import notebook_prompts as prompts
    from .. import notebooks

    out = []
    for kind, template in prompts.TEMPLATES.items():
        if kind == "overview" or (kind == "audio" and not notebooks.audio_available(collection.project)):
            continue
        out.append({"kind": kind, "title": t(template.title), "options": list(template.options)})
    return out

