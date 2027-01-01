"""The chat of each project by the API compatible with OpenAI (docs/design/custom-services.md, 4.16): the same
chat as in the page of the project, with its skills and its MCP servers, for any application, with the key of a
member. A model of /api/openai/v1 that the chat serves itself, at price zero in the door: LibreChat answers,
with its agents API, and calls the models with the user of the chat of the person, so the spend, the quota and
the limits are those of the chat, counted once. It is a model that the chat serves (served-models@1, its
[[served_models]]): queve lists it and checks who may ask it by its calls back (hooks.py), and sends each request to its
route (internal.py) with a token of context of who asks; the door sends it straight there (served_by, in the
decision; docs/design/custom-services.md, 1.2).

- **The name says what is active:** chat/<project> (its identifier or its name) and, behind it, each element
  with «+», in any order: +skill:<name> (only those skills in the catalogue), +apply:<name> (that skill applied
  always, as with «$» in the chat), +mcp:<short name> (that MCP server on), +model:<model> (the base model,
  among the models of chat of the project). The same in the body, for whoever programs: `skills` (names) and
  `tools` with {"type": "mcp", "server_label": <short name>}.
- **What the person can use:** the skills of the project and those of the platform that it offers, and their
  own personal ones (not those of others); the MCP servers of the project; its models of chat. If not, 400
  with what there is.
- **Their user of the chat** (that of their federated identity in the project), created by the chat if
  they never entered the chat, with its terms taken as accepted (decided on 29/11/2026), and their key of the
  agents API, which the chat creates and keeps (models.AgentsKey).
- **The agent of the combination** (agents.py), and the answer of LibreChat as it comes, whole or by parts.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import httpx
from django.http import JsonResponse, StreamingHttpResponse
from queve_service import QueveError
from queve_service.identities import Identity

from chat.integration import api, mongo

from . import access, agents, conf, plugins
from .texts import t

log = logging.getLogger("chat.served")
PREFIX = "chat/"
KINDS = {"skill": "skills", "apply": "apply", "mcp": "mcp", "model": "model"}
TIMEOUT = 900


class Invalid(Exception):
    """A request that cannot be answered as it is: the message says why, and what there is."""


@dataclass
class Asked:
    ref: str                                   # the project, by its identifier or its name
    skills: list[str] = field(default_factory=list)
    apply: list[str] = field(default_factory=list)
    mcp: list[str] = field(default_factory=list)
    model: str | None = None


def parse(model: str, body: dict | None = None) -> Asked:
    """What the name of the model asks for (and the body: `skills`, and the MCP servers of `tools`)."""
    if not model.startswith(PREFIX) or len(model) == len(PREFIX):
        raise Invalid(t("The model of the chat of the project is called chat/<project>."))
    ref, *parts = model[len(PREFIX):].split("+")
    asked = Asked(ref.strip().lower())
    for part in parts:
        kind, _, value = part.partition(":")
        value = value.strip()
        if kind.strip() not in KINDS or not value:
            raise Invalid(t("«+{0}» is not understood: after the project go +skill:<name>, +apply:<name>, "
                            "+mcp:<short name> and +model:<model>.", part))
        if kind == "model":
            if asked.model not in (None, value):
                raise Invalid(t("There can only be one +model:."))
            asked.model = value
        else:
            getattr(asked, KINDS[kind]).append(value.lower())
    body = body or {}
    skills = body.get("skills")
    if skills is not None:
        if not isinstance(skills, list) or not all(isinstance(s, str) and s.strip() for s in skills):
            raise Invalid(t("«skills» is a list with the names of the skills."))
        asked.skills += [s.strip().lower() for s in skills]
    for tool in body.get("tools") or []:
        if not (isinstance(tool, dict) and tool.get("type") == "mcp" and isinstance(tool.get("server_label"), str)):
            raise Invalid(t("The tools are those of the MCP servers of the project: {\"type\": \"mcp\", "
                            "\"server_label\": \"<short name>\"}. Those of the application are not admitted."))
        asked.mcp.append(tool["server_label"].strip().lower())
    asked.skills, asked.apply, asked.mcp = (sorted(set(x)) for x in (asked.skills, asked.apply, asked.mcp))
    return asked


# -- Which projects, and the names of their keys ------------------------------------------------------------

def offered(project) -> bool:
    """Whether the project offers its chat by API: the chat, by web and by API. Its copy in LibreChat (the
    technical author, the group) is that of the skills, so it needs them on in the service."""
    if not plugins.on():
        return False
    found = access.info(project)
    return (found is not None and found.is_active and found.offers(access.CHAT)
            and found.offers(access.CHAT, api=True))


def refs_of(project) -> list[str]:
    """How a project can be named: its identifier and, if it has one, its name (its address)."""
    found = access.info(project)
    return [found.id] + ([found.address] if found.address and found.address != found.id else [])


def default_model() -> str:
    """That of «Chat» (the catalog of compute of queve), as the SDK gives it."""
    from .sdk import service

    return service.connection.model_defaults().get("chat", "")


def models_of(project, person=None) -> list[str]:
    """For the team of the project and the keys of its members (hooks.served_models): chat/<project>, which /v1/models
    shows, and the patterns of its combinations, which it does not."""
    if not offered(project):
        return []
    return [PREFIX + access.info(project).ref] + [f"{PREFIX}{ref}*" for ref in refs_of(project)]


def serves(project, person, model: str) -> bool:
    """Whether a member of the project can ask that model (hooks.served_models): the chat of its project. What
    is active is checked when it answers."""
    ref = model[len(PREFIX):].split("+")[0].strip().lower()
    return model.startswith(PREFIX) and ref in refs_of(project) and offered(project)


# -- What the person can use ------------------------------------------------------------------------------

def skills_of(project, user: dict) -> dict[str, str]:
    """The skills that the person can activate: those of the project and of the platform that it offers, and
    their own personal ones (created in LibreChat). Name -> key (agents.Combination)."""
    from . import librechat as lc

    if not lc.skills_offered(project):
        return {}
    found = {s.name: s.id for s in plugins.of(project).skills}
    for name, chat_id in mongo.personal_skills(user["_id"]).items():
        found.setdefault(name, f"u:{chat_id}")
    return found


def servers_of(project) -> dict[str, int]:
    """The MCP servers of the project: short name -> its row."""
    if not (plugins.on() and access.info(project).offers(access.CONNECTORS)):
        return {}
    return {s.slug: s.pk for s in plugins.of(project).servers}


def _missing(what: str, asked: list[str], there: dict, listed: str, none: str) -> str:
    unknown = [a for a in asked if a not in there]
    if not unknown:
        return ""
    said = t("{0} {1}: it does not exist in the project.", what, ", ".join(unknown)) if len(unknown) == 1 \
        else t("{0} {1}: they do not exist in the project.", what, ", ".join(unknown))
    return said + " " + (f"{listed}: {', '.join(sorted(there))}." if there else none)


def combination(project, user: dict, asked: Asked) -> agents.Combination:
    """The combination of what is asked for, or Invalid with what there is."""

    models = list(access.info(project).effective.chat_models)
    default = default_model()
    model = asked.model or (default if default in models else (models[0] if models else ""))
    problems = []
    if model not in models:
        problems.append(t("The project does not offer the model {0}. Its own: {1}.",
                          model or t("(none)"), ", ".join(models) or t("none")))
    skills = skills_of(project, user) if asked.skills or asked.apply else {}
    problems.append(_missing(t("Skills"), sorted(set(asked.skills + asked.apply)), skills, t("Those that you can use"),
                             t("The project does not offer skills in its chat.")))
    servers = servers_of(project) if asked.mcp else {}
    problems.append(_missing(t("MCP servers"), asked.mcp, servers, t("Those of the project"),
                             t("The project does not offer MCP servers in its chat.")))
    problems = [p for p in problems if p]
    if problems:
        raise Invalid(" ".join(problems))
    # LibreChat applies a skill (manualSkills) only if it is in the catalogue of the agent (seen in v0.8.9): with
    # a selection, those applied always are in it too.
    selected = tuple(sorted({skills[s] for s in asked.skills + asked.apply})) if asked.skills else None
    return agents.Combination(model, selected, tuple(sorted(servers[s] for s in asked.mcp)))


# -- The user of the chat of the person, and their key ------------------------------------------------------

def chat_user(who: Identity) -> dict:
    """Their user of LibreChat: created as LibreChat would at their first entry, with the terms of the chat taken
    as accepted (chat/integration/mongo.identity_user), and put in the group of the project."""
    from . import librechat as lc

    claims = who.claims
    user, created = mongo.identity_user(who.identity, {"username": claims["preferred_username"], "name": claims["name"],
                                                      "email": claims["email"]})
    if created:
        lc.sync_member(who.subject, who.project)
    return user


def agents_key(who: Identity, user: dict, renew: bool = False) -> str:
    """Their key of the agents API of LibreChat, created the first time (or again, with `renew`), and kept by the
    chat (models.AgentsKey)."""
    from .models import AgentsKey

    row = AgentsKey.objects.filter(subject=who.identity).first()
    if row is not None and row.key and not renew:
        return row.key
    if row is not None and row.key_id:
        api.call(user, "DELETE", f"/api/api-keys/{row.key_id}", ok=(200, 204, 404))
    _, created = api.call(user, "POST", "/api/api-keys", ok=(200, 201), json={"name": "queve"})
    AgentsKey.objects.update_or_create(subject=who.identity, defaults={
        "project_id": who.project, "person": who.subject, "key": created["key"], "key_id": str(created["id"])})
    return created["key"]


# -- The answer -------------------------------------------------------------------------------------------

def _post(client: httpx.Client, key: str, payload: dict) -> httpx.Response:
    request = client.build_request("POST", f"{conf.internal_url()}/api/agents/v1/chat/completions",
                                   json=payload, headers={"Authorization": f"Bearer {key}"})
    return client.send(request, stream=True)


def _named(line: str, model: str) -> str:
    """A line of the answer by parts, with the name of the model that was asked for instead of the agent."""
    if not line.startswith("data:") or line[5:].strip() in ("", "[DONE]"):
        return line
    try:
        chunk = json.loads(line[5:])
    except ValueError:
        return line
    if isinstance(chunk, dict) and "model" in chunk:
        chunk["model"] = model
    return "data: " + json.dumps(chunk, ensure_ascii=False)


def error(status: int, message: str, code: str, type_: str = "invalid_request_error"):
    """An error with the shape of OpenAI's, which the gateway passes to the client."""
    return QueveError(status, message, code, type=type_).response()


