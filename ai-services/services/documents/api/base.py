"""The pieces of the routes of the API of the experts and of the collections (docs/design/documents.md, 11):
the decorator of each route (the permission of a token for each method, who calls, the errors as JSON and
CORS) and finding the collection, the project and the document with the rules of the web. The same views
answer under experts/{e}, only for the experts, and under collections/{c}, for any kind (11.1). The errors
and the answers are those of the API of management (apitools.py): the shape of OpenAI's, with a stable code. Who calls,
the audit and the projects come from the context of the request of the SDK (service.route)."""

from __future__ import annotations

import contextvars
import functools
import json

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from queve_service import features

from .. import access, governance, ingest
from ..apitools import ApiError, SchemaError, check_keys, ok
from ..models import Collection, Document
from ..sdk import service
from ..texts import t
from ..views_manage import LimitReached
from . import callers, schema
from .callers import CONTEXT, KEY, NOBODY, PEOPLE, TOKEN

__all__ = ["ApiError", "ok", "check_keys", "endpoint", "body", "flag", "find_expert", "manages", "managed_expert",
           "use_expert", "find_document", "find_project", "CONTEXT", "KEY", "TOKEN", "NOBODY", "PEOPLE"]

# The status of the errors of the ingestion (ingest.IngestError.code); the others, 400.
INGEST_STATUS = {"limit_reached": 409, "invalid_status": 409}
CORS_HEADERS = "Content-Type, X-Queve-Embed, Range"
EXPOSED = "Content-Range, Accept-Ranges, Content-Length, Content-Disposition"


def not_found(message: str = "") -> ApiError:
    return ApiError(404, message or (t("That collection does not exist.") if schema.FAMILY.get() == schema.COLLECTIONS
                                     else t("That expert does not exist.")), "not_found")


def body(request) -> dict:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, t("The body is not valid JSON."), "invalid_json") from None
    if not isinstance(data, dict):
        raise ApiError(400, t("The body has to be a JSON object."), "invalid_json")
    return data


def flag(request, name: str) -> bool:
    """A query parameter that is true: ?describe=true, ?validate=true (also 1)."""
    return request.GET.get(name, "").lower() in ("1", "true")


# -- CORS: only the webs of the expert, without credentials --------------------------------------------

def cors_allowed(collection: Collection, origin: str) -> bool:
    """The webs that may embed the expert today (its widget: what is public approved, and the list of its
    webs) are those whose pages may call it, if it has «API access»."""
    return (features.enabled("documents_public") and access.rules(collection).available
            and access.rules(collection).public and collection.api_access and collection.public_approved
            and origin in collection.origins())


def preflight(request, ref: str) -> HttpResponse:
    origin = callers.foreign_origin(request)
    collection = Collection.objects.filter(slug=ref).first()
    if not features.enabled("documents") or not origin or collection is None or not cors_allowed(collection, origin):
        return not_found().response()
    response = HttpResponse(status=204)
    response["Access-Control-Allow-Origin"] = origin
    response["Access-Control-Allow-Methods"] = "GET, POST"
    response["Access-Control-Allow-Headers"] = CORS_HEADERS
    response["Access-Control-Max-Age"] = "600"
    response["Vary"] = "Origin"
    return response


def with_cors(request, response: HttpResponse) -> HttpResponse:
    origin = getattr(request, "cors_origin", "")
    if origin:
        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Expose-Headers"] = EXPOSED
        response["Vary"] = "Origin"
    return response


# -- Each route -----------------------------------------------------------------------------------------

def endpoint(**scopes):
    """A route of the API of the experts: the permission that a token needs for each method
    (GET="experts:read"…). A key, a token of context and nobody are checked by the view, with the rules of the
    web. The session of the portal does not count (callers.identify)."""
    def wrap(view):
        @csrf_exempt
        @functools.wraps(view)
        def inner(request, *args, **kwargs):
            # The same view under collections/{c}: the views name the collection of the route `expert`.
            family = schema.EXPERTS
            if "collection" in kwargs:
                family, kwargs["expert"] = schema.COLLECTIONS, kwargs.pop("collection")
            request.family = family
            reset = schema.FAMILY.set(family)
            try:
                return answer(request, *args, **kwargs)
            finally:
                schema.FAMILY.reset(reset)

        def answer(request, *args, **kwargs):
            if request.method == "OPTIONS" and "expert" in kwargs:
                return preflight(request, kwargs["expert"])
            if request.method not in scopes:
                response = ApiError(405, t("This route admits {0}.", ', '.join(scopes)), "method_not_allowed").response()
                response["Allow"] = ", ".join(scopes)
                return response
            if not features.enabled("documents"):
                return ApiError(404, t("The experts are not available in this service."), "feature_disabled").response()
            return routed(request, *args, **kwargs)

        # Without a permission for the context: a person (a key, a token of context) and nobody are checked by the
        # view with the rules of the web; only a token of management needs the permission of the method (ctx.may).
        @service.route(project="", keys=True)
        def routed(request, ctx, *args, **kwargs):
            if ctx.via == "management" and not ctx.may(scopes[request.method]):
                return ApiError(403, t("The token does not have the permission «{0}».", scopes[request.method]), "not_allowed_for_token",
                                type="permission_error").response()
            caller = callers.identify(request, ctx)
            request.caller, request.cors_origin = caller, ""
            schema.ORIGIN.set(request.build_absolute_uri("/").rstrip("/"))
            # Signed for an active member (queve signs links only for them: POST me/links); a visitor reads only
            # what is public, which needs none, and the administration gets the plain link.
            signs = (caller.kind == CONTEXT and ctx.role is not None and ctx.project.status == "active"
                     and governance.membership_status(ctx) == "active")
            links = schema.LINKS.set(functools.partial(callers.signed_link, caller=caller) if signs else None)
            current = governance.current.set(ctx)
            try:
                response = respond(request, caller, view, *args, **kwargs)
                if getattr(response, "streaming", False):
                    # A streamed answer (ask) is written after the view returns: with the same context of the request
                    # (who signs its links, governance.current), not the one that is reset here.
                    response.streaming_content = _within(contextvars.copy_context(), response.streaming_content)
                return response
            finally:
                governance.current.reset(current)
                schema.LINKS.reset(links)

        def respond(request, caller, view, *args, **kwargs):
            try:
                response = view(request, *args, **kwargs)
            except ApiError as e:
                response = e.response()
            except SchemaError as e:
                response = ApiError(400, str(e), "invalid_body").response()
            except LimitReached as e:
                response = ApiError(409, str(e), "limit_reached").response()
            except PermissionDenied as e:
                response = ApiError(403, str(e) or t("You do not have permission to do this."), "forbidden").response()
            except Http404:
                response = not_found(t("It does not exist.")).response()
            except ingest.IngestError as e:
                response = ApiError(INGEST_STATUS.get(e.code, 400), e.message, e.code).response()
            return with_cors(request, response)
        inner.api_methods = set(scopes)          # for the test against the OpenAPI (tests/openapi.py)
        return inner
    return wrap


