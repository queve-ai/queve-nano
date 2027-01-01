"""The MCP servers of each project in LibreChat (docs/design/connectors.md, 3): MCP servers of the
technical author of the project (librechat.py), shared as readers with the group of the project while
it offers them. LibreChat only accepts remote servers created by users, and only in the domains of
mcpSettings.allowedDomains (CONNECTOR_DOMAINS). The servers are those of agentplugins (plugins.py), and their keys,
which agentplugins gives only to the chat, are asked only when a server changes (its revision)."""

from __future__ import annotations

import unicodedata

from queve_common.texts import speaking

from chat.integration import api, mongo

from . import librechat as chat
from . import plugins
from .texts import t

READER = "mcpServer_viewer"


def title(name: str) -> str:
    """LibreChat takes only letters, numbers and spaces in the title of a server: without accents."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    with speaking(""):          # in the language of the installation: LibreChat has one title for everybody
        return " ".join("".join(c if c.isalnum() or c == " " else " " for c in plain).split())[:60] or t("MCP server")


def config(server: plugins.Server, key: str = "") -> dict:
    """The server in LibreChat, with its key (key: "" without one)."""
    data = {"type": "streamable-http", "url": server.url, "title": title(server.name),
            "description": server.description}
    if key:
        data["apiKey"] = {"key": key, "source": "admin", "authorization_type": "bearer"}
    return data


def digest(server: plugins.Server) -> str:
    """What was copied of a server: its configuration without its key, and its revision, which changes with its key."""
    return chat.digest({"config": config(server), "revision": server.revision})


def share(author: dict, chat_id: str, group: str, on: bool) -> None:
    api.call(author, "PUT", f"/api/permissions/mcpServer/{chat_id}", json={
        "updated": [{"type": "group", "id": group, "accessRoleId": READER}] if on else [],
        "removed": [] if on else [{"type": "group", "id": group}], "public": False})


def sync_connectors(project, state, plugin: plugins.Plugin | None = None) -> None:
    """The MCP servers of the project, created and updated by its author and shared with its group
    while the project offers them (librechat.sync_project, before the agents)."""
    from . import access

    if not plugins.on():
        return
    offered = access.info(project).offers(access.CONNECTORS)
    servers = list((plugin or plugins.of(project)).servers)
    copies = plugins.copies(project, plugins.SERVER)
    # A copy of a server that agentplugins no longer has (its event mcp-server.deleted did it, unless it went
    # otherwise).
    for item in set(copies) - {str(s.pk) for s in servers}:
        remove(project, item)
    if not servers and not state.connectors_shared:
        return
    group = chat.ensure_group(state)
    author = mongo.tech_user(chat.author_name(project), chat.AUTHOR_ROLE)
    # What LibreChat has: a server deleted there is made again, although it did not change in the portal
    # (docs/design/skills.md, 3.3).
    there = chat.snapshot([project]).servers if servers else set()
    for server in servers:
        copy = copies.get(str(server.pk))
        name, chat_id, chat_hash = (copy.chat_name, copy.chat_id, copy.chat_hash) if copy else ("", "", "")
        changed = chat_hash != digest(server)
        missing = bool(chat_id) and chat_id not in there
        if name and not changed and offered == state.connectors_shared and not missing:
            continue
        if not name or missing or changed:           # its key, only to send it (agentplugins records each one)
            data = config(server, plugins.key(project, server))
        if not name or missing:
            _, created = api.call(author, "POST", "/api/mcp/servers", ok=(201,), json={"config": data})
            name, chat_id = created["serverName"], str(created.get("dbId") or "")
        elif changed:
            status, _ = api.call(author, "PATCH", f"/api/mcp/servers/{name}", ok=(200, 404), json={"config": data})
            if status == 404:            # deleted in LibreChat: again
                _, created = api.call(author, "POST", "/api/mcp/servers", ok=(201,), json={"config": data})
                name, chat_id = created["serverName"], str(created.get("dbId") or "")
        share(author, chat_id, group, offered)
        plugins.copied(project, plugins.SERVER, server.pk, chat_id, digest(server), name)
    if state.connectors_shared != offered:
        state.connectors_shared = offered
        state.save(update_fields=["connectors_shared"])


def remove(project, item: str) -> None:
    """An MCP server of the project was deleted in agentplugins (its event mcp-server.deleted): also in LibreChat, and
    its copy. SyncError if the chat does not answer (the event is delivered again later); again, nothing."""
    from .models import ChatCopy

    from . import access

    copy = ChatCopy.objects.filter(project_id=access.slug(project), kind=plugins.SERVER,
                                   item=str(item)).first()
    if copy is None:
        return
    author = mongo.existing_user(chat.author_name(project))
    if author is not None and copy.chat_name:
        api.call(author, "DELETE", f"/api/mcp/servers/{copy.chat_name}", ok=(200, 204, 404))
    copy.delete()
