"""Creating and managing experts by the API (docs/design/documents.md, 11.5): the experts of a project, a new
one, its settings, the default of the project, deleting it, its documents, their versions, the review of
the conversion and the publication. The forms of the web validate (by field, as the API of management gives
them) and the functions of changes.py and ingest.py apply: who calls can what they can in the web. The
ingestion is deferred: adding a document answers with its version «converting», and who automates asks for
its state until they can review it or publish it.

What is public is asked for, not approved: the approval stays in the web, because someone of the
administration has to read the documents."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.utils.datastructures import MultiValueDict
from ..apitools import errors_json

from queve_service import features

from .. import changes, governance, ingest, storage, textproc
from ..access import by_member, can_manage, managed_q, member_bytes, rules, usable_ids
from ..forms import (CollectionForm, DocumentForm, ImportForm, NotebookForm, PasteForm, ReplaceForm, ReviewForm,
                     UploadForm, clean_folder)
from ..models import Collection, DocumentVersion, Scope
from ..texts import t
from ..views_manage import require_creation, require_service, service_of
from . import schema, use
from .base import (PEOPLE, TOKEN, ApiError, body, check_keys, endpoint, find_document, find_expert,
                   find_project, flag, managed_expert, manages, not_found, ok)


def invalid(group: str, form) -> ApiError:
    return ApiError(400, t("Some fields are not valid."), "invalid_fields", fields={group: errors_json(form)})


def checked(form) -> HttpResponse:
    """?validate=true: what the form finds wrong, without saving (the notices while typing)."""
    valid = form.is_valid()
    return ok({"valid": valid, "fields": {} if valid else errors_json(form)})


def expert_form(caller, project, *, instance: Collection | None = None, data: dict | None = None):
    """The form of the web: a member who is not an owner sees fewer fields (always personal). A notebook, by
    collections/{c}, its own (docs/design/notebooks.md, 7)."""
    if instance is not None and instance.kind == Collection.Kind.NOTEBOOK:
        return NotebookForm(data, instance=instance, project=project)
    member = caller.kind != TOKEN and by_member(caller.person, project)
    return CollectionForm(data, instance=instance, project=project, member=member)


def _only_project(caller, data: dict) -> dict:
    """A token creates and keeps experts of the project: there is nobody whose personal one it would be."""
    if caller.kind != TOKEN:
        return data
    if data.get("scope", Scope.PROJECT) != Scope.PROJECT:
        raise ApiError(400, t("Some fields are not valid."), "invalid_fields", fields={"expert": {
            "scope": [t("With a token there are only experts of the project: a personal expert is of a person.")]}})
    return {**data, "scope": Scope.PROJECT}


def _expert_out(request, collection: Collection, status: int = 200, **headers) -> HttpResponse:
    form = expert_form(request.caller, collection.project, instance=collection)
    return ok(schema.expert_json(collection, manage=True, form=form), status, **headers)


# -- The experts of a project ---------------------------------------------------------------------------

def _can_create(caller, project) -> bool:
    if caller.kind == TOKEN:
        return project.is_active and governance.offers(project, governance.EXPERTS)
    try:
        require_creation(caller.person, project)
    except (PermissionDenied, Http404):
        return False
    return True


@endpoint(GET="experts:read", POST="experts:write")
def project_experts_view(request, ref: str):
    project = find_project(request, ref)
    if request.method == "POST":
        return create(request, project)
    caller = request.caller
    counted = Collection.objects.filter(project_id=project.id).annotate(
        n=Count("documents"), published=Count("documents", filter=Q(documents__current_version__isnull=False)))
    if caller.kind == TOKEN:
        found = list(counted.experts().filter(scope=Scope.PROJECT))
        ids = {c.pk for c in found}
    else:
        user = caller.person
        ids = set(usable_ids(caller.identity, project))
        usable = [c for c in counted.filter(pk__in=ids) if not caller.program or c.api_access]
        managed = [c for c in counted.filter(managed_q(user, project)) if can_manage(user, c)]
        found = list({c.pk: c for c in [*managed, *usable]}.values())
        ids = {c.pk for c in usable}
    found.sort(key=lambda c: c.name.lower())
    creates = _can_create(caller, project)
    member = caller.kind != TOKEN and by_member(caller.person, project)
    owner = caller.kind == TOKEN or governance.can_manage(caller.person, project)
    mb = schema.megabytes
    default = Collection.default_of(project)
    # Each one with whether who calls uses it (the cards of «Experts» of the project: those they use, and those they
    # manage) and how many documents it has: the drafts, only for who manages it.
    data = {"object": "list", "data": [{**schema.expert_json(c, manage=manages(caller, c)), "usable": c.pk in ids,
                                        "documents": c.n if manages(caller, c) else c.published} for c in found],
            "project": {"id": project.id, "address": project.ref, "name": project.name,
                        "active": project.is_active, "offered": governance.offers(project, governance.EXPERTS),
                        "limit_mb": project.storage_mb, "used_mb": mb(storage.project_bytes(project)) if owner else None,
                        "member_limit_mb": getattr(settings, "MEMBER_STORAGE_MB", 100) if member else None,
                        "member_used_mb": mb(member_bytes(caller.person, project)) if member else None,
                        "member_max": settings.DOCUMENTS_MEMBER_MAX_EXPERTS if member else None},
            "can_create": creates, "member": member, "manage": owner,
            "members_create": governance.members_create(project, governance.EXPERTS),
            "default": default.slug if default else None}
    if flag(request, "describe") and creates:
        # The page proposes it for the project, if it is shared. Who does not say it, by the API, gets a personal one.
        proposed = {} if project.personal or member else {"scope": Scope.PROJECT}
        data["form"] = schema.describe(CollectionForm(project=project, member=member, initial=proposed))
    return ok(data)


def create(request, project):
    """A new expert, through CollectionForm: its conditions are accepted with it (accept_terms)."""
    caller = request.caller
    if caller.kind == TOKEN:
        if not project.is_active:
            raise ApiError(409, t("The project is not open: with a token it can only be read."), "invalid_status")
        require_service(project)
    else:
        require_creation(caller.person, project)
    data = _only_project(caller, body(request))
    form = expert_form(caller, project, data=schema.form_data(expert_form(caller, project), data))
    if flag(request, "validate"):
        return checked(form)
    if not form.is_valid():
        raise invalid("expert", form)
    collection = changes.create_expert(caller.actor, project, form)
    return _expert_out(request, collection, 201, Location=schema.collection_api(collection))


@endpoint(PUT="experts:write")
def project_default_view(request, ref: str):
    """The expert by default of the project: {"expert": "<id>"}, or null for none."""
    project = find_project(request, ref)
    data = body(request)
    check_keys(data, ("expert",))
    wanted = data.get("expert")
    if wanted is not None and not isinstance(wanted, str):
        raise ApiError(400, t("«expert» is the identifier of an expert, or null."), "invalid_body", param="expert")
    actor = request.caller.actor
    if wanted is None:
        current = Collection.default_of(project)
        if current is not None:
            changes.set_default(actor, managed_expert(request, current.slug, change=True), False)
    else:
        collection = managed_expert(request, wanted, change=True)
        if collection.project_id != project.id:
            raise not_found()
        changes.set_default(actor, collection, True)
    default = Collection.default_of(project)
    return ok({"expert": default.slug if default else None})


# -- One expert ------------------------------------------------------------------------------------------

@endpoint(GET="experts:read", PATCH="experts:write", DELETE="experts:write")
def expert_view(request, expert: str):
    if request.method == "GET":
        return use.expert_get(request, expert)
    collection = managed_expert(request, expert, change=True)
    caller = request.caller
    if request.method == "DELETE":
        if request.headers.get("Queve-Confirm", "").strip() != collection.slug:
            raise ApiError(400, t("To delete it, the header «Queve-Confirm: {0}». Its documents are deleted and it cannot "
                                  "be undone.", collection.slug), "confirmation_required")
        changes.delete_expert(caller.actor, collection)
        return HttpResponse(status=204)
    project = collection.project
    data = _only_project(caller, body(request))
    form = expert_form(caller, project, instance=collection,
                       data=schema.form_data(expert_form(caller, project, instance=collection), data))
    if flag(request, "validate"):
        return checked(form)
    if not form.is_valid():
        raise invalid("expert", form)
    return _expert_out(request, changes.save_settings(caller.actor, form))


# -- Its documents ---------------------------------------------------------------------------------------

def _json(request) -> bool:
    return request.content_type == "application/json"


@endpoint(GET="experts:read", POST="experts:write")
def documents_view(request, expert: str):
    if request.method == "GET":
        return use.documents_get(request, expert)
    collection = managed_expert(request, expert, change=True)
    require_service(collection.project, service_of(collection))
    actor = request.caller.actor
    if _json(request):
        data = body(request)
        check_keys(data, ("url", "title", "text"))
        if "text" in data:
            documents = [_pasted(actor, collection, data)]
        else:
            form = ImportForm({"url": data.get("url") or "", "title": data.get("title") or ""})
            if not form.is_valid():
                raise invalid("import", form)
            documents = [ingest.import_url(actor, collection, form.cleaned_data["url"],
                                           title=form.cleaned_data["title"])]
    else:
        documents = _upload(request, collection, actor)
    return ok({"object": "list", "data": [schema.document_json(d, manage=True) for d in documents]}, 201)


def _pasted(actor, collection: Collection, data: dict):
    """A pasted text, as a Markdown document (docs/design/notebooks.md, 5): {"text", "title"}."""
    form = PasteForm({"text": data.get("text") or "", "title": data.get("title") or ""})
    if not form.is_valid():
        raise invalid("text", form)
    text, title = form.cleaned_data["text"], form.cleaned_data["title"]
    return ingest.create_text(actor, collection, text, title)


def _files(request) -> MultiValueDict:
    """The files of a form: those that it brings or, in `file`, those of queve that it names by `file_id` instead (ctx.files:
    only of who calls), read once it is known that a document may be so large."""
    if not request.POST.get("file_id"):
        return request.FILES
    named = request.queve.files.given(request)
    for file in named:
        ingest.check_file(file.name, file.size)
    return MultiValueDict({"file": [SimpleUploadedFile(f.name, f.read(), content_type=f.content_type) for f in named],
                           **{k: request.FILES.getlist(k) for k in request.FILES if k != "file"}})


def _upload(request, collection: Collection, actor) -> list:
    """One or several files (multipart, `file` repeated) with the data of UploadForm. With several, the
    title, the address and the source are each file's own. All of them fit, or none is added."""
    given = _files(request)
    files = given.getlist("file")
    if len(files) > 1 and any(request.POST.get(k) for k in ("title", "slug")) or len(files) > 1 and \
            given.getlist("source"):
        raise ApiError(400, t("With several files, without a title, an address or a source: each one takes its own."),
                       "invalid_body")
    forms = []
    for file in files or [None]:
        form = UploadForm(request.POST, MultiValueDict({"file": [file] if file else [],
                                                        "source": given.getlist("source")}),
                          personal=collection.is_personal)
        if not form.is_valid():
            raise invalid("upload", form)
        forms.append(form)
    for form in forms:
        ingest.check_file(form.cleaned_data["file"].name, form.cleaned_data["file"].size)
    ingest.check_count(collection, len(forms))
    ingest.check_space(collection, sum(f.cleaned_data["file"].size + (f.cleaned_data["source"].size
                                                                      if f.cleaned_data["source"] else 0)
                                       for f in forms))
    return [changes.upload(actor, collection, form.cleaned_data) for form in forms]


