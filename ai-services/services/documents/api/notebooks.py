"""The notebooks by the API (docs/design/notebooks.md, 10): those that the person uses in a project and a new one, a
notebook with its settings and its sharing, its conversations, its notes and its materials. Its sources are documents
of a collection, under collections/{c} (documents.md, 11.1), as its questions and its searches. A personal notebook is
only of its person; one of the project, of its members (docs/design/notebooks.md, 11): their token of context or their
key (without «API access», which is for the experts that others use); a token of management, which is nobody, does
not reach them (it has no permission notebooks:*), and from another web, nothing.

The forms of the web validate (NotebookForm, NoteForm) and notebooks.py applies, as in the app."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse


from .. import access, governance, notebooks
from ..forms import NoteForm, NotebookForm
from ..models import Collection, Conversation, Material, Note
from ..ranges import ranged
from ..texts import t
from . import schema
from .base import PEOPLE, ApiError, body, check_keys, endpoint, find_expert, find_project, flag, ok
from .manage import checked, invalid

READ, WRITE = "notebooks:read", "notebooks:write"


def _feature() -> None:
    if not notebooks.available():
        raise ApiError(404, t("The notebooks are not available in this service."), "feature_disabled")


def _not_found() -> ApiError:
    return ApiError(404, t("That notebook does not exist."), "not_found")


def _person(request):
    caller = request.caller
    if caller.kind not in PEOPLE or caller.origin:
        raise _not_found()
    return caller.person


def find_notebook(request, ref: str, *, manage: bool = False) -> Collection:
    """The notebook of the route, if who calls uses it (their token of context, or their key in its project): theirs, or
    one of the project; `manage`, also manage it (add sources, change its settings, delete it): 403 if they can only
    use it."""
    _feature()
    person = _person(request)
    collection = (Collection.objects
                  .filter(slug=ref, kind=Collection.Kind.NOTEBOOK).first())
    caller = request.caller
    if collection is None or not caller.reaches(collection.project):
        raise _not_found()
    if access.visible_collection(caller.identity, collection.slug) is None:
        raise _not_found()
    if manage and not access.can_manage(person, collection):
        raise ApiError(403, t("You cannot change this notebook.") if not collection.is_personal else
                       t("You can no longer change this notebook: the project does not let its members create notebooks."),
                       "forbidden")
    return collection


def _studio(request, collection: Collection) -> None:
    """Its notes and its materials: not for a member when the notebook of the project is shared with «Only the chat»."""
    if not notebooks.studio(request.caller.person, collection):
        raise ApiError(403, t("In this notebook the members only use the chat."), "forbidden")


def _makes(request, collection: Collection) -> None:
    """Generating materials: who manages a notebook of the project (or the author of a personal one) and, if its owner
    lets them, its members, their own."""
    if not notebooks.can_make(request.caller.person, collection):
        raise ApiError(403, t("In this notebook, whoever manages it generates the materials."), "forbidden")


def _errors(view):
    """The errors of notebooks.py, as those of the API."""
    import functools

    @functools.wraps(view)
    def inner(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except notebooks.NotebookError as e:
            raise ApiError(e.status, e.message, e.code, type=e.type) from e
        except notebooks.LimitReached as e:
            raise ApiError(409, str(e), "limit_reached") from e
    return inner


def _out(request, collection: Collection, status: int = 200, **headers) -> HttpResponse:
    form = NotebookForm(instance=collection, project=collection.project)
    person = request.caller.person
    manage = access.can_manage(person, collection)
    data = schema.notebook_json(collection, manage=manage, user=person, form=form)
    if flag(request, "describe"):
        data["form"] = schema.describe(form)
    return ok(data, status, **headers)


# -- The notebooks of a person in a project -------------------------------------------------------------------

def _summary(collection: Collection) -> str:
    """What its card says of it (the page «Notebooks» of the project): the summary of its overview, once it is ready,
    as plain text."""
    overview = collection.materials.filter(kind=Material.Kind.OVERVIEW, status=Material.Status.READY).first()
    return notebooks.plain(overview.result.get("summary", "")) if overview else ""


def _refusal(person, project) -> str:
    """Why the person cannot create a notebook in a project that offers them (their limit, members who no longer
    create), or nothing."""
    try:
        notebooks.require_creation(person, project)
    except PermissionDenied as e:
        return str(e)
    except Http404:
        pass
    return ""


@endpoint(GET=READ, POST=WRITE)
@_errors
def project_notebooks_view(request, ref: str):
    _feature()
    project = find_project(request, ref)
    person = _person(request)
    if request.method == "POST":
        notebooks.require_creation(person, project)
        data = body(request)
        form = NotebookForm(schema.form_data(NotebookForm(project=project), data), project=project)
        if flag(request, "validate"):
            return checked(form)
        if not form.is_valid():
            raise invalid("notebook", form)
        collection = notebooks.create(person, project, form)
        return _out(request, collection, 201, Location=schema.notebook_api(collection))
    found = notebooks.usable(person, project)
    member = access.by_member(person, project)
    offered = governance.offers(project, governance.NOTEBOOKS)
    creates = notebooks.can_create(person, project)
    data = {"object": "list", "data": [{**schema.notebook_json(c, manage=access.can_manage(person, c), user=person),
                                        "summary": _summary(c)} for c in found],
            "project": {"id": project.id, "address": project.ref, "name": project.name,
                        "active": project.is_active, "offered": offered, "personal": project.personal,
                        "audio": notebooks.audio_available(project),
                        "member_limit": settings.DOCUMENTS_MEMBER_MAX_NOTEBOOKS if member else None,
                        "member_limit_mb": getattr(settings, "MEMBER_STORAGE_MB", 100) if member else None,
                        "member_used_mb": schema.megabytes(access.member_bytes(person, project)) if member else None},
            "can_create": creates, "member": member, "refusal": _refusal(person, project) if offered and not creates else "",
            "members_create": governance.members_create(project, governance.NOTEBOOKS)}
    if flag(request, "describe") and data["can_create"]:
        data["form"] = schema.describe(NotebookForm(project=project))
    return ok(data)


# -- One notebook ----------------------------------------------------------------------------------------------

@endpoint(GET=READ, PATCH=WRITE, DELETE=WRITE)
@_errors
def notebook_view(request, notebook: str):
    if request.method == "GET":
        collection = find_notebook(request, notebook)
        notebooks.sync(collection)
        return _out(request, collection)
    collection = find_notebook(request, notebook, manage=True)
    person = request.caller.person
    if request.method == "DELETE":
        if request.headers.get("Queve-Confirm", "").strip() != collection.slug:
            raise ApiError(400, t("To delete it, the header «Queve-Confirm: {0}». Its sources, its conversations, its "
                                  "notes and its materials are deleted, and it cannot be undone.", collection.slug),
                           "confirmation_required")
        notebooks.delete(person, collection)
        return HttpResponse(status=204)
    data = body(request)
    current = NotebookForm(instance=collection, project=collection.project)
    form = NotebookForm(schema.form_data(current, data), instance=collection, project=collection.project)
    if flag(request, "validate"):
        return checked(form)
    if not form.is_valid():
        raise invalid("notebook", form)
    return _out(request, notebooks.save_settings(person, form))


@endpoint(GET=READ, PUT=WRITE)
@_errors
def sharing_view(request, notebook: str):
    """Whether the notebook is of the project, what its members see and whether they download its originals
    (docs/design/notebooks.md, 11). No longer sharing it deletes the conversations and the private notes of the
    others: with Queve-Confirm."""
    collection = find_notebook(request, notebook)
    if request.method == "GET":
        return ok(schema.sharing_json(collection, request.caller.person))
    person = request.caller.person
    if not notebooks.can_share(person, collection):
        raise ApiError(403, t("Only an owner of the project shares their notebooks with the members."), "forbidden")
    data = body(request)
    check_keys(data, ("scope", "view", "download", "materials"))
    scope = data.get("scope")
    if scope not in ("personal", "project"):
        raise ApiError(400, t("«scope» is personal or project."), "invalid_body", param="scope")
    view = data.get("view", collection.shared_view)
    download = data.get("download", collection.allow_download)
    materials = data.get("materials", collection.member_materials)
    for name, value in (("download", download), ("materials", materials)):
        if not isinstance(value, bool):
            raise ApiError(400, t("«{0}» is true or false.", name), "invalid_body", param=name)
    if (scope == "personal" and not collection.is_personal
            and request.headers.get("Queve-Confirm", "").strip() != collection.slug):
        raise ApiError(400, t("To stop sharing it, the header «Queve-Confirm: {0}». The conversations, the notes and the "
                              "private materials of the members in it are deleted, and it cannot be undone.",
                              collection.slug),
                       "confirmation_required")
    notebooks.share(person, collection, project=scope == "project", view=str(view), download=download,
                    materials=materials)
    return ok(schema.sharing_json(collection, person))


# -- Its conversations -----------------------------------------------------------------------------------------

@endpoint(GET=READ, DELETE=WRITE)
@_errors
def conversations_view(request, notebook: str):
    return conversations(request, find_notebook(request, notebook))


@endpoint(GET=READ, PUT=WRITE, DELETE=WRITE)
@_errors
def conversation_view(request, notebook: str, key: str):
    return conversation(request, find_notebook(request, notebook), key)


def _expert_of(request, expert: str) -> Collection:
    """An expert, for a person of its project: whoever uses a public one without being in it keeps theirs in the browser."""
    _person(request)
    collection = find_expert(request, expert)
    who = request.caller.identity
    if access.visible_collection(who, collection.slug) is None or collection.project_id not in who.project_ids():
        raise ApiError(404, t("That expert does not exist."), "not_found")
    return collection


# The same permission as to ask it: what is kept is only what the person has asked.
@endpoint(GET="experts:read", DELETE="experts:read")
@_errors
def expert_conversations_view(request, expert: str):
    return conversations(request, _expert_of(request, expert))


@endpoint(GET="experts:read", PUT="experts:read", DELETE="experts:read")
@_errors
def expert_conversation_view(request, expert: str, key: str):
    return conversation(request, _expert_of(request, expert), key)


def _conversations(request, collection: Collection):
    person = request.caller.person
    return Conversation.objects.filter(collection=collection, person=person.username if person is not None else "-")


def conversations(request, collection: Collection):
    """Those of the person in an expert or a notebook."""
    if request.method == "DELETE":
        _conversations(request, collection).delete()
        return HttpResponse(status=204)
    return ok({"object": "list", "data": [schema.conversation_json(c, messages=False) for c in _conversations(request, collection)]})


def conversation(request, collection: Collection, key: str):
    found = _conversations(request, collection).filter(key=key).first()
    if request.method == "PUT":
        data = body(request)
        check_keys(data, ("title", "messages"))
        saved, created = notebooks.save_conversation(request.caller.person, collection, key, data.get("title") or "", data.get("messages") or [])
        return ok(schema.conversation_json(saved), 201 if created else 200)
    if found is None:
        raise ApiError(404, t("That conversation does not exist."), "not_found")
    if request.method == "DELETE":
        found.delete()
        return HttpResponse(status=204)
    return ok(schema.conversation_json(found))


# -- Its notes -------------------------------------------------------------------------------------------------

def _note(request, collection: Collection, number: int) -> Note:
    note = notebooks.notes_of(request.caller.person, collection).filter(pk=number).first()
    if note is None:
        raise ApiError(404, t("That note does not exist."), "not_found")
    return note


@endpoint(GET=READ, POST=WRITE)
@_errors
def notes_view(request, notebook: str):
    collection = find_notebook(request, notebook)
    _studio(request, collection)
    person = request.caller.person
    if request.method == "GET":
        return ok({"object": "list", "data": [schema.note_json(n, person) for n in notebooks.notes_of(person, collection)]})
    data = body(request)
    check_keys(data, ("title", "text", "sources", "origin"))
    form = NoteForm({"title": data.get("title") or "", "text": data.get("text") or ""})
    if not form.is_valid():
        raise invalid("note", form)
    origin = data.get("origin") or Note.Origin.WRITTEN
    if origin not in Note.Origin.values:
        raise ApiError(400, t("«origin» is one of {0}.", ', '.join(Note.Origin.values)), "invalid_body", param="origin")
    note = notebooks.create_note(person, collection, title=form.cleaned_data["title"],
                                 text=form.cleaned_data["text"], sources=data.get("sources") or [], origin=origin)
    return ok(schema.note_json(note, person), 201, Location=f"{schema.notebook_api(collection)}/notes/{note.pk}")


@endpoint(GET=READ, PATCH=WRITE, DELETE=WRITE)
@_errors
def note_view(request, notebook: str, number: int):
    collection = find_notebook(request, notebook)
    _studio(request, collection)
    person = request.caller.person
    note = _note(request, collection, number)
    if request.method == "GET":
        return ok(schema.note_json(note, person))
    if not notebooks.note_editable(person, note):
        raise ApiError(403, t("This note is of the notebook: only whoever manages it changes it."), "forbidden")
    if request.method == "DELETE":
        note.delete()
        return HttpResponse(status=204)
    data = body(request)
    check_keys(data, ("title", "text"))
    form = NoteForm({"title": data.get("title", note.title) or "", "text": data.get("text", note.text) or ""})
    if not form.is_valid():
        raise invalid("note", form)
    notebooks.update_note(note, title=form.cleaned_data["title"], text=form.cleaned_data["text"])
    return ok(schema.note_json(note, person))


@endpoint(POST=WRITE)
@_errors
def note_source_view(request, notebook: str, number: int):
    """The note as a source of the notebook (a Markdown document, converted and indexed)."""
    collection = find_notebook(request, notebook, manage=True)
    _require_adding(collection)
    document = notebooks.note_to_source(request.caller.person, _note(request, collection, number))
    return ok(schema.document_json(document, manage=True), 201)


def _require_adding(collection: Collection) -> None:
    from ..views_manage import require_service

    try:
        require_service(collection.project, governance.NOTEBOOKS)
    except PermissionDenied as e:
        raise ApiError(403, str(e), "not_offered") from e


# -- Its materials ---------------------------------------------------------------------------------------------

def _material(request, collection: Collection, number: int) -> Material:
    material = notebooks.materials_of(request.caller.person, collection).filter(pk=number).first()
    if material is None:
        raise ApiError(404, t("That material does not exist."), "not_found")
    return material


@endpoint(GET=READ, POST=WRITE)
@_errors
def materials_view(request, notebook: str):
    collection = find_notebook(request, notebook)
    _studio(request, collection)
    person = request.caller.person
    if request.method == "GET":
        notebooks.sync(collection)
        return ok({"object": "list", "data": [schema.material_json(m, results=False, user=person)
                                              for m in notebooks.materials_of(person, collection)],
                   "kinds": schema.material_kinds(collection)})
    data = body(request)
    check_keys(data, ("kind", "options", "documents"))
    _makes(request, collection)
    _require_adding(collection)
    documents = data.get("documents")
    if documents is not None and (not isinstance(documents, list) or not all(isinstance(d, int) for d in documents)):
        raise ApiError(400, t("«documents» is a list of source numbers, or null for all of them."), "invalid_body",
                       param="documents")
    options = data.get("options") or {}
    if not isinstance(options, dict):
        raise ApiError(400, t("«options» is an object."), "invalid_body", param="options")
    kind = data.get("kind")
    if kind == Material.Kind.OVERVIEW:
        raise ApiError(400, t("The overview of the notebook is made by itself when its sources change."), "invalid_body", param="kind")
    material = notebooks.request(person, collection, str(kind or ""), options, documents or None)
    return ok(schema.material_json(material, user=person), 201,
              Location=f"{schema.notebook_api(collection)}/materials/{material.pk}")


@endpoint(GET=READ, DELETE=WRITE)
@_errors
def material_view(request, notebook: str, number: int):
    collection = find_notebook(request, notebook)
    _studio(request, collection)
    person = request.caller.person
    material = _material(request, collection, number)
    if request.method == "DELETE":
        if not notebooks.material_deletable(person, material):
            raise ApiError(403, t("This material is of the notebook: only whoever manages it deletes it."), "forbidden")
        notebooks.remove(person, material)
        return HttpResponse(status=204)
    notebooks.sync(collection)
    material.refresh_from_db()
    return ok(schema.material_json(material, user=person))


@endpoint(GET=READ)
@_errors
def material_audio_view(request, notebook: str, number: int):
    """The audio overview, in MP3, with Range (to move along it in the player)."""
    collection = find_notebook(request, notebook)
    _studio(request, collection)
    material = _material(request, collection, number)
    if not material.audio_path:
        raise ApiError(404, t("This material has no audio."), "not_found")
    try:
        return ranged(request, material.audio_path, f"resumen-{material.pk}.mp3",
                      inline=not flag(request, "download"), content_type="audio/mpeg")
    except Http404:
        raise ApiError(404, t("This material has no audio."), "not_found") from None


@endpoint(POST=WRITE)
@_errors
def material_source_view(request, notebook: str, number: int):
    """A text material as a source of the notebook."""
    collection = find_notebook(request, notebook, manage=True)
    _require_adding(collection)
    document = notebooks.material_to_source(request.caller.person, _material(request, collection, number))
    return ok(schema.document_json(document, manage=True), 201)