def _within(context: contextvars.Context, chunks):
    """The chunks of a streamed answer, each one made in `context` (that of its request)."""
    iterator = iter(chunks)
    while True:
        try:
            yield context.run(next, iterator)
        except StopIteration:
            return


# -- The expert, the project and the document ------------------------------------------------------------

def find_expert(request, ref: str) -> Collection:
    """The collection of the route, if it is within the reach of who calls (a key, its project; a token, its
    project or its origin; another web, only if the expert authorises it): 404 otherwise, as in the web. Under
    experts/{e}, only an expert: any other kind is not found there, as in the pages."""
    caller = request.caller
    qs = Collection.objects
    if getattr(request, "family", schema.EXPERTS) == schema.EXPERTS:
        qs = qs.experts()
    collection = qs.filter(slug=ref).first()
    if collection is None or not caller.reaches(collection.project):
        raise not_found()
    caller.enter(collection.project)
    if caller.ctx is not None and caller.ctx.project is not None and caller.ctx.project.id == collection.project_id:
        # What who calls sees of it, with its storage (that of GET /projects/{id} does not say it).
        collection.project = caller.ctx.project
    if caller.origin:
        if not cors_allowed(collection, caller.origin):
            raise not_found()
        request.cors_origin = caller.origin
    return collection


def manages(caller, collection: Collection) -> bool:
    """A token, the experts of the project (not the personal ones); a person, those they manage in the
    web (access.can_manage). Never from another web, nor with the session of an embedded app."""
    if caller.kind == TOKEN:
        return not collection.is_personal and not access.rules(collection).private
    if caller.kind not in PEOPLE or caller.origin:
        return False
    return access.can_manage(caller.person, collection)


def _usable(caller, collection: Collection) -> bool:
    # A notebook (also one of the project) or «My documents»: the key of who uses it, without «API access»
    # (docs/design/notebooks.md, 10).
    if caller.program and not (collection.api_access or access.rules(collection).private):
        return False
    return access.visible_collection(caller.identity, collection.slug) is not None


def use_expert(request, ref: str, *, asking: bool = False) -> tuple[Collection, bool]:
    """The expert to use it, and whether who calls manages it. Who manages it reads it even without
    «API access» (that is managing it); to search and to ask (`asking`), the rules of the use."""
    caller = request.caller
    collection = find_expert(request, ref)
    manage = manages(caller, collection)
    if manage and not asking:
        return collection, True
    if not _usable(caller, collection):
        raise not_found()
    return collection, manage


def managed_expert(request, ref: str, *, change: bool = False) -> Collection:
    """The expert, for who manages it: 403 if who calls can only use it, 404 if not even that. A token
    changes nothing in a project that is not open."""
    caller = request.caller
    collection = find_expert(request, ref)
    if not manages(caller, collection):
        if _usable(caller, collection):
            raise ApiError(403, t("You do not manage this expert."), "forbidden")
        raise not_found()
    if change and caller.kind == TOKEN and not collection.project.is_active:
        raise ApiError(409, t("The project is not open: with a token it can only be read."), "invalid_status")
    return collection


def find_document(request, collection: Collection, number: int, manage: bool) -> Document:
    """A document of the expert: who manages it, any; otherwise, a published one that they can read."""
    if manage:
        qs = collection.documents.all()
    else:
        qs = access.readable_documents(request.caller.identity, [collection])
    document = qs.select_related("current_version", "collection").filter(pk=number).first()
    if document is None:
        raise not_found(t("That document does not exist."))
    return document


def find_project(request, ref: str):
    """The project of a route projects/{p}/experts, by its identifier or its name: for a person who can
    see it (a key, only its own), or a token that reaches it. 404 otherwise."""
    from queve_service import QueveError

    caller = request.caller
    if caller.kind not in (*PEOPLE, TOKEN) or caller.origin:
        raise not_found(t("That project does not exist."))
    ctx, found = caller.ctx, None
    if ctx.project is not None and ref in (ctx.project.id, ctx.project.ref):
        found = ctx.project
    else:
        try:
            found = ctx.within(ref).project
        except QueveError:
            found = None
    project = found
    if project is None or not caller.reaches(project):
        raise not_found(t("That project does not exist."))
    if caller.kind != TOKEN and not governance.can_view(caller.person, project):
        raise not_found(t("That project does not exist."))
    caller.enter(project)
    return project
