"""Using an expert by the API (docs/design/documents.md, 11.4): the experts that who calls can use, one of
them, the documents they can read, one document with its text, its PDF, its original and a cited fragment,
the search without a model and the questions. The same functions as the pages (service.py, search.py,
access.py) and their rules: the chat closed by its dates, «no consta», the summary of a whole document, the
limit of the question and those of each anonymous visitor."""

from __future__ import annotations

import json

from django.conf import settings
from django.db.models import Prefetch
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404

from .. import access, app, governance, locate, service, textproc, visitors
from ..access import Identity, readable_documents
from ..app import project_experts
from ..models import Chunk, Collection, DocumentVersion
from ..ranges import ranged
from ..search import search as run_search
from ..texts import t
from ..views_manage import file_response
from . import schema
from .base import (CONTEXT, NOBODY, PEOPLE, TOKEN, ApiError, body, check_keys, endpoint, find_document, find_expert,
                   find_project, flag, not_found, ok, use_expert)

# The documents of a question to several experts at once (all those of the project, at most).
PROJECT_LIMIT = 500


def _scope_documents(who: Identity, collections: list[Collection], ids, limit: int = 50) -> list[int] | None:
    if not ids:
        return None
    try:
        wanted = [int(i) for i in ids][:limit]
    except (TypeError, ValueError):
        return []
    # Only documents of these collections that the identity can read (never trusted from the client).
    return list(readable_documents(who, collections).filter(pk__in=wanted).values_list("pk", flat=True)) or []


# The status of the errors of an answer (service.ask: the code of its error event).
ANSWER_STATUS = {"chat_closed": 409, "no_documents": 409, "quota_exhausted": 422, "busy": 503, "model_stopped": 503, "not_offered": 403,
                 "unavailable": 502}
# The quota that ran out, as LiteLLM 1.114.1 answers a budget that ran out (docs/design/custom-services.md, 4.7).
ANSWER_TYPES = {"quota_exhausted": "budget_exceeded"}


def _others(request, collection: Collection) -> int:
    """How many other experts of the project who calls can ask at once (not inside another web)."""
    caller = request.caller
    if caller.identity.channel == "widget" or not collection.has_documents:
        return 0
    return len(_experts(request, collection, "all")) - 1


@endpoint(GET="experts:read")
def experts_view(request):
    """The experts that who calls can use: there is no public directory, so without identifying oneself,
    none. A key, those of its project with «API access»; a token, those of its reach."""
    caller = request.caller
    identity = caller.identity
    if caller.kind == TOKEN:
        qs = governance.attach_projects(Collection.objects.experts().filter(
            scope="project", api_access=True, documents__current_version__isnull=False).distinct())
        found = []
        for c in governance.by_project_name(qs, "name"):
            if caller.reaches(c.project) and c.is_available:
                found.append(c)
    elif caller.kind in PEOPLE and not caller.origin:
        found = governance.by_project_name(governance.attach_projects(access.usable_collections(identity)), "name")
        if caller.program:
            found = [c for c in found if c.api_access]
    else:
        found = []
    if request.GET.get("project"):
        found = [c for c in found if request.GET["project"] in (c.project.id, c.project.ref)]
    return ok({"object": "list", "data": [schema.expert_json(c, manage=False) for c in found]})


# -- The bootstrap of the app of a collection, for a shell ---------------------------------------------------------

@endpoint(GET="experts:read")
def app_view(request, expert: str):
    """GET collections/{c}/app: what its app needs to be painted (documents/app.py, boot), which its component asks
    in its own page (pages.py) or in a shell, with the token of context of the person, or for anybody if it is
    public; never for a key, a token of management or another web: they are not a person in a page. With ?embed=1, as
    the frame of an expert inside the webs that it authorises (its own page with `frame`: pages.embed)."""
    from .. import embed

    caller = request.caller
    if caller.kind not in (CONTEXT, NOBODY) or caller.origin:
        raise not_found()
    collection = find_expert(request, expert)
    if flag(request, "embed"):
        if embed.embeddable(collection.slug) is None:
            raise not_found()
        data = app.boot(who=caller.identity, collection=collection, mode="embed")
        data["embed"] = {"origins": collection.origins(), "login": embed.can_embed_with_account(collection),
                         "loginUrl": ""}
        return ok(data)
    if access.visible_collection(caller.identity, collection.slug) is None:
        raise not_found()
    return ok(app.boot(who=caller.identity, collection=collection))