@endpoint(POST="experts:write")
def batch_view(request, expert: str):
    """Publish, move to a folder, make public or restricted, or remove several documents."""
    collection = managed_expert(request, expert, change=True)
    data = body(request)
    check_keys(data, ("action", "documents", "folder"))
    action, ids = data.get("action"), data.get("documents")
    if action not in changes.BATCH_ACTIONS:
        raise ApiError(400, t("«action» is one of {0}.", ', '.join(changes.BATCH_ACTIONS)), "invalid_body", param="action")
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise ApiError(400, t("«documents» is a list of document numbers."), "invalid_body", param="documents")
    results = changes.batch(request.caller.actor, collection, action, ids, clean_folder(data.get("folder")))
    return ok({"results": results})


@endpoint(PUT="experts:write")
def order_view(request, expert: str):
    """The order of the documents: those named, first, in that order."""
    collection = managed_expert(request, expert, change=True)
    data = body(request)
    check_keys(data, ("documents",))
    ids = data.get("documents")
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise ApiError(400, t("«documents» is a list of document numbers."), "invalid_body", param="documents")
    changes.set_order(request.caller.actor, collection, ids)
    return use.documents_get(request, expert)


@endpoint(POST="experts:write")
def copy_view(request, expert: str):
    """Documents of another collection of the project that who calls manages (their «My documents», another
    expert), copied with their conversion, without converting them again (docs/design/documents-service.md, 6). Never to those
    of the team: what somebody attached in their chat would be there as what was converted for all."""
    target = managed_expert(request, expert, change=True)
    if rules(target).managers:
        raise ApiError(403, t("The documents of the team only come from its batches."), "forbidden")
    require_service(target.project, service_of(target))
    data = body(request)
    check_keys(data, ("from", "documents"))
    ids = data.get("documents")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids):
        raise ApiError(400, t("«documents» is a list of document numbers."), "invalid_body", param="documents")
    source = Collection.objects.filter(slug=str(data.get("from") or ""), project_id=target.project_id).first()
    if source is None or source.pk == target.pk or not manages(request.caller, source):
        raise ApiError(404, t("You do not manage that collection in this project."), "not_found", param="from")
    documents = list(source.documents.filter(pk__in=ids).select_related("current_version"))
    if len(documents) != len(set(ids)):
        raise not_found(t("One of those documents does not exist."))
    ingest.check_count(target, len(documents))
    ingest.check_space(target, sum(d.current_version.original_size for d in documents if d.current_version))
    copies = [ingest.copy_to(request.caller.actor, d, target) for d in sorted(documents, key=lambda d: ids.index(d.pk))]
    return ok({"object": "list", "data": [schema.document_json(d, manage=True) for d in copies]}, 201)


