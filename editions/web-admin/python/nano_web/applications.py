"""Applications of the organization, which spend in the name of who has signed in to them.

Each one is a client of Keycloak. It calls with its own credential and the token of the person,
and Keycloak says if both are good, and if the token was issued to that application. What it
obtains is a key of LiteLLM of that person, so the budgets and the limits are the same as always.
"""

import asyncio
import base64
import binascii
import hashlib
import ipaddress
import logging
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx2
from nano.database import Pool
from nano.gateway import Gateway, Row, administer
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from nano_web import access, keys, limits, offers, opening, people, roles
from nano_web.settings import Settings

log = logging.getLogger("nano.applications")

PERSONAL, ALL = "personal", "all"
ANYWHERE = "any"
# The entry writes here who asks. From the internal network nobody does.
SOURCE = "X-Nano-Source"
# After these mistakes of an address in these seconds, it has to wait for them to pass.
MISTAKES, PERIOD = 10, 300
# The previous key, for what is being done with it.
OVERLAP = timedelta(minutes=10)
TOO_MANY = 429
MOST = 1000  # projects in a question
MOST_PEOPLE = 100  # each one is some requests to LiteLLM


class ApplicationError(Exception):
    def __init__(self, status: int, kind: str, message: str) -> None:
        super().__init__(message)
        self.status, self.kind = status, kind


@dataclass(frozen=True)
class Caller:
    application: str
    projects: list[str]
    own_project: bool  # and nothing else: its credits are not of the people
    service: bool  # of this platform: also for who cannot have keys
    rules: list[str]  # who can use it
    claims: Row  # of the token of the person, from Keycloak


class Brake:
    """The wrong credentials of each address of outside, in the memory of this process."""

    def __init__(self) -> None:
        self.mistakes: dict[str, list[float]] = defaultdict(list)

    def closed(self, source: str) -> bool:
        now = time.monotonic()
        for name in [name for name, times in self.mistakes.items() if times[-1] < now - PERIOD]:
            del self.mistakes[name]
        return sum(when > now - PERIOD for when in self.mistakes.get(source, ())) >= MISTAKES

    def mistake(self, source: str) -> None:
        self.mistakes[source] = [*self.mistakes[source][-MISTAKES:], time.monotonic()]


brake = Brake()


def allowed_from(source: str, sources: list[str]) -> bool:
    address = ipaddress.ip_address(source)
    address = getattr(address, "ipv4_mapped", None) or address
    return ANYWHERE in sources or any(
        address in ipaddress.ip_network(network) for network in sources
    )


async def identify(request: Request) -> Caller:
    """From outside, only from its addresses, and not again and again with a wrong credential."""
    source = request.headers.get(SOURCE, "")
    if source and brake.closed(source):
        raise ApplicationError(429, "too_many_mistakes", "Try again in some minutes.")
    try:
        return await check_credential(request, source)
    except ApplicationError as problem:
        if source and problem.kind == "invalid_application":
            brake.mistake(source)
        raise


async def check_credential(request: Request, source: str) -> Caller:
    """Keycloak checks the application, and the token that comes with it."""
    message = "The credential is not valid, or cannot be used from this address."
    wrong = ApplicationError(401, "invalid_application", message)
    kind, _, encoded = request.headers.get("Authorization", "").partition(" ")
    try:
        name, _, secret = base64.b64decode(encoded, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError) as problem:
        raise wrong from problem
    # Keycloak has other clients, such as the one of the chat.
    services = request.app.state.settings.services
    async with request.app.state.pool.connection() as connection:
        if name in services:
            await connection.execute(
                "INSERT INTO applications (name, url, projects) VALUES (%s, %s, %s)"
                " ON CONFLICT (name) DO UPDATE SET url = excluded.url"
                " WHERE applications.url <> excluded.url",
                (name, services[name], [ALL]),
            )
        rows = await connection.execute(
            "SELECT projects, own_project, rules, sources FROM applications WHERE name = %s",
            (name,),
        )
        row = await rows.fetchone()
    if kind.lower() != "basic" or not row:
        raise wrong
    if source and not allowed_from(source, row["sources"]):
        # Whoever administers the platform has to know why. The one who asks, no.
        log.warning("Application %s: it asked from %s, which is not allowed", name, source)
        raise wrong
    settings: Settings = request.app.state.settings
    token = request.headers.get("X-Person-Token") or "-"
    async with httpx2.AsyncClient(timeout=30) as client:
        answer = await client.post(
            f"{settings.identity_url}/realms/nano/protocol/openid-connect/token/introspect",
            data={"client_id": name, "client_secret": secret, "token": token},
        )
    if answer.status_code == HTTPStatus.UNAUTHORIZED:
        raise wrong
    claims = answer.raise_for_status().json()
    service = name in services
    return Caller(name, row["projects"], row["own_project"], service, row["rules"], claims)