@endpoint(GET="experts:read")
def project_app_view(request, ref: str):
    """GET projects/{p}/app?page=new|my_documents: the bootstrap of the pages of a project that are not of a
    collection that the address names: a new expert, for who may create one, and «My documents» of the person (made
    at its first use), with those of the team for an owner or an editor of a shared project. Only for the person of a token of context."""
    from ..views_manage import LimitReached, require_creation
    from django.core.exceptions import PermissionDenied

    caller = request.caller
    if caller.kind == NOBODY and not caller.origin:
        raise ApiError(401, t("The context token of the person is missing."), "missing_token")
    if caller.kind != CONTEXT or caller.origin:
        raise ApiError(403, t("This route is of a person on the web, with their context token."), "not_allowed_for_token",
                       type="permission_error")
    project = find_project(request, ref)
    page = request.GET.get("page", "")
    if page == "new":
        try:
            require_creation(caller.person, project)
        except LimitReached as e:
            raise ApiError(409, str(e), "limit_reached") from None
        except (PermissionDenied, Http404) as e:
            raise ApiError(403, str(e) or t("You cannot create an expert in this project."), "forbidden") from None
        return ok(app.boot(who=caller.identity, project=project, page="new"))
    if page == "my_documents":
        mine = access.my_documents(caller.person, project)
        if mine is None:
            raise not_found()
        return ok(app.boot(who=caller.identity, collection=mine, team=access.team_documents(caller.person, project)))
    raise ApiError(400, t("«page»: new or my_documents."), "invalid_parameter")


# -- One expert and its documents -----------------------------------------------------------------------

def expert_get(request, ref: str):
    """GET experts/{e}: the expert. Who manages it, also its settings (and, with ?describe=true, the
    description of their form)."""
    from .manage import expert_form

    collection, manage = use_expert(request, ref)
    if manage:
        form = expert_form(request.caller, collection.project, instance=collection)
        data = schema.expert_json(collection, manage=True, form=form, others=_others(request, collection))
        if flag(request, "describe"):
            data["form"] = schema.describe(form)
        return ok(data)
    return ok(schema.expert_json(collection, manage=False, others=_others(request, collection)))


def documents_get(request, ref: str):
    """GET experts/{e}/documents: the documents that who calls can read; who manages it, all of them,
    with the state of their last version (and, with ?describe=true, the forms to add them)."""
    from ..forms import ImportForm, UploadForm

    collection, manage = use_expert(request, ref)
    if manage:
        # With the versions that are not superseded, newest first, in one query for the list (schema.document_json).
        docs = collection.documents.select_related("current_version", "collection").prefetch_related(
            Prefetch("versions", to_attr="live_versions", queryset=DocumentVersion.objects.exclude(
                status=DocumentVersion.Status.SUPERSEDED).order_by("-number")))
    else:
        docs = access.readable_documents(request.caller.identity, [collection]).select_related(
            "current_version", "collection")
    docs = list(docs.order_by("position", "title"))
    by = schema.uploaders(collection, docs)
    data = {"object": "list", "data": [{**schema.document_json(d, manage=manage), **by.get(d.pk, {})} for d in docs],
            "folders": sorted({d.folder for d in docs if d.folder}, key=str.lower)}
    if request.GET.get("experts") == "all":
        # The experts of the project that can be asked with this one, each with what who calls can read
        # (the tree of «All the experts of the project»; not inside another web).
        who = request.caller.identity
        experts = []
        for c in _experts(request, collection, "all"):
            readable = (access.readable_documents(who, [c]).select_related("current_version", "collection")
                        .order_by("position", "title"))
            experts.append({**schema.expert_json(c, manage=False),
                            "documents": [schema.document_json(d, manage=False) for d in readable]})
        data["experts"] = experts
    if manage and flag(request, "describe"):
        data["forms"] = {"upload": schema.describe(UploadForm(personal=collection.is_personal)),
                         "import": schema.describe(ImportForm())}
    return ok(data)


def document_get(request, ref: str, document: int):
    """GET experts/{e}/documents/{d}: a document and, if it is published, what the viewer shows. Who
    manages it, also its data and its versions."""
    from ..forms import DocumentForm, ReplaceForm
    from ..ingest import sync_versions

    collection, manage = use_expert(request, ref)
    if manage:
        sync_versions()
    doc = find_document(request, collection, document, manage)
    doc.touch()
    data = {**schema.document_json(doc, manage=manage), **schema.uploaders(collection, [doc]).get(doc.pk, {})}
    if doc.current_version is not None:
        data |= schema.content_json(doc)
    if manage:
        form = DocumentForm(instance=doc)
        if doc.current_version is not None:
            # What is doubtful in its conversion, what the AI did with it and its header and references (a batch of
            # «Documents»).
            data |= {"doubts": doc.current_version.doubts or [], "ai": doc.current_version.ai or {}, "batch": doc.batch,
                     "bibliography": doc.current_version.bibliography or {}}
        data |= {"settings": schema.values(form),
                 "versions": [schema.version_json(doc, v) for v in doc.versions.order_by("-number")]}
        if flag(request, "describe"):
            data["forms"] = {"document": schema.describe(form), "version": schema.describe(ReplaceForm())}
    return ok(data)