# -- One document ----------------------------------------------------------------------------------------

@endpoint(GET="experts:read", PATCH="experts:write", DELETE="experts:write")
def document_view(request, expert: str, document: int):
    if request.method == "GET":
        return use.document_get(request, expert, document)
    collection = managed_expert(request, expert, change=True)
    doc = find_document(request, collection, document, manage=True)
    actor = request.caller.actor
    if request.method == "DELETE":
        ingest.remove_document(actor, doc)
        return HttpResponse(status=204)
    data = body(request)
    form = DocumentForm(schema.form_data(DocumentForm(instance=doc), data), instance=doc)
    if not form.is_valid():
        raise invalid("document", form)
    changes.update_document(actor, form)
    return use.document_get(request, expert, document)


@endpoint(GET="experts:write", POST="experts:write")
def repeals_view(request, expert: str):
    """The norms that another one of the expert seems to repeal, with the sentence; and what a person decides of one: that it is repealed
    (it is no longer used in the answers), or that it is in force, and nobody asks it again."""
    from .. import repeals

    collection = managed_expert(request, expert, change=request.method == "POST")
    found = repeals.of(collection)
    if request.method == "POST":
        data = body(request)
        check_keys(data, ("document", "by", "repealed"))
        one = next((r for r in found if r.document.pk == data.get("document") and r.by.pk == data.get("by")), None)
        if one is None or not isinstance(data.get("repealed"), bool):
            raise ApiError(400, t("«document» and «by» are of one of the norms that seem to be repealed, and «repealed» is true or false."), "invalid_body")
        changes.decide_repeal(request.caller.actor, one, data["repealed"])
        found = repeals.of(collection)
    return ok({"object": "list", "data": [schema.repeal_json(one) for one in found]})