async def find_person(request: Request) -> tuple[Caller, people.Person]:
    caller = await identify(request)
    claims, settings = caller.claims, request.app.state.settings
    person = people.Person(claims.get("sub", ""), claims.get("email", "").lower(), enabled=True)
    if (
        not claims["active"]
        or claims.get("client_id") != caller.application
        or not people.allowed(person, settings.email_domains)
    ):
        message = "The token of the person is not valid for this application, or has expired."
        raise ApplicationError(401, "invalid_person", message)
    if caller.rules:
        async with people.open_reader(settings) as reader:
            if not await access.allowed(reader, caller.rules, person):
                message = (
                    "This person cannot use this application: an administrator chooses who can."
                )
                raise ApplicationError(403, "not_allowed", message)
    return caller, person


def unique(info: Row) -> str:
    """Another one if the project is deleted and created again. `credit.py` has the same."""
    created = datetime.fromisoformat(info["created_at"]).timestamp()
    return hashlib.sha256(f"{info['team_id']} {created}".encode()).hexdigest()[:32]


def limit(info: Row, own: Row | None) -> Row:
    """The one that is going to be exhausted first, of the project or of the person in it. And the
    one of the person, if they have it: they look at theirs."""
    items = [{**info, "of": "project"}, *([{**own, "of": "person"}] if own else [])]
    left = [
        (max(0, item["max_budget"] - (item["spend"] or 0)), item)
        for item in items
        if item.get("max_budget") is not None
    ]
    nothing: tuple[float | None, Row] = (None, {})
    remaining, item = min(left, key=lambda pair: pair[0]) if left else nothing
    return {
        "limit": item.get("max_budget"),
        "limit_remaining": remaining,
        "limit_reset": item.get("budget_reset_at"),
        "limit_of": item.get("of"),
        "person_limit": next(
            (
                {
                    "limit": each["max_budget"],
                    "limit_remaining": rest,
                    "limit_reset": each.get("budget_reset_at"),
                }
                for rest, each in left
                if each["of"] == "person"
            ),
            None,
        ),
    }


async def own_limit(gateway: Gateway, info: Row, person: str) -> Row | None:
    """The projects of the applications have their people in LiteLLM, and the shared ones not."""
    project = info["team_id"]
    if (info["metadata"] or {}).get("application"):
        found = await gateway.get("/team/info", team_id=project)
        for member in found["team_memberships"]:
            if member["user_id"] == person:
                return {**(member.get("litellm_budget_table") or {}), "spend": member["spend"]}
        return None
    return await limits.read(gateway, project, person)


async def describe(
    gateway: Gateway, info: Row, person: str, place: roles.Mine | None, *, service: bool
) -> Row:
    project, role = info["team_id"], place.role if place else None
    metadata, models = info["metadata"] or {}, None
    personal = project == people.PERSONAL + person
    role = roles.Role.OWNER if personal else role
    if info["models"] and "all-proxy-models" not in info["models"]:
        # With the names of the groups of models changed by the ones of their models.
        answer = await gateway.get("/v1/models", team_id=project)
        models = [model["id"] for model in answer["data"]]
    # Only the services of this platform know what it is.
    limited = place.services if service and place else None
    return {
        "id": project,
        "uid": unique(info),
        "name": info["team_alias"] or project,
        "personal": personal,
        # Nobody has one in the project of an application.
        "role": role,
        # For the applications that were made before the roles. Remove it in 0.13.
        "owner": role is roles.Role.OWNER,
        "trusted_nodes": bool(metadata.get("trusted_nodes")),
        "models": models,
        **limit(info, await own_limit(gateway, info, person)),
        **({} if limited is None else {"services": offers.allowed(limited)}),
    }


async def projects_of(
    gateway: Gateway, pool: Pool, person: str, *, service: bool = False
) -> tuple[list[Row], list[Row], dict[str, roles.Mine]]:
    """Their projects and their keys. What a consumer cannot spend with a key is only for the
    services of this platform: they keep the key, and the person never sees it."""
    mine = {
        project: found
        for project, found in (await roles.mine(pool, person)).items()
        if found.can_have_keys or service
    }
    info, shared = await asyncio.gather(
        gateway.info(person), asyncio.gather(*(gateway.team(project) for project in mine))
    )
    # In LiteLLM there are still the people of before of the shared ones.
    others = [
        team
        for team in info["teams"]
        if team["team_id"] == people.PERSONAL + person
        or (
            (team["metadata"] or {}).get("application")
            and any(member["user_id"] == person for member in team["members_with_roles"])
        )
    ]
    return [*others, *(team for team in shared if team)], info["keys"], mine