@endpoint(GET="experts:read")
def pdf_view(request, expert: str, document: int):
    """The PDF of the viewer, with Range; ?download=1, as «Download as PDF»."""
    collection, manage = use_expert(request, expert)
    doc = find_document(request, collection, document, manage)
    version = doc.current_version
    if version is None or not version.has_view_pdf:
        raise not_found(t("This document has no PDF."))
    download = request.GET.get("download") == "1"
    if download and not (collection.allow_download or manage):
        raise not_found(t("This document cannot be downloaded."))
    return ranged(request, version.view_pdf_path, f"{doc.slug}.pdf", inline=not download)


@endpoint(GET="experts:read")
def original_view(request, expert: str, document: int):
    """The file uploaded: to download where the expert lets; a PDF, also to see it."""
    collection, manage = use_expert(request, expert)
    doc = find_document(request, collection, document, manage)
    version = doc.current_version
    if not schema.original_allowed(doc, manage):
        raise not_found(t("The original of this document cannot be downloaded."))
    inline = version.is_pdf and (request.GET.get("download") != "1" or not collection.allow_download)
    if not inline and not (collection.allow_download or manage):
        raise not_found(t("The original of this document cannot be downloaded."))
    return file_response(version.original_path, f"{doc.slug}.{version.extension}", inline=inline)


@endpoint(GET="experts:read")
def assets_view(request, expert: str, document: int):
    """An image of the text of the published version (`?name=`), as its HTML names it (schema.assets_link)."""
    from .manage import asset_file

    collection, manage = use_expert(request, expert)
    doc = find_document(request, collection, document, manage)
    if doc.current_version is None:
        raise not_found(t("This document has no text."))
    return asset_file(request, doc.current_version)


@endpoint(GET="experts:read")
def chunk_view(request, expert: str, document: int, chunk: int):
    """A cited fragment: its text, its anchor, its page and its boxes in the PDF of the viewer."""
    collection, manage = use_expert(request, expert)
    doc = find_document(request, collection, document, manage)
    try:
        item = get_object_or_404(Chunk, pk=chunk, version_id=doc.current_version_id)
    except Http404:
        raise not_found(t("That fragment does not exist.")) from None
    return ok({"id": item.pk, "document_id": doc.pk, "anchor": item.anchor, "page": item.page,
               "text": textproc.plain(item.text), "boxes": item.boxes})


@endpoint(GET="experts:read")
def element_view(request, expert: str, document: int, element: str):
    """An element of the conversion of the published version (a paragraph, a title, a table, a picture), with
    the same answer as a fragment, to cite it without an index (docs/design/documents.md, 4.6)."""
    collection, manage = use_expert(request, expert)
    doc = find_document(request, collection, document, manage)
    found = locate.element(doc.current_version, element) if doc.current_version_id else None
    if found is None:
        raise not_found(t("That element does not exist."))
    return ok({"id": element, "document_id": doc.pk, "label": found["label"], "anchor": found["anchor"],
               "page": found["page"], "text": found["text"], "boxes": found["boxes"]})


# -- Searching and asking -------------------------------------------------------------------------------

def _experts(request, collection: Collection, wanted) -> list[Collection]:
    """The experts where a question or a search goes: this one, which leads, and those asked of the same
    project (a list of identifiers, or "all": every one that who calls can ask), never inside another web.
    One that who calls cannot use: 404, as in the web."""
    caller = request.caller
    if wanted in (None, [], ""):
        return [collection]
    if caller.identity.channel == "widget":
        raise not_found()
    available = [c for c in project_experts(caller.identity, collection)[1:]
                 if not caller.program or c.api_access]
    if wanted == "all":
        return [collection, *available]
    if not isinstance(wanted, list) or not all(isinstance(x, str) for x in wanted):
        raise ApiError(400, t("«experts» is a list of identifiers of experts, or \"all\"."), "invalid_body")
    by_id = {c.slug: c for c in available}
    missing = [x for x in wanted if x not in by_id and x != collection.slug]
    if missing:
        raise ApiError(404, t("That expert does not exist: {0}.", missing[0]), "not_found", param="experts")
    return [collection, *(by_id[x] for x in dict.fromkeys(wanted) if x in by_id)]


def admit(who: Identity, kind: str, slug: str) -> str:
    """An anonymous visitor who asks or searches: the message if they are over a limit of queve for the visitors;
    otherwise the event, counted (visitors.py, the limits of the documents). Who has an account, or a token of
    management, has no limits here."""
    if not who.anonymous or who.integration:
        return ""
    return visitors.admit(who.visitor, kind, slug)


