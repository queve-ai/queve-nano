"""The fake LibreChat of the tests of the chat (its adapter, chat/integration/, replaced in memory), in both passes of
its suite (scripts/service-dev.sh test) and in the tests of the portal that run with the chat installed (portal/
conftest.py imports it from here: the tests are outside the contract of the layers). If a call of the chat to LibreChat
changes, or what it reads of its answer, it changes here and in portal/tests/librechat_contract.py too. And the API of
agentplugins for the chat, on the double of queve (AgentPlugins), with the shape that its contract test compares with
the real one (test_in_queve_plugins.py)."""

from __future__ import annotations

import json

import httpx


class FakeChat:
    """The chat (LibreChat) as the portal sees it (its adapter, chat/integration/), in memory: which
    user of the chat has which subject, and what the portal asked to end and to delete."""

    def __init__(self):
        self.users: dict[str, str] = {}     # user of the chat -> subject
        self.ended: list[str] = []
        self.deleted: list[str] = []
        self.down = False

    def enter(self, subject: str, chat_user_id: str | None = None) -> str:
        """The identity enters the chat for the first time: the chat creates its user."""
        chat_user_id = chat_user_id or f"mongo-{len(self.users) + 1}"
        self.users[chat_user_id] = subject
        return chat_user_id

    def user_of(self, subject: str):
        return next(({"_id": u} for u, s in self.users.items() if s == subject), None)

    def end_sessions(self, subject: str) -> int:
        self.ended.append(subject)
        return 1

    def delete_user(self, subject: str) -> bool:
        from chat.integration.api import ChatDown

        if self.down:
            raise ChatDown("the chat does not answer")
        found = self.user_of(subject)
        if found is None:
            return False
        del self.users[found["_id"]]
        self.deleted.append(subject)
        return True