def spendable(caller: Caller, person: str, teams: list[Row]) -> list[Row]:
    """The projects of the person where the application can spend."""
    personal = {people.PERSONAL + person} if PERSONAL in caller.projects else set()
    allowed = {*caller.projects} | personal
    return [
        team
        for team in teams
        if (ALL in allowed or team["team_id"] in allowed)
        # The credits of another application are only for it.
        and (team["metadata"] or {}).get("application") in {None, caller.application}
    ]


async def own_projects(
    request: Request, gateway: Gateway, caller: Caller, person: people.Person
) -> tuple[list[Row], list[Row], dict[str, roles.Mine]]:
    """The projects of the person where it can spend, all their keys, and their roles."""
    settings = request.app.state.settings
    # They may have arrived at the platform by the application, and LiteLLM does not know them.
    known = await gateway.client.get("/v2/user/info", params={"user_id": person.id})
    metadata = (known.json()["metadata"] or {}) if known.is_success else {}
    if not people.is_complete(settings, metadata):
        await people.welcome(gateway, settings, person)
    await people.accept(gateway, request.app.state.pool, person)
    await opening.leave(settings, gateway, request.app.state.pool, person)
    teams, own_keys, mine = await projects_of(
        gateway, request.app.state.pool, person.id, service=caller.service
    )
    if caller.service:
        offered = await opening.offered(settings, request.app.state.pool, person)
        found = await asyncio.gather(*(gateway.team(project) for project in offered))
        teams, mine = [*teams, *(team for team in found if team)], {**mine, **offered}
    if caller.own_project and not spendable(caller, person.id, teams):
        await people.join(gateway, caller.application, person.id)
        log.info("Person %s: uses the application %s", person.id, caller.application)
        teams, own_keys, mine = await projects_of(gateway, request.app.state.pool, person.id)
    return spendable(caller, person.id, teams), own_keys, mine


async def show_projects(request: Request) -> Response:
    caller, person = await find_person(request)
    async with administer(request.app.state.settings) as gateway:
        teams, _, mine = await own_projects(request, gateway, caller, person)
        found = await asyncio.gather(
            *(
                describe(
                    gateway, team, person.id, mine.get(team["team_id"]), service=caller.service
                )
                for team in teams
            )
        )
    async with request.app.state.pool.connection() as connection:
        for project in found:
            await connection.execute(
                "INSERT INTO application_projects VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (caller.application, project["uid"], project["id"]),
            )
    return JSONResponse({"projects": found})


async def show_consumers(request: Request) -> Response:
    """What the consumers of a project can use, for who comes with a key and not with their
    sign-in. Only for the services of this platform."""
    caller = await identify(request)
    if not caller.service:
        raise ApplicationError(404, "not_found", "It does not exist.")
    rules = await roles.rules(request.app.state.pool, request.path_params["project"])
    return JSONResponse({"services": offers.allowed(rules.services)})


async def find_keys(
    request: Request, gateway: Gateway, caller: Caller, person: people.Person
) -> list[Row]:
    """The keys that the application already has, if it can spend in the project."""
    project = request.path_params["project"]
    teams, existing, _ = await own_projects(request, gateway, caller, person)
    if project not in {team["team_id"] for team in teams}:
        message = "It does not exist, or this application cannot spend in it for this person."
        raise ApplicationError(404, "project_not_found", message)
    return [
        key
        for key in existing
        if key["team_id"] == project
        and (key["metadata"] or {}).get("application") == caller.application
    ]


async def move_batches(settings: Settings, person: str, previous: list[str], key: str) -> None:
    """What the application left running goes on with its new key."""
    if not previous:
        return
    headers = {"Authorization": f"Bearer {settings.gateway_key}"}
    body = {"person": person, "previous": previous, "key": key}
    async with httpx2.AsyncClient(base_url=settings.batches_url, timeout=30) as client:
        (await client.put("/internal/keys", headers=headers, json=body)).raise_for_status()