def _documents(request, experts: list[Collection], ids) -> list[int] | None:
    if ids is not None and (not isinstance(ids, list) or not all(isinstance(i, int) for i in ids)):
        raise ApiError(400, t("«documents» is a list of document numbers."), "invalid_body")
    return _scope_documents(request.caller.identity, experts, ids, PROJECT_LIMIT if len(experts) > 1 else 50)


@endpoint(POST="experts:read")
def search_view(request, expert: str):
    """The search without a model: the fragments, with their links. A token searches, but does not ask."""
    collection, _ = use_expert(request, expert, asking=True)
    data = body(request)
    check_keys(data, ("query", "documents", "experts"))
    query = str(data.get("query", "")).strip()[: settings.DOCUMENTS_MAX_QUESTION]
    if not query:
        raise ApiError(400, t("«query» is missing: what is searched."), "invalid_body", param="query")
    who = request.caller.identity
    if message := admit(who, "search", collection.slug):
        raise ApiError(429, message, "rate_limited")
    experts = _experts(request, collection, data.get("experts"))
    documents = _documents(request, experts, data.get("documents"))
    if documents == []:
        raise not_found(t("None of those documents exists."))
    result = run_search(who, query, collections=experts, documents=documents)
    service.log_question(collection, who, "search", "answered" if result.main else "not_found")
    return ok({"query": query, "confident": result.confident, "reranked": result.reranked,
               "results": schema.sources(service.sources(result))})


def _event(event: dict) -> dict:
    if event.get("type") == "sources":
        return {**event, "sources": schema.sources(event["sources"])}
    return event


def _sse(events):
    for event in events:
        yield f"data: {json.dumps(_event(event), ensure_ascii=False)}\n\n"


@endpoint(POST="experts:read")
def ask_view(request, expert: str):
    """A question, with the history that the client keeps. With "stream": true, the events of the page by
    SSE (sources, delta, error, done); without it, one JSON with the answer. Who pays is that of the web: the
    project, from the part of who asks if they are a member, or from its public use if not."""
    if request.caller.kind == TOKEN:
        raise ApiError(403, t("A management token does not ask: there is no person to charge the cost to. Ask with the API "
                              "key of a member."), "not_allowed_for_token")
    collection, _ = use_expert(request, expert, asking=True)
    data = body(request)
    check_keys(data, ("question", "history", "documents", "experts", "stream"))
    question = str(data.get("question", "")).strip()
    history = data.get("history", [])
    if not isinstance(history, list):
        raise ApiError(400, t("«history» is a list of turns {role, content}."), "invalid_body", param="history")
    if message := service.question_error(question, history):
        raise ApiError(400, message, "invalid_question", param="question")
    who = request.caller.identity
    if message := admit(who, "ask", collection.slug):
        raise ApiError(429, message, "rate_limited")
    asked = _experts(request, collection, data.get("experts"))
    experts = [collection, *(c for c in asked[1:] if c.chat_open())] if len(asked) > 1 else asked
    documents = _documents(request, experts, data.get("documents"))
    if documents == []:
        if len(asked) > 1 and _documents(request, asked, data.get("documents")):
            raise ApiError(409, t("The experts of those documents have the chat closed now. You can go on searching them."), "chat_closed")
        raise not_found(t("None of those documents exists."))
    events = service.ask(who, service.Scope(collection, documents, experts if len(experts) > 1 else None),
                         question, service.clean_history(history))
    if data.get("stream"):
        response = StreamingHttpResponse(_sse(events), content_type="text/event-stream; charset=utf-8")
        response["Cache-Control"] = "no-store"
        response["X-Accel-Buffering"] = "no"
        return response
    answer, found, sources, query, reranked, usage = [], False, [], "", False, None
    for event in events:
        kind = event["type"]
        if kind == "error":
            code = event.get("code") or "unavailable"
            error = ApiError(ANSWER_STATUS.get(code, 502), event["message"], code,
                             type=ANSWER_TYPES.get(code, "invalid_request_error"))
            response = error.response()
            if code == "busy" or event.get("retry_after"):
                response["Retry-After"] = str(event.get("retry_after") or 60)
            return response
        if kind == "sources":
            sources, query, reranked = schema.sources(event["sources"]), event.get("query", ""), event.get("reranked", False)
        elif kind == "delta":
            answer.append(event["text"])
        elif kind == "done":
            found, usage = event.get("found", False), event.get("usage")
    return ok({"answer": "".join(answer), "found": found, "sources": sources, "query": query, "reranked": reranked,
               "usage": usage})