@endpoint(POST="experts:write")
def versions_view(request, expert: str, document: int):
    """A new version: a file (multipart, with its source to index), or the web again (JSON, with `url`;
    without it, its official source)."""
    collection = managed_expert(request, expert, change=True)
    require_service(collection.project, service_of(collection))
    doc = find_document(request, collection, document, manage=True)
    if _json(request):
        data = body(request)
        check_keys(data, ("url",))
        form = ReplaceForm({"url": data.get("url") or doc.source_url})
    else:
        form = ReplaceForm(request.POST, _files(request))
    if not form.is_valid():
        raise invalid("version", form)
    changes.new_version(request.caller.actor, doc, form.cleaned_data)
    version = doc.versions.order_by("-number").first()
    return ok(schema.review_json(version), 201, Location=f"{schema.document_api(doc)}/versions/{version.number}")


def _version(request, expert: str, document: int, number: int, *, change: bool = False) -> DocumentVersion:
    collection = managed_expert(request, expert, change=change)
    doc = find_document(request, collection, document, manage=True)
    version = (DocumentVersion.objects.select_related("document__collection")
               .filter(document=doc, number=number).first())
    if version is None:
        raise not_found(t("That version does not exist."))
    return version


@endpoint(GET="experts:read", PATCH="experts:write")
def version_view(request, expert: str, document: int, number: int):
    """The state of a version (the conversion, the PDF and the indexation) and its text; PATCH, the
    corrected text."""
    if request.method == "GET":
        ingest.sync_versions()
        return ok(schema.review_json(_version(request, expert, document, number)))
    version = _version(request, expert, document, number, change=True)
    data = body(request)
    check_keys(data, ("markdown",))
    if version.status not in (DocumentVersion.Status.REVIEW, DocumentVersion.Status.PUBLISHED):
        raise ApiError(409, t("This version cannot be corrected now."), "invalid_status")
    form = ReviewForm({"markdown": data.get("markdown") or ""})
    if not form.is_valid():
        raise invalid("version", form)
    ingest.save_correction(request.caller.actor, version, form.cleaned_data["markdown"])
    version.refresh_from_db()
    return ok(schema.review_json(version))


