"""The skills and the MCP servers of a project as an Agent Plugin (docs/design/skills.md, 3.6): the forms of the open
standard Agent Plugins 1.0 (agent-plugins.org), in which agentplugins gives them to the services that use them (its API
for the services, peers.py; the chat copies them to LibreChat).

- **The plugin** (plugin.json): its name, its description and the version of the standard ($schema).
- **Each skill,** in the format Agent Skills: a folder with its SKILL.md, a frontmatter of YAML (`name`, `description`
  and, in `metadata`, the title and whether the chat uses it only when it is asked for) and its instructions. A skill
  of queve has no other files yet.
- **The MCP servers,** as mcp.json: each one by its short name, with its `type` (streamable-http) and its `url`. The
  standard keeps the credentials out of the plugin: the key of a server never goes in it, and only the services of
  KEY_CONSUMERS get it, one by one and recorded (key()).

Besides the files of the standard, what queve knows of each one (its identifier in the project, its title, whether it
is of the platform, its description of a server, whether it has a key and a revision that changes with its key), for
who copies them elsewhere.
"""

from __future__ import annotations

import hashlib
import hmac
import json

from .models import McpServer, Skill
from .platform import BY_NAME, PLATFORM
from .sdk import SERVERS, SKILLS
from .texts import t

VERSION = "1.0.0"
PLUGIN_SCHEMA = f"https://agent-plugins.org/schemas/{VERSION}/plugin.schema.json"
MCP_SCHEMA = f"https://agent-plugins.org/schemas/{VERSION}/mcp.schema.json"
# The services that get the key of an MCP server (key()): those that copy the servers to a client that calls them on
# behalf of the members (the chat: LibreChat keeps it encrypted). Any other one gets the servers without it.
KEY_CONSUMERS = ("chat",)


class NotAllowed(Exception):
    """Who asks may not see it."""


def _string(value: str) -> str:
    """A scalar of YAML: as a string of JSON, which YAML reads the same."""
    return json.dumps(value, ensure_ascii=False)


def skill_md(name: str, title: str, description: str, instructions: str, only_when_asked: bool) -> str:
    """The SKILL.md of a skill (Agent Skills): its frontmatter and its instructions."""
    return (f"---\nname: {name}\ndescription: {_string(description)}\nmetadata:\n  title: {_string(title)}\n"
            f"  only-when-asked: {_string('true' if only_when_asked else 'false')}\n---\n\n{instructions.strip()}\n")


def skill_json(skill, platform: bool) -> dict:
    only = bool(getattr(skill, "only_when_asked", False))
    files = {"SKILL.md": skill_md(skill.name, skill.title, skill.description, skill.instructions, only)}
    return {"id": f"f:{skill.name}" if platform else f"p:{skill.pk}", "name": skill.name, "title": skill.title,
            "description": skill.description, "instructions": skill.instructions, "only_when_asked": only,
            "platform": platform, "files": files,
            "digest": hashlib.sha256(files["SKILL.md"].encode()).hexdigest()}


def revision(server: McpServer) -> str:
    """What changes when anything of the server changes, its key too, without saying anything of the key: who copies
    it asks for the key again only when it changes."""
    from django.conf import settings

    data = json.dumps([server.slug, server.name, server.description, server.url, server.auth, server.key],
                      ensure_ascii=False)
    return hmac.new(settings.SECRET_KEY.encode(), data.encode(), hashlib.sha256).hexdigest()


def server_json(server: McpServer) -> dict:
    return {"id": server.pk, "name": server.slug, "title": server.name, "description": server.description,
            "url": server.url, "domain": server.domain, "auth": server.auth,
            "has_key": server.auth == McpServer.Auth.KEY and bool(server.key), "revision": revision(server)}


def mcp_json(servers) -> dict:
    """mcp.json (Agent Plugins): each server by its short name, without its key."""
    return {"$schema": MCP_SCHEMA,
            "mcpServers": {s.slug: {"type": "streamable-http", "url": s.url} for s in servers}}


def platform_on(project_id: str) -> list[str]:
    from . import service

    return service.platform_on(project_id)


def can_view(project_id: str, person: str) -> bool:
    """Whether a person sees the project: an active or suspended member (not one that has not entered yet), as the
    public API says it to its process (GET /projects/{project}/members/{subject}: its permissions now). The
    administration, which sees every project, only if it is a member: its process does not read the people out of its
    projects."""
    from .sdk import service

    found = service.api().member(project_id, person)
    return bool(found and (found.get("permissions") or {}).get("view"))


def plugin_of(project, person: str = "") -> dict:
    """The skills and the MCP servers of the project (a Project of the SDK) as an Agent Plugin. For a person
    (`person`, their subject, who sees it), those that they may use, as the pages show them: the skills of the platform
    that it offers and those of the project, and its MCP servers, while the project offers each service (nothing,
    otherwise). Without a person, for a service that copies them for the whole project (the chat, to its group in
    LibreChat): all of them, and whether the project offers each one (`offered`). The personal skills of each person
    are not here: they are of the client where they make them (the chat)."""
    from .sdk import offers

    on = {SKILLS: offers(project, SKILLS), SERVERS: offers(project, SERVERS)}
    skills, servers = [], []
    if on[SKILLS] or not person:
        chosen = set(platform_on(project.id))
        skills = ([skill_json(s, True) for s in PLATFORM if s.name in chosen]
                  + [skill_json(s, False) for s in Skill.objects.filter(project_id=project.id)])
    if on[SERVERS] or not person:
        servers = list(McpServer.objects.filter(project_id=project.id))
    return {"project": project.id,
            "offered": {"skills": on[SKILLS], "mcp_servers": on[SERVERS]},
            "plugin": {"$schema": PLUGIN_SCHEMA, "name": f"queve-{project.id}",
                       "description": t("The skills and the MCP servers of the project {0}", project.name)},
            "skills": skills, "mcp": mcp_json(servers), "mcp_servers": [server_json(s) for s in servers]}


def platform() -> dict:
    """Every skill of the platform, offered by a project or not: who copies them once for every project."""
    return {"skills": [skill_json(s, True) for s in PLATFORM]}


def key(project_id: str, server_id: int, caller: str) -> str | None:
    """The key of an MCP server of the project, for a service of KEY_CONSUMERS (NotAllowed for any other one), recorded
    in the audit with who asked for it (POST /internal/v1/audit: of nobody, in the project); None if the server is not
    there. "" if it has none."""
    from .sdk import service

    if caller not in KEY_CONSUMERS:
        raise NotAllowed(caller)
    server = McpServer.objects.filter(project_id=project_id, pk=server_id).first()
    if server is None:
        return None
    service.connection.audit("agentplugins.mcp-key", f"{project_id}/{server.pk}", project=project_id, caller=caller)
    return server.key if server.auth == McpServer.Auth.KEY else ""


__all__ = ["BY_NAME", "KEY_CONSUMERS", "NotAllowed", "key", "mcp_json", "platform", "plugin_of", "skill_md"]