def complete(request, ctx):
    """POST /chat/completions of a model chat/… (served-models@1: internal.py), for the person of the key in its project,
    with the context of the token that queve gives the request (ctx: its person and its project)."""
    from queve_service.http import json_body

    from . import librechat as lc
    from .sdk import service

    try:
        body = json_body(request)
    except QueveError as e:
        return e.response()
    project, person = ctx.project_or_refusal(), ctx.person.subject if ctx.person else ""

    model = str(body.get("model"))
    try:
        asked = parse(model, body)
    except Invalid as e:
        return error(400, str(e), "invalid_model")
    if asked.ref not in refs_of(project) or not offered(project):
        return error(404, t("That chat is not the one of the project of your key, or the project does not offer the chat by "
                                    "API."), "model_not_found")
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        return error(400, t("The messages are missing (messages)."), "invalid_messages")
    who = service.identities.identity(project.id, person) if person else None
    if who is None:
        return error(404, t("That chat is not the one of the project of your key, or the project does not offer the chat by "
                                    "API."), "model_not_found")
    try:
        # Its copy in LibreChat, lazily: made again now if something changed (docs/design/skills.md, 3.3).
        lc.sync_if_stale(project)
        user = chat_user(who)
        try:
            agent = agents.agent_for(project, combination(project, user, asked))
        except agents.Gone as e:
            log.warning("chat of %s by API: %s", project.id, e)
            return error(503, t("The chat of the project does not have all that you ask for yet: try again in a few "
                                        "minutes."), "busy", "server_error")
        key = agents_key(who, user)
    except Invalid as e:
        return error(400, str(e), "invalid_model")
    except (api.SyncError, plugins.Unavailable) as e:
        log.warning("chat of %s by API: %s", project.id, e)
        return error(502, t("The chat of the project does not answer now. Try again in a few minutes."), "unavailable",
                             "server_error")
    stream = bool(body.get("stream"))
    payload = {"model": agent.chat_id, "messages": messages, "stream": stream}
    if asked.apply:
        payload["manualSkills"] = asked.apply
    client = httpx.Client(timeout=TIMEOUT)
    try:
        response = _post(client, key, payload)
        if response.status_code in (401, 403):
            # A key that LibreChat no longer has, or a user of the chat not yet in the group of the project.
            response.close()
            if response.status_code == 403:
                lc.safely(lc.sync_member, who.subject, project)
            response = _post(client, agents_key(who, user, renew=response.status_code == 401), payload)
    except (httpx.HTTPError, api.SyncError) as e:
        client.close()
        log.warning("chat of %s by API: %s", project.id, e)
        return error(502, t("The chat of the project does not answer now. Try again in a few minutes."), "unavailable",
                             "server_error")
    if response.status_code >= 400:
        response.read()
        client.close()
        try:
            found = response.json().get("error") or {}
        except ValueError:
            found = {}
        message = found.get("message") if isinstance(found, dict) else str(found)
        # What LibreChat refuses to the portal itself (its key, its access) is not the fault of the client.
        status = response.status_code if response.status_code < 500 and response.status_code not in (401, 403) else 502
        log.warning("chat of %s by API: LibreChat answered %s: %s", project.id, response.status_code, message)
        return error(status, message or t("The chat of the project could not answer."),
                             "chat_error", "server_error" if status >= 500 else "invalid_request_error")
    if not stream:
        try:
            data = json.loads(response.read())
        finally:
            client.close()
        data["model"] = model
        return JsonResponse(data, json_dumps_params={"ensure_ascii": False})

    def relay():
        try:
            for line in response.iter_lines():
                yield _named(line, model) + "\n"
        finally:
            response.close()
            client.close()

    answer = StreamingHttpResponse(relay(), content_type="text/event-stream; charset=utf-8")
    answer["Cache-Control"] = "no-store"
    answer["X-Accel-Buffering"] = "no"
    return answer