class FakeSkillsChat:
    """What the portal does in LibreChat for the copy of each project (skills, MCP servers, agents and the
    keys of the agents API), in memory, through its adapter (chat/integration/): its technical users,
    roles, groups, skills and the groups each skill is shared with. The users of the chat of the identities
    are those of FakeChat (they exist once they "enter")."""

    def __init__(self, chat: FakeChat):
        self.chat = chat
        self.tech: dict[str, dict] = {}          # username -> user
        self.roles: dict[str, str] = {}          # user id -> role, when not USER
        self.custom_roles: set[str] = set()
        self.groups: dict[str, set[str]] = {}    # group id -> user ids
        self.skills: dict[str, dict] = {}        # skill id -> skill
        self.shares: dict[str, set[str]] = {}    # skill id -> group ids
        self.servers: dict[str, dict] = {}       # MCP server name -> its config, author and dbId
        self.server_shares: dict[str, set[str]] = {}   # MCP server dbId -> group ids
        self.profiles: dict[str, dict] = {}      # user id -> what the portal wrote of a user it created
        self.agents: dict[str, dict] = {}        # agent id (agent_…) -> agent, with its author and _id
        self.agent_shares: dict[str, dict[str, set[str]]] = {}   # agent _id -> kind of permission -> group ids
        self.api_keys: dict[str, dict] = {}      # id of a key of the agents API -> {"user", "key"}
        self.purged: list[tuple[str, str]] = []  # what the purge of the chat deleted: (user id, conversation or file)
        self.down = False
        self.calls: list[tuple[str, str]] = []

    # The functions of chat/integration/mongo.py that read or write the database of LibreChat.
    def tech_user(self, username, role):
        user = self.tech.setdefault(username, {"_id": f"tech-{username}", "username": username})
        user["role"] = role
        self.roles[user["_id"]] = role
        return user

    def existing_user(self, username):
        return self.tech.get(username)

    def chat_users(self, subjects):
        return {s: {"_id": u, "role": self.roles.get(u, "USER")} for u, s in self.chat.users.items() if s in subjects}

    def own_skills(self, user_id):
        return sum(1 for k in self.skills.values() if k["author"] == str(user_id))

    def personal_skills(self, user_id):
        return {k["name"]: sid for sid, k in self.skills.items() if k["author"] == str(user_id)}

    def skill_exists(self, skill_id):
        return skill_id in self.skills

    def snapshot(self, subjects, groups, skills, servers, agents, limit):
        """What LibreChat has (chat/integration/mongo.snapshot): all that this fake holds."""
        from collections import Counter

        from chat.integration.mongo import Snapshot

        counts = Counter(k["author"] for k in self.skills.values())
        return Snapshot(users={s: u for u, s in self.chat.users.items()}, groups={g: set(m) for g, m in self.groups.items()},
                        skills=set(self.skills), servers={s["dbId"] for s in self.servers.values()},
                        agents=set(self.agents), at_limit={a for a, n in counts.items() if n >= limit})

    def identity_user(self, subject, profile):
        """The user of the chat of an identity: the one that entered (FakeChat), or a new one."""
        found = self.chat.user_of(subject)
        if found is not None:
            return {"_id": found["_id"], "role": self.roles.get(found["_id"], "USER")}, False
        user_id = self.chat.enter(subject)
        self.profiles[user_id] = profile
        return {"_id": user_id, "role": "USER"}, True

    def visible(self, subject: str) -> list[str]:
        """The names of the skills that the user of the chat of this identity sees, as in LibreChat."""
        user = next((u for u, s in self.chat.users.items() if s == subject), None)
        groups = {g for g, members in self.groups.items() if user in members}
        return sorted(k["name"] for sid, k in self.skills.items()
                      if k["author"] == user or self.shares.get(sid, set()) & groups)

    def connectors(self, subject: str) -> list[str]:
        """The titles of the MCP servers that the user of the chat of this identity can use."""
        user = next((u for u, s in self.chat.users.items() if s == subject), None)
        groups = {g for g, members in self.groups.items() if user in members}
        return sorted(s["config"]["title"] for s in self.servers.values()
                      if self.server_shares.get(s["dbId"], set()) & groups)

    def call(self, user, method, path, ok=(200, 201), **kwargs):
        from chat.integration.api import SyncError

        if self.down:
            raise SyncError("the chat does not answer")
        self.calls.append((method, path))
        status, body = self._route(str(user["_id"]), method, path, kwargs.get("json") or {})
        if status not in ok:
            raise SyncError(f"{method} {path}: {status} {body}")
        return status, body

    def _route(self, me, method, path, data):
        parts = path.strip("/").split("/")[1:]       # without "api"
        if parts[:2] == ["admin", "roles"]:
            if method == "GET":
                if parts[2] != "USER" and parts[2] not in self.custom_roles:
                    return 404, {}
                return 200, {"role": {"permissions": {"BOOKMARKS": {"USE": True}}}}
            if len(parts) == 2:
                if data["name"] in self.custom_roles:
                    return 409, {}
                self.custom_roles.add(data["name"])
                return 201, {"role": {"name": data["name"]}}
            if parts[3:4] == ["permissions"]:
                return 200, {}
            if method == "POST":
                self.roles[data["userId"]] = parts[2]
                return 200, {"success": True}
            self.roles.pop(parts[4], None)
            return 200, {"success": True}
        if parts[:2] == ["admin", "groups"]:
            if len(parts) == 2:
                gid = f"group-{len(self.calls)}"     # never the same twice, as in LibreChat
                self.groups[gid] = set()
                return 201, {"group": {"_id": gid}}
            gid = parts[2]
            if gid not in self.groups:
                return 404, {}
            if len(parts) == 3:
                if method == "DELETE":
                    del self.groups[gid]
                    for shared in self.shares.values():
                        shared.discard(gid)
                return 200, {"group": {"_id": gid}}
            if method == "GET":
                members = sorted(self.groups[gid])
                return 200, {"members": [{"userId": m} for m in members], "total": len(members), "limit": 100}
            if method == "POST":
                self.groups[gid].add(data["userId"])
            else:
                self.groups[gid].discard(parts[4])
            return 200, {}
        if parts[:1] == ["skills"]:
            if len(parts) == 1:
                if any(k["author"] == me and k["name"] == data["name"] for k in self.skills.values()):
                    return 409, {}
                sid = f"skill-{len(self.skills) + 1}-{data['name']}"
                self.skills[sid] = {**data, "author": me, "version": 1}
                return 201, {"_id": sid}
            sid = parts[1]
            if sid not in self.skills or self.skills[sid]["author"] != me:
                return 404, {}
            if method == "GET":
                return 200, self.skills[sid]
            if method == "PATCH":
                version = data.pop("expectedVersion")
                assert version == self.skills[sid]["version"]
                self.skills[sid].update(data, version=version + 1)
                return 200, self.skills[sid]
            del self.skills[sid]
            self.shares.pop(sid, None)
            return 200, {}
        if parts[:2] == ["mcp", "servers"]:
            if len(parts) == 2:
                name = f"server-{len(self.servers) + 1}"
                self.servers[name] = {"config": data["config"], "author": me, "dbId": f"db-{name}"}
                return 201, {"serverName": name, "dbId": f"db-{name}", **data["config"]}
            if parts[2] not in self.servers or self.servers[parts[2]]["author"] != me:
                return 404, {}
            if method == "PATCH":
                self.servers[parts[2]]["config"] = data["config"]
                return 200, {}
            self.server_shares.pop(self.servers.pop(parts[2])["dbId"], None)
            return 200, {}
        if parts[:2] == ["permissions", "mcpServer"]:
            shared = self.server_shares.setdefault(parts[2], set())
            shared |= {p["id"] for p in data.get("updated", [])}
            shared -= {p["id"] for p in data.get("removed", [])}
            return 200, {}
        if parts[:2] == ["permissions", "skill"]:
            shared = self.shares.setdefault(parts[2], set())
            shared |= {p["id"] for p in data.get("updated", [])}
            shared -= {p["id"] for p in data.get("removed", [])}
            return 200, {}
        if parts[:1] == ["agents"]:
            if len(parts) == 1:
                n = len(self.calls)
                aid, oid = f"agent_{n}", f"oid-{n}"
                self.agents[aid] = {**data, "id": aid, "_id": oid, "author": me}
                return 201, self.agents[aid]
            if parts[1] not in self.agents or self.agents[parts[1]]["author"] != me:
                return 404, {}
            if method == "PATCH":
                self.agents[parts[1]].update(data)
                return 200, self.agents[parts[1]]
            self.agent_shares.pop(self.agents.pop(parts[1])["_id"], None)
            return 200, {}
        if parts[:2] in (["permissions", "agent"], ["permissions", "remoteAgent"]):
            shared = self.agent_shares.setdefault(parts[2], {}).setdefault(parts[1], set())
            shared |= {p["id"] for p in data.get("updated", [])}
            return 200, {}
        if parts[:1] == ["api-keys"]:
            if method == "POST":
                kid = f"key-{len(self.calls)}"
                self.api_keys[kid] = {"user": me, "key": f"sk-lc-{kid}"}
                return 201, {"id": kid, "key": f"sk-lc-{kid}", "name": data.get("name")}
            return (200, {}) if self.api_keys.pop(parts[1], None) else (404, {})
        if parts == ["convos"] and method == "DELETE":
            self.purged.append((me, data["arg"]["conversationId"]))
            return 201, {"acknowledged": True, "deletedCount": 1}
        if parts == ["files"] and method == "DELETE":
            ids = [f["file_id"] for f in data["files"]]
            self.purged += [(me, i) for i in ids]
            return 200, {"message": "Files deleted successfully", "deletedFileIds": ids, "failedFileIds": []}
        if parts == ["user", "delete"]:
            for aid in [a for a, x in self.agents.items() if x["author"] == me]:
                self.agent_shares.pop(self.agents.pop(aid)["_id"], None)
            for sid in [s for s, k in self.skills.items() if k["author"] == me]:
                del self.skills[sid]
                self.shares.pop(sid, None)
            for name in [n for n, s in self.servers.items() if s["author"] == me]:
                self.server_shares.pop(self.servers.pop(name)["dbId"], None)
            self.tech = {name: u for name, u in self.tech.items() if u["_id"] != me}
            return 200, {"message": "User deleted"}
        return 404, {}


