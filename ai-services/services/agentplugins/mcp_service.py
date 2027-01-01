"""Changes of the MCP servers of a project (docs/design/connectors.md), the same from the web and from the API of
management (mcp_api.py): saved, recorded and said by their events (the chat copies them). A project is its
identifier."""

from __future__ import annotations

from django.utils import timezone

from .models import McpServer
from .sdk import SERVERS as CONNECTORS
from .sdk import offers, service
from .service import audit_entry, author
from .texts import t

MAX_CONNECTORS = 10

__all__ = ["CONNECTORS", "MAX_CONNECTORS", "LimitReached", "delete", "offered", "save"]


def offered(project) -> bool:
    """Whether the project (a Project of the SDK) offers its MCP servers in its chat."""
    return offers(project, CONNECTORS)


class LimitReached(Exception):
    pass


def save(ctx, project_id: str, form, connector: McpServer | None = None) -> McpServer:
    """An MCP server created or changed (with the form already valid), and said to the services that use the MCP
    servers (the event mcp-server.changed: the chat copies it to LibreChat when it is used)."""
    if connector is None and McpServer.objects.filter(project_id=project_id).count() >= MAX_CONNECTORS:
        raise LimitReached(t("A project can have {0} MCP servers at most.", MAX_CONNECTORS))
    saved = form.save(commit=False)
    saved.project_id, saved.updated_at, saved.key = project_id, timezone.now(), form.cleaned_data["key"]
    if connector is None:
        saved.created_by = author(ctx)
    saved.save()
    audit_entry(ctx, "connectors." + ("edit" if connector else "create"), f"{project_id}/{saved.pk}", url=saved.url)
    service.emit("mcp-server.changed", project_id, {"server": saved.pk})
    return saved


def delete(ctx, project_id: str, connector: McpServer) -> None:
    """An MCP server of the project deleted, and said (mcp-server.deleted: the chat deletes its copy)."""
    pk, name = connector.pk, connector.slug
    connector.delete()
    audit_entry(ctx, "connectors.delete", f"{project_id}/{pk}")
    service.emit("mcp-server.deleted", project_id, {"server": pk, "name": name})
