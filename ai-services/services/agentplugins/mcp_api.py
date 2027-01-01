"""The MCP servers of the chat of a project by the API of management (docs/design/custom-services.md, 4.15;
connectors.md): what its owners create in the web, with the same form and the same functions (mcp_service.py), copied
to the chat of the project. Off (FEATURE_AGENTPLUGINS), 404. The key of an MCP server is never given back. The routes
are those of the API of management (/api/queve/v1/projects/<ref>/connectors…), on the SDK (sdk.py), as those of the
skills (api.py)."""

from __future__ import annotations

from django.http import HttpResponse
from queve_service import MEMBER, QueveError, features
from queve_service.forms import errors_json, form_schema, form_text
from queve_service.http import check_keys, json_body, ok, require_open, when

from . import mcp_service as service
from .api import MANAGE
from .forms import McpServerForm, domains
from .models import McpServer
from .sdk import FEATURE
from .sdk import service as sdk
from .texts import t

CONNECTOR_FIELDS = ("name", "slug", "description", "url", "auth", "key")
CONNECTOR_EDITABLE = ("name", "slug", "description", "url", "auth")


def connector_json(c, manage: bool = True) -> dict:
    """An MCP server. Its address, only for who manages the project: it may carry a secret of the service in its
    query; every member sees where it sends the data (its domain)."""
    return {"id": c.pk, "name": c.name, "slug": c.slug, "description": c.description,
            **({"url": c.url} if manage else {}),
            "domain": c.domain, "auth": c.auth, "has_key": bool(c.key), "created_at": when(c.created_at),
            "updated_at": when(c.updated_at)}


def _described(request, manage: bool, form) -> dict:
    """With ?describe=true, for who manages the project, the fields of the form of an MCP server (a new one, or this
    one; its key, never), to paint them (queve_service.forms.form_schema)."""
    return {"form": form_schema(form)} if manage and request.GET.get("describe") == "true" else {}


def _connector_form(project_id: str, body: dict, connector=None):
    check_keys(body, CONNECTOR_FIELDS)
    current = {k: getattr(connector, k) for k in CONNECTOR_EDITABLE} if connector else {"auth": "none"}
    data = {k: form_text(body.get(k, current.get(k, ""))) for k in CONNECTOR_EDITABLE}
    data["key"] = form_text(body.get("key", ""))          # empty: the one it had stays (McpServerForm.clean)
    form = McpServerForm(data, instance=connector, project=project_id)
    if not form.is_valid():
        raise QueveError(400, t("Some fields are not valid."), "invalid_fields",
                         fields={"connector": errors_json(form)})
    return form


def _save_connector(ctx, project_id: str, form, connector=None):
    try:
        return service.save(ctx, project_id, form, connector)
    except service.LimitReached as e:
        raise QueveError(409, str(e), "limit_reached") from None


@sdk.route(GET=MEMBER, POST=MANAGE)
def connectors_view(request, ctx, ref: str):
    """GET: every member reads them, as the page of the MCP servers shows them, while the project offers them; who
    manages the project, always (`manage`)."""
    features.require(FEATURE)
    project = ctx.project_or_refusal()
    if request.method == "GET":
        manage = ctx.may(MANAGE)
        offered = service.offered(project)
        if not (offered or manage):
            raise QueveError(404, t("This project does not offer the MCP servers."), "not_found")
        return ok({"offered": offered, "domains": domains(),
                   "connectors": [connector_json(c, manage) for c in McpServer.objects.filter(project_id=project.id)],
                   "manage": manage, "not_offered": project.refusal(service.CONNECTORS),
                   "max_connectors": service.MAX_CONNECTORS, "open": project.is_active,
                   **_described(request, manage, McpServerForm(project=project.id))})
    require_open(project)
    saved = _save_connector(ctx, project.id, _connector_form(project.id, json_body(request)))
    return ok(connector_json(saved), 201)


@sdk.route(GET=MEMBER, PATCH=MANAGE, DELETE=MANAGE)
def connector_view(request, ctx, ref: str, connector_id: int):
    features.require(FEATURE)
    project = ctx.project_or_refusal()
    connector = McpServer.objects.filter(project_id=project.id, pk=connector_id).first()
    if connector is None:
        raise QueveError(404, t("That MCP server does not exist in the project."), "not_found")
    if request.method == "GET":
        manage = ctx.may(MANAGE)
        if not (service.offered(project) or manage):
            raise QueveError(404, t("That MCP server does not exist in the project."), "not_found")
        return ok({**connector_json(connector, manage),
                   **_described(request, manage, McpServerForm(instance=connector, project=project.id))})
    require_open(project)
    if request.method == "DELETE":
        service.delete(ctx, project.id, connector)
        return HttpResponse(status=204)
    saved = _save_connector(ctx, project.id, _connector_form(project.id, json_body(request), connector), connector)
    return ok(connector_json(saved))
