"""What the chat uses of the skills and the MCP servers of each project (docs/design/skills.md, 3; connectors.md, 3): the
API of agentplugins for the other services on the SDK (service.peer("agentplugins"), its peers.py, under
/internal/agentplugins/v1/api/), which gives them as an Agent Plugin, and its events, which say what changed
(hooks.py). The chat never imports agentplugins, and agentplugins knows nothing of the chat: what the chat keeps of its
copy in LibreChat is its own (models.ChatCopy).

Without agentplugins installed in the deployment (or with its feature off), the chat has no skills nor MCP servers of
the projects, and works the same (on(): False).
"""

from __future__ import annotations

from dataclasses import dataclass

from queve_service import Refused, Unavailable  # noqa: F401 - what the callers of this module catch

SERVICE = "agentplugins"
FEATURE = "agentplugins"
SKILL, SERVER = "skill", "mcp-server"            # the kinds of ChatCopy


@dataclass(frozen=True)
class Skill:
    """A skill that the members of a project can use: one of the project (`id` p:<n>) or of the platform (f:<name>)."""

    id: str
    name: str
    title: str
    description: str
    instructions: str
    only_when_asked: bool = False
    platform: bool = False

    @property
    def pk(self) -> int | None:
        """Its number in agentplugins, of one of the project."""
        return int(self.id[2:]) if self.id.startswith("p:") else None


@dataclass(frozen=True)
class Server:
    """An MCP server of a project, without its key (key())."""

    pk: int
    slug: str                      # its short name (+mcp:<slug>, and its name in mcp.json)
    name: str                      # what the members see
    description: str
    url: str
    domain: str
    has_key: bool
    revision: str                  # changes with anything of it, its key too


@dataclass(frozen=True)
class Plugin:
    skills_offered: bool
    servers_offered: bool
    skills: tuple[Skill, ...]
    servers: tuple[Server, ...]

    @property
    def own(self) -> list[Skill]:
        """The skills of the project, not those of the platform."""
        return [s for s in self.skills if not s.platform]

    @property
    def platform_on(self) -> list[str]:
        """The names of the skills of the platform that the project offers."""
        return [s.name for s in self.skills if s.platform]


def _skill(data: dict) -> Skill:
    return Skill(data["id"], data["name"], data["title"], data["description"], data["instructions"],
                 bool(data.get("only_when_asked")), bool(data.get("platform")))


def _server(data: dict) -> Server:
    return Server(int(data["id"]), data["name"], data["title"], data["description"], data["url"], data["domain"],
                  bool(data.get("has_key")), data["revision"])


def on() -> bool:
    """Whether agentplugins is in this deployment with its feature on: the feature of a service that is not installed
    is not known (queve answers KeyError)."""
    from queve_service import features

    try:
        return features.enabled(FEATURE)
    except KeyError:
        return False


NOTHING = Plugin(False, False, (), ())


def _api():
    from .sdk import service

    return service.peer(SERVICE)


def _plugin(found: dict) -> Plugin:
    return Plugin(bool(found["offered"]["skills"]), bool(found["offered"]["mcp_servers"]),
                  tuple(_skill(s) for s in found["skills"]), tuple(_server(s) for s in found["mcp_servers"]))


def of(project, person: str = "") -> Plugin:
    """The skills and the MCP servers of the project: for the person (their subject), those that they may use; without
    a person, all of them, for the copy of the whole project. Unavailable if agentplugins does not answer."""
    from .access import slug as slug_of

    if not on():
        return NOTHING
    slug = slug_of(project)
    try:
        found = _api().get("plugins", params={"project": [slug], **({"person": person} if person else {})})
    except Refused as e:
        if e.status in (403, 404):
            return NOTHING
        raise
    plugin = found["plugins"].get(slug)
    return _plugin(plugin) if plugin else NOTHING


# How many projects a request of of_many() asks for (MAX_PROJECTS of the API of agentplugins).
BULK = 100


def of_many(projects) -> dict[str, Plugin]:
    """Those of several projects, for the copy of each whole project (of() without a person), by their identifier: in
    a request for each hundred, not one each (the periodic task asks for every active project). NOTHING for one that
    agentplugins does not have. Unavailable if agentplugins does not answer."""
    from .access import slug as slug_of

    slugs = list(dict.fromkeys(slug_of(p) for p in projects))
    if not on():
        return dict.fromkeys(slugs, NOTHING)
    found: dict[str, Plugin] = {}
    for start in range(0, len(slugs), BULK):
        answer = _api().get("plugins", params={"project": slugs[start:start + BULK]})
        found.update({slug: _plugin(p) for slug, p in answer["plugins"].items()})
    return {slug: found.get(slug, NOTHING) for slug in slugs}


def platform() -> list[Skill]:
    """Every skill of the platform, offered by a project or not."""
    if not on():
        return []
    return [_skill(s) for s in _api().get("platform")["skills"]]


def key(project, server: Server) -> str:
    """The key of an MCP server ("" without one), which LibreChat sends to it: agentplugins gives it to the chat
    (plugins.KEY_CONSUMERS of agentplugins) and records it."""
    from .access import slug as slug_of

    if not server.has_key:
        return ""
    return _api().post(f"projects/{slug_of(project)}/mcp-servers/{server.pk}/key")["key"]


# -- What the chat keeps of its copies (models.ChatCopy) -------------------------------------------------------------

def copies(project, kind: str) -> dict:
    """The copies of the project of a kind, by their item (p:<n> of a skill; the number of a server)."""
    from .models import ChatCopy

    return {c.item: c for c in ChatCopy.objects.filter(project_id=_slug(project), kind=kind)}


def chat_ids(projects, kind: str) -> set[str]:

    from .models import ChatCopy

    return set(ChatCopy.objects.filter(project_id__in=[_slug(p) for p in projects], kind=kind).exclude(chat_id="")
               .values_list("chat_id", flat=True))


def copied(project, kind: str, item, chat_id: str, chat_hash: str, chat_name: str = "") -> None:
    from .models import ChatCopy

    ChatCopy.objects.update_or_create(project_id=_slug(project), kind=kind, item=str(item),
                                      defaults={"chat_id": chat_id, "chat_hash": chat_hash, "chat_name": chat_name})


def _slug(project) -> str:
    from .access import slug

    return slug(project)