def install(monkeypatch) -> tuple[FakeChat, FakeSkillsChat]:
    """Both fakes in place of the adapter of LibreChat (chat/integration/): no test talks to LibreChat nor to its
    database."""
    chat = FakeChat()
    for name in ("mongo.user_of", "mongo.end_sessions", "api.delete_user"):
        monkeypatch.setattr(f"chat.integration.{name}", getattr(chat, name.split(".")[1]))
    skills = FakeSkillsChat(chat)
    for name in ("mongo.tech_user", "mongo.existing_user", "mongo.chat_users", "mongo.own_skills",
                 "mongo.personal_skills", "mongo.skill_exists", "mongo.identity_user", "mongo.snapshot", "api.call"):
        monkeypatch.setattr(f"chat.integration.{name}", getattr(skills, name.split(".")[1]))
    return chat, skills


class LibreChatAgentsApi:
    """The agents API of LibreChat (chat.served._post): what it was asked, and what it answers."""

    def __init__(self):
        self.asked: list[tuple[str, dict]] = []
        self.status = 200
        self.refuse_once = None

    def __call__(self, client, key, payload):
        self.asked.append((key, payload))
        request = httpx.Request("POST", "http://chat/api/agents/v1/chat/completions")
        if self.refuse_once:
            status, self.refuse_once = self.refuse_once, None
            return httpx.Response(status, json={"error": {"message": "No"}}, request=request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "Falló el modelo"}}, request=request)
        if payload["stream"]:
            chunks = [{"id": "c", "object": "chat.completion.chunk", "model": payload["model"],
                       "choices": [{"index": 0, "delta": {"content": t}, "finish_reason": None}]} for t in ("Ho", "la")]
            text = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
            return httpx.Response(200, content=text.encode(), headers={"content-type": "text/event-stream"},
                                  request=request)
        return httpx.Response(200, json={"id": "c", "object": "chat.completion", "model": payload["model"],
                                         "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hola"},
                                                      "finish_reason": "stop"}],
                                         "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}},
                              request=request)