async def give_key(request: Request) -> Response:
    caller, person = await find_person(request)
    settings, project = request.app.state.settings, request.path_params["project"]
    async with administer(settings) as gateway:
        previous = await find_keys(request, gateway, caller, person)
        if project in await opening.offered(settings, request.app.state.pool, person):
            await opening.join(gateway, request.app.state.pool, project, person)
        created = await keys.create(
            settings, person.id, project, caller.application, 1,
            # LiteLLM does not know who is in a shared one. It has been looked at above.
            as_administrator=not project.startswith(people.PERSONAL),
            application=caller.application,
        )  # fmt: skip
        # Before the previous ones end. If it fails, they stay as they were.
        await move_batches(settings, person.id, [key["token"] for key in previous], created["key"])
        end = datetime.now(UTC) + OVERLAP
        for key in previous:
            if datetime.fromisoformat(key["expires"]) > end:
                seconds = int(OVERLAP.total_seconds())
                await gateway.post("/key/update", {"key": key["token"], "duration": f"{seconds}s"})
    log.info("Person %s: key for %s in the project %s", person.id, caller.application, project)
    headers = {"Cache-Control": "no-store"}
    return JSONResponse({"key": created["key"], "expires": created["expires"]}, headers=headers)


async def end_key(request: Request) -> Response:
    caller, person = await find_person(request)
    async with administer(request.app.state.settings) as gateway:
        found = [key["token"] for key in await find_keys(request, gateway, caller, person)]
        if found:
            await gateway.post("/key/delete", {"keys": found})
    return Response(status_code=204)


async def read_list(request: Request, field: str, most: int) -> list[str]:
    try:
        found: list[str] = (await request.json())[field]
        valid = isinstance(found, list) and len(found) <= most
        valid = valid and all(isinstance(item, str) for item in found)
    except (ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise ApplicationError(
            400, "invalid_request", f"It needs a list `{field}`, of {most} at most."
        )
    return found


async def check_people(request: Request) -> Response:
    """Who can still use the platform, and in which of the projects of the application they are.

    It works without them, so that an application can take away what somebody no longer has.
    """
    caller = await identify(request)
    settings: Settings = request.app.state.settings
    names = await read_list(request, "ids", MOST_PEOPLE)
    known = await people.read_people(settings) if names else {}

    async with administer(settings) as gateway, people.open_reader(settings) as reader:

        async def look(name: str) -> Row:
            person = known.get(name)
            if not person or not people.allowed(person, settings.email_domains):
                return {"id": name, "active": False, "allowed": False, "projects": []}
            if not await access.allowed(reader, caller.rules, person):
                return {"id": name, "active": True, "allowed": False, "projects": []}
            all_of_them, _, _ = await projects_of(
                gateway, request.app.state.pool, name, service=caller.service
            )
            teams = spendable(caller, name, all_of_them)
            found = [{"id": team["team_id"], "uid": unique(team)} for team in teams]
            return {"id": name, "active": True, "allowed": True, "projects": found}

        found = await asyncio.gather(*(look(name) for name in dict.fromkeys(names)))
    return JSONResponse({"people": found})


async def check_projects(request: Request) -> Response:
    """Which of the projects that the application received have been deleted."""
    caller = await identify(request)
    uids = await read_list(request, "uids", MOST)
    async with request.app.state.pool.connection() as connection:
        rows = await connection.execute(
            "SELECT uid, project FROM application_projects"
            " WHERE application = %s AND uid = ANY(%s)",
            (caller.application, uids),
        )
        given = {row["uid"]: row["project"] async for row in rows}
    deleted = []
    async with administer(request.app.state.settings) as gateway:
        for uid, project in given.items():
            answer = await gateway.client.get("/team/info", params={"team_id": project})
            if (
                answer.status_code == HTTPStatus.NOT_FOUND
                or unique(answer.raise_for_status().json()["team_info"]) != uid
            ):
                deleted.append(uid)
    return JSONResponse({"deleted": deleted})


def answering(
    handler: Callable[[Request], Awaitable[Response]],
) -> Callable[[Request], Awaitable[Response]]:
    async def handle(request: Request) -> Response:
        try:
            return await handler(request)
        except ApplicationError as problem:
            error = {"type": problem.kind, "message": str(problem)}
            busy = {"Retry-After": str(PERIOD)} if problem.status == TOO_MANY else {}
            return JSONResponse({"error": error}, problem.status, busy)
        except httpx2.HTTPError:
            log.exception("The application could not be answered")
            error = {"type": "busy", "message": "The platform is busy. Try again later."}
            return JSONResponse({"error": error}, 503, {"Retry-After": "5"})

    return handle


ROUTES = [
    Route("/applications/projects", answering(show_projects)),
    Route("/applications/projects/check", answering(check_projects), methods=["POST"]),
    Route("/applications/people/check", answering(check_people), methods=["POST"]),
    Route("/applications/projects/{project}/consumers", answering(show_consumers)),
    Route("/applications/projects/{project}/key", answering(give_key), methods=["PUT"]),
    Route("/applications/projects/{project}/key", answering(end_key), methods=["DELETE"]),
]
