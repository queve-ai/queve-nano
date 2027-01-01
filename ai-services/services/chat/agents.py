"""The agents of LibreChat of the chat of each project by the API of queve (docs/design/custom-services.md, 4.16).

The agents API of LibreChat runs only saved agents, and an agent is a model, instructions and a selection of
skills and tools: there is one for each combination that the API asks for (served.py). The technical author of
the project (chat/librechat.py) creates it the first time someone asks for that combination, and shares it
with the group of the project as a reader and for remote use; the identities of its members then use it with
their keys. Only the combinations that someone uses exist.

- **A combination** is the model, the skills of the catalogue (the whole catalogue of the person, or a
  selection) and the MCP servers. A skill applied always (+apply:) is not part of it: it goes in each request.
  The skills are kept by what they are in the portal (a skill of the project, one of the platform, a personal
  one of LibreChat), and the servers by their row: their copies in LibreChat are looked up when it is applied.
- `sync`, with the rest of the copy of the project (librechat.sync_project), updates those whose skills or
  servers changed and deletes those that have something the project no longer has; `cleanup`, a periodic task,
  those that nobody has used for CHAT_AGENTS_IDLE_DAYS days (conf.py); and they go with the data of the project.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from django.db import IntegrityError
from django.utils import timezone
from queve_common import passes

from chat.integration import api, mongo

from . import access, conf, plugins
from .models import ChatAgent

log = logging.getLogger("chat.agents")
ALL = "*"
PROVIDER = "IA"            # the endpoint of the models of the gateway in LibreChat (config/chat/librechat.yaml)
READERS = (("agent", "agent_viewer"), ("remoteAgent", "remoteAgent_viewer"))


@dataclass(frozen=True)
class Combination:
    model: str
    # Keys of the skills of the catalogue, sorted: "p:<id of the skill of the project>", "f:<name of one of the
    # platform>", "u:<identifier in LibreChat of a personal one>". None: the whole catalogue of the person.
    skills: tuple[str, ...] | None
    servers: tuple[int, ...]        # the MCP servers of the project (their numbers in agentplugins), sorted

    @property
    def key(self) -> str:
        skills = ALL if self.skills is None else ",".join(self.skills)
        return f"model={self.model};skills={skills};mcp={','.join(str(s) for s in self.servers)}"

    @classmethod
    def of_key(cls, key: str) -> Combination:
        parts = dict(p.split("=", 1) for p in key.split(";"))
        skills = None if parts["skills"] == ALL else tuple(s for s in parts["skills"].split(",") if s)
        return cls(parts["model"], skills, tuple(int(s) for s in parts["mcp"].split(",") if s))


class Gone(Exception):
    """Something of the combination is no longer in the project (or not yet in its chat)."""


def _skill_id(project, key: str, plugin: plugins.Plugin) -> str:
    from .models import PlatformChatSkill

    kind, _, value = key.partition(":")
    if kind == "p":
        copy = plugins.copies(project, plugins.SKILL).get(key)
        if any(s.id == key for s in plugin.own) and copy is not None and copy.chat_id:
            return copy.chat_id
    elif kind == "f" and value in plugin.platform_on:
        row = PlatformChatSkill.objects.filter(name=value).first()
        if row is not None and row.chat_id:
            return row.chat_id
    elif kind == "u" and mongo.skill_exists(value):
        return value
    raise Gone(f"the skill {key} is no longer in the chat of the project")


def config(project, c: Combination) -> dict:
    """The agent of LibreChat of a combination, as it should be now. Gone if something is no longer there."""
    found = access.info(project)
    if c.model not in found.effective.chat_models:
        raise Gone(f"the project no longer offers the model {c.model}")
    from . import librechat as lc

    skills_on = lc.skills_offered(project)
    if c.skills and not skills_on:
        raise Gone("the project no longer offers the skills")
    plugin = plugins.of(project)
    copies = plugins.copies(project, plugins.SERVER)
    servers = sorted((s for s in plugin.servers if s.pk in c.servers), key=lambda s: s.pk)
    if c.servers and (len(servers) != len(c.servers) or not found.offers(access.CONNECTORS)):
        raise Gone("an MCP server is no longer in the project")
    names = [copies[str(s.pk)].chat_name if str(s.pk) in copies else "" for s in servers]
    if not all(names):
        raise Gone("an MCP server is not in the chat of the project yet")
    scope = "none" if not skills_on else (ALL if c.skills is None else "selected")
    return {"name": f"queve {access.slug(project)} {c.model}"[:100], "description": c.key[:500], "provider": PROVIDER,
            "model": c.model, "tools": [f"sys__all__sys_mcp_{name}" for name in names],
            "skills_enabled": skills_on, "skills_scope": "all" if scope == ALL else scope,
            "skills": [_skill_id(project, k, plugin) for k in (c.skills or ())]}


def _author(project) -> dict:
    from . import librechat as lc

    return mongo.tech_user(lc.author_name(project), lc.AUTHOR_ROLE)


def _share(project, author: dict, oid: str) -> None:
    from . import librechat as lc

    group = lc.ensure_group(lc.state_of(project))
    for kind, role in READERS:
        api.call(author, "PUT", f"/api/permissions/{kind}/{oid}", json={
            "updated": [{"type": "group", "id": group, "accessRoleId": role}], "removed": [], "public": False})


def _digest(project, data: dict) -> str:
    from . import librechat as lc

    return lc.digest({"agent": data, "group": lc.state_of(project).group_id})


def _put(project, author: dict, row: ChatAgent | None, data: dict) -> tuple[str, str]:
    """Create the agent, or update it; its identifier and its document. Shared with the group of the project."""
    from . import librechat as lc

    if row is not None:
        status, _ = api.call(author, "PATCH", f"/api/agents/{row.chat_id}", ok=(200, 404), json=data)
        if status == 200:
            _share(project, author, row.chat_oid)
            return row.chat_id, row.chat_oid
    lc.ensure_roles()                       # the authors create and share agents (chat/librechat.py)
    _, created = api.call(author, "POST", "/api/agents", ok=(200, 201), json=data)
    _share(project, author, created["_id"])
    return created["id"], created["_id"]


def agent_for(project, c: Combination) -> ChatAgent:
    """The agent of the combination, created or put up to date. Gone if it cannot be; SyncError if the chat
    does not answer."""
    data = config(project, c)
    row = ChatAgent.objects.filter(project_id=access.slug(project), combination=c.key).first()
    now = timezone.now()
    if row is not None and row.chat_hash == _digest(project, data):
        ChatAgent.objects.filter(pk=row.pk).update(used_at=now)
        return row
    author = _author(project)
    chat_id, oid = _put(project, author, row, data)
    if row is not None:
        row.chat_id, row.chat_oid, row.chat_hash, row.used_at = chat_id, oid, _digest(project, data), now
        row.save(update_fields=["chat_id", "chat_oid", "chat_hash", "used_at"])
        return row
    try:
        return ChatAgent.objects.create(project_id=access.slug(project), combination=c.key, chat_id=chat_id, chat_oid=oid,
                                        chat_hash=_digest(project, data), used_at=now)
    except IntegrityError:
        # Another request created it at the same time: that one stays, and this copy goes.
        _delete(author, chat_id)
        return ChatAgent.objects.get(project_id=access.slug(project), combination=c.key)


def _delete(author: dict | None, chat_id: str) -> None:
    if author is not None and chat_id:
        api.call(author, "DELETE", f"/api/agents/{chat_id}", ok=(200, 204, 403, 404))


def remove(row: ChatAgent) -> None:
    from . import librechat as lc

    _delete(mongo.existing_user(lc.author_name(row.project_id)), row.chat_id)
    row.delete()


def sync(project, state=None) -> None:
    """The agents of the project as the project is now (librechat.sync_project, after the MCP servers): those
    whose skills, servers or model changed are updated, and those with something it no longer has, or of a
    project that no longer offers the chat by API, are deleted."""
    from . import served

    rows = list(ChatAgent.objects.filter(project_id=access.slug(project)))
    if not rows:
        return
    author = _author(project)
    for row in rows:
        try:
            if not served.offered(project):
                raise Gone("the project no longer offers the chat by API")
            data = config(project, Combination.of_key(row.combination))
        except Gone as e:
            log.info("agent %s of %s deleted: %s", row.chat_id, access.slug(project), e)
            _delete(author, row.chat_id)
            row.delete()
            continue
        if row.chat_hash != _digest(project, data):
            row.chat_id, row.chat_oid = _put(project, author, row, data)
            row.chat_hash = _digest(project, data)
            row.save(update_fields=["chat_id", "chat_oid", "chat_hash"])


def cleanup() -> dict:
    """The periodic task: the agents that nobody has used for CHAT_AGENTS_IDLE_DAYS days."""
    limit = timezone.now() - timedelta(days=conf.agents_idle_days())
    failed = 0

    def delete(row: ChatAgent) -> bool:
        nonlocal failed
        try:
            remove(row)
            return True
        except api.SyncError as e:
            log.warning("agent %s of %s not deleted: %s", row.chat_id, row.project_id, e)
            failed += 1
            return False

    deleted = passes.each(ChatAgent.objects.filter(used_at__lt=limit), delete, "the agent")
    return {"deleted": deleted, "failed": failed}


def delete_project(project) -> None:
    """The data of the project are deleted: its agents, before its technical author (chat/librechat.py)."""
    for row in ChatAgent.objects.filter(project_id=access.slug(project)):
        remove(row)