@endpoint(POST="experts:write")
def preview_view(request, expert: str, document: int, number: int):
    """The text as it will be seen, with the renderer of the published one, without saving it."""
    version = _version(request, expert, document, number)
    data = body(request)
    check_keys(data, ("markdown",))
    markdown = str(data.get("markdown") or "")[:2_000_000]
    asset = schema.assets_link(f"{schema.document_api(version.document)}/versions/{number}/assets")
    return ok({"html": textproc.render(markdown, asset_url=asset),
               "outline": textproc.outline(markdown, 3)})


@endpoint(POST="experts:write")
def publish_view(request, expert: str, document: int, number: int):
    """Publish it: its fragments are indexed in a deferred job («indexing»), and when it ends it is the
    published version, at the same address."""
    version = _version(request, expert, document, number, change=True)
    ingest.publish(request.caller.actor, version)
    version.refresh_from_db()
    return ok(schema.review_json(version))


@endpoint(GET="experts:read")
def version_file_view(request, expert: str, document: int, number: int, what: str = "original"):
    """The original or the PDF of the viewer (with Range) of any version, to review it before publishing."""
    from ..ranges import ranged
    from ..views_manage import file_response

    version = _version(request, expert, document, number)
    doc = version.document
    if what == "assets":
        return asset_file(request, version)
    if what == "pdf":
        if not version.has_view_pdf:
            raise not_found(t("This version has no PDF."))
        return ranged(request, version.view_pdf_path, f"{doc.slug}-v{number}.pdf", inline=True)
    if not version.original_path:
        raise not_found(t("This version no longer has its original."))
    return file_response(version.original_path, version.original_name, inline=True)


def asset_file(request, version):
    """An image of the text of a version (`?name=`, as its HTML names it: schema.assets_link)."""
    from ..views_manage import file_response

    name = request.GET.get("name", "")
    if not version.assets_dir or not name or name.startswith("/") or ".." in name.split("/"):
        raise not_found(t("That image does not exist."))
    return file_response(f"{version.assets_dir}/{name}", name.rsplit("/", 1)[-1], inline=True)


# -- What is public: the administration approves it, in the web and here -----------------------------

@endpoint(POST="experts:approve")
def public_view(request, expert: str):
    """{"decision": "approve" | "reject"}: what is public of the expert (and its embedding with an
    account), approved or taken back. Only the administration: its token of context (the app), a key of one of its
    people, or a token of the administration with experts:approve (docs/design/documents.md, 11.5)."""
    if not features.enabled("documents_public"):
        raise ApiError(404, t("What is public of the experts is not available in this service."), "feature_disabled")
    caller = request.caller
    collection = find_expert(request, expert)
    if caller.kind in PEOPLE and not caller.origin and not caller.person.is_staff:
        raise ApiError(403, t("The administrators approve what is public."), "forbidden")
    if caller.kind not in (*PEOPLE, TOKEN) or caller.origin:
        raise not_found()
    data = body(request)
    check_keys(data, ("decision",))
    decision = data.get("decision")
    if decision not in ("approve", "reject"):
        raise ApiError(400, t("«decision» is approve or reject."), "invalid_body", param="decision")
    changes.decide_public(caller.actor, collection, decision == "approve")
    collection.refresh_from_db()
    return _expert_out(request, collection)