# -- The API of agentplugins, on the double of queve ------------------------------------------------------------------

# Two skills of the platform, as agentplugins gives them (its platform.py): what the chat copies once for every project.
PLATFORM = (("resumir", "Resumir", "Resume un texto.", "Resume el texto en cinco líneas."),
            ("generar-preguntas", "Generar preguntas", "Genera preguntas de repaso.", "Escribe cinco preguntas."))


def _skill_md(name: str, title: str, description: str, instructions: str, only: bool) -> str:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# {title}\n\n{instructions}\n"


class AgentPlugins:
    """The API of agentplugins for the other services (its peers.py: plugins, platform and the key of an MCP server),
    programmed on the double of queve (queve.peer) with the skills and the MCP servers of each project of its world:
    what the chat asks of it alone. Its answers have the fields of the real ones (test_in_queve_plugins.py compares
    them). The project offers the skills and the servers if the double says that it offers «skills» and «connectors»."""

    def __init__(self, queve):
        self.queve = queve
        self.skills: dict[str, list[dict]] = {}       # project -> its skills
        self.servers: dict[str, list[dict]] = {}      # project -> its MCP servers (with their key)
        self.platform_on: dict[str, list[str]] = {}   # project -> the skills of the platform that it offers
        self.down = False
        self._n = 0
        queve.peer("agentplugins", "GET", "plugins", self._plugins)
        queve.peer("agentplugins", "GET", "platform", lambda call: self._or_down(
            {"skills": [self._platform_json(*s) for s in PLATFORM]}))

    def _or_down(self, answer):
        return (503, {"error": {"message": "No contesta.", "type": "server_error", "code": "unavailable"}}) \
            if self.down else answer

    # -- What a test says -----------------------------------------------------------------------------------------

    def add_skill(self, project: str, name: str, title: str = "", description: str = "", instructions: str = "",
                  only_when_asked: bool = False) -> dict:
        self._n += 1
        skill = {"pk": self._n, "name": name, "title": title or name.capitalize(), "description": description,
                 "instructions": instructions, "only_when_asked": only_when_asked}
        self.skills.setdefault(project, []).append(skill)
        return skill

    def change_skill(self, project: str, name: str, **fields) -> None:
        next(s for s in self.skills[project] if s["name"] == name).update(fields)

    def remove_skill(self, project: str, name: str) -> dict:
        skill = next(s for s in self.skills[project] if s["name"] == name)
        self.skills[project].remove(skill)
        return skill

    def add_server(self, project: str, name: str, url: str, description: str = "", key: str = "") -> dict:
        self._n += 1
        slug = name.lower().replace(" ", "-")
        server = {"pk": self._n, "slug": slug, "name": name, "description": description, "url": url, "key": key}
        self.servers.setdefault(project, []).append(server)
        self.queve.peer("agentplugins", "POST", f"projects/{project}/mcp-servers/{server['pk']}/key",
                        lambda call, s=server: self._or_down({"key": s["key"]}))
        return server

    def remove_server(self, project: str, slug: str) -> dict:
        server = next(s for s in self.servers[project] if s["slug"] == slug)
        self.servers[project].remove(server)
        return server

    # -- What it answers ------------------------------------------------------------------------------------------

    def _platform_json(self, name, title, description, instructions, only=False) -> dict:
        md = _skill_md(name, title, description, instructions, only)
        import hashlib

        return {"id": f"f:{name}", "name": name, "title": title, "description": description,
                "instructions": instructions, "only_when_asked": only, "platform": True, "files": {"SKILL.md": md},
                "digest": hashlib.sha256(md.encode()).hexdigest()}

    def _skill_json(self, skill: dict) -> dict:
        found = self._platform_json(skill["name"], skill["title"], skill["description"], skill["instructions"],
                                    skill["only_when_asked"])
        return {**found, "id": f"p:{skill['pk']}", "platform": False}

    def _server_json(self, server: dict) -> dict:
        import hashlib
        from urllib.parse import urlsplit

        revision = hashlib.sha256(json.dumps([server[k] for k in ("slug", "name", "description", "url", "key")])
                                  .encode()).hexdigest()
        return {"id": server["pk"], "name": server["slug"], "title": server["name"],
                "description": server["description"], "url": server["url"], "domain": urlsplit(server["url"]).hostname,
                "auth": "key" if server["key"] else "none", "has_key": bool(server["key"]), "revision": revision}

    def plugin_of(self, project: str, person: str = "") -> dict:
        services = self.queve._effective(project)["services"]
        on = {"skills": "skills" in services, "mcp_servers": "connectors" in services}
        chosen = set(self.platform_on.get(project, [s[0] for s in PLATFORM]))
        skills = ([self._platform_json(*s) for s in PLATFORM if s[0] in chosen]
                  + [self._skill_json(s) for s in self.skills.get(project, [])]) if on["skills"] or not person else []
        servers = self.servers.get(project, []) if on["mcp_servers"] or not person else []
        return {"project": project, "offered": on,
                "plugin": {"$schema": "https://agentplugins.org/schema/plugin.json", "name": f"queve-{project}",
                           "description": f"Las habilidades y los servidores MCP del proyecto {project}"},
                "skills": skills,
                "mcp": {"$schema": "https://agentplugins.org/schema/mcp.json",
                        "mcpServers": {s["slug"]: {"type": "streamable-http", "url": s["url"]} for s in servers}},
                "mcp_servers": [self._server_json(s) for s in servers]}

    def _plugins(self, call: dict):
        if self.down:
            return self._or_down(None)
        person = (call["params"].get("person") or [""])[0]
        wanted = [p for p in call["params"].get("project", []) if p in self.queve.projects]
        return {"plugins": {p: self.plugin_of(p, person) for p in wanted
                            if not person or (p, person) in self.queve.members}}
