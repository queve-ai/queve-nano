"""What the chat of a project carries of the custom services that customise it: for the tab «AI services»
(its button, contributions = ["service-buttons"], hooks.py) and for the line over the chat (api.py). The chat is always there (it has
no feature); the skills and the MCP servers come from agentplugins (plugins.py)."""

from __future__ import annotations

import logging

from .texts import t

log = logging.getLogger("chat")


def carried(project) -> tuple[list, list]:
    """The skills (those of the platform that it offers and its own) and the MCP servers that the chat of the project
    carries, while it offers each service; nothing if agentplugins does not answer."""
    from . import access, librechat, plugins

    skills_on = librechat.skills_offered(project)
    servers_on = plugins.on() and access.info(project).offers(access.CONNECTORS)
    if not (skills_on or servers_on):
        return [], []
    try:
        plugin = plugins.of(project)
    except (plugins.Unavailable, plugins.Refused) as e:
        log.warning("the skills and the MCP servers of %s: %s", access.slug(project), e)
        return [], []
    return list(plugin.skills) if skills_on else [], list(plugin.servers) if servers_on else []


def extras(skills, servers) -> list[str]:
    """«7 skills», «1 MCP server» (docs/design/skills.md, 2.1; docs/design/connectors.md, 2)."""
    found = []
    if skills:
        found.append(t("{0} skill", len(skills)) if len(skills) == 1 else t("{0} skills", len(skills)))
    if servers:
        found.append(t("{0} MCP server", len(servers)) if len(servers) == 1 else t("{0} MCP servers", len(servers)))
    return found


def chat_extras(project) -> list[str]:
    return extras(*carried(project))
