"""Applications of the organization, which spend in the name of who has signed in to them.

Each one is a client of Keycloak. It calls with its own credential and the token of the person,
and Keycloak says if both are good, and if the token was issued to that application. What it
obtains is a key of LiteLLM of that person, so the budgets and the limits are the same as always.
"""

import asyncio
import base64
import binascii
import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx2
from nano.gateway import Gateway, Row, administer
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from nano_web import keys, people
from nano_web.settings import Settings

log = logging.getLogger("nano.applications")

PERSONAL, ALL = "personal", "all"
# The previous key, for what is being done with it.
OVERLAP = timedelta(minutes=10)
MOST = 1000  # identifiers in a question


class ApplicationError(Exception):
    def __init__(self, status: int, kind: str, message: str) -> None:
        super().__init__(message)
        self.status, self.kind = status, kind


@dataclass(frozen=True)
class Caller:
    application: str
    projects: list[str]
    claims: Row  # of the token of the person, from Keycloak


async def identify(request: Request) -> Caller:
    """Keycloak checks the application, and the token that comes with it."""
    wrong = ApplicationError(401, "invalid_application", "The credential is not valid.")
    kind, _, encoded = request.headers.get("Authorization", "").partition(" ")
    try:
        name, _, secret = base64.b64decode(encoded, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError) as problem:
        raise wrong from problem
    # Keycloak has other clients, such as the one of the chat.
    async with request.app.state.pool.connection() as connection:
        rows = await connection.execute(
            "SELECT projects FROM applications WHERE name = %s", (name,)
        )
        row = await rows.fetchone()
    if kind.lower() != "basic" or not row:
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
    return Caller(name, row["projects"], answer.raise_for_status().json())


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
    return caller, person


def unique(info: Row) -> str:
    """Another one if the project is deleted and created again. `credit.py` has the same."""
    created = datetime.fromisoformat(info["created_at"]).timestamp()
    return hashlib.sha256(f"{info['team_id']} {created}".encode()).hexdigest()[:32]


def limit(found: Row, person: str) -> Row:
    """The one that is going to be exhausted first, of the project or of the person in it."""
    info = found["team_info"]
    items = [info]
    for member in found["team_memberships"]:
        if member["user_id"] == person:
            items.append({**(member.get("litellm_budget_table") or {}), "spend": member["spend"]})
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
    }


async def describe(gateway: Gateway, project: str, person: str) -> Row:
    found = await gateway.get("/team/info", team_id=project)
    info = found["team_info"]
    metadata, models = info["metadata"] or {}, None
    if info["models"] and "all-proxy-models" not in info["models"]:
        # With the names of the groups of models changed by the ones of their models.
        answer = await gateway.get("/v1/models", team_id=project)
        models = [model["id"] for model in answer["data"]]
    return {
        "id": project,
        "uid": unique(info),
        "name": info["team_alias"] or project,
        "personal": project == people.PERSONAL + person,
        "owner": person in metadata.get("owners", []),
        "trusted_nodes": bool(metadata.get("trusted_nodes")),
        "models": models,
        **limit(found, person),
    }


async def own_projects(
    request: Request, gateway: Gateway, caller: Caller, person: people.Person
) -> tuple[list[str], list[Row]]:
    """The projects of the person where it can spend, and all the keys of the person."""
    settings, personal = request.app.state.settings, people.PERSONAL + person.id
    # They may have arrived at the platform by the application, and LiteLLM does not know them.
    known = await gateway.client.get("/v2/user/info", params={"user_id": person.id})
    metadata = (known.json()["metadata"] or {}) if known.is_success else {}
    if not people.is_complete(settings, metadata):
        await people.welcome(gateway, settings, person)
    await people.accept(gateway, request.app.state.pool, person)
    info = await gateway.info(person.id)
    names = [
        team["team_id"]
        for team in info["teams"]
        if any(member["user_id"] == person.id for member in team["members_with_roles"])
    ]
    allowed = {*caller.projects} | ({personal} if PERSONAL in caller.projects else set())
    return [name for name in names if ALL in allowed or name in allowed], info["keys"]


async def show_projects(request: Request) -> Response:
    caller, person = await find_person(request)
    async with administer(request.app.state.settings) as gateway:
        names, _ = await own_projects(request, gateway, caller, person)
        found = await asyncio.gather(*(describe(gateway, name, person.id) for name in names))
    async with request.app.state.pool.connection() as connection:
        for project in found:
            await connection.execute(
                "INSERT INTO application_projects VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (caller.application, project["uid"], project["id"]),
            )
    return JSONResponse({"projects": found})


async def find_keys(
    request: Request, gateway: Gateway, caller: Caller, person: people.Person
) -> list[Row]:
    """The keys that the application already has, if it can spend in the project."""
    project = request.path_params["project"]
    names, existing = await own_projects(request, gateway, caller, person)
    if project not in names:
        message = "It does not exist, or this application cannot spend in it for this person."
        raise ApplicationError(404, "project_not_found", message)
    return [
        key
        for key in existing
        if key["team_id"] == project
        and (key["metadata"] or {}).get("application") == caller.application
    ]


async def give_key(request: Request) -> Response:
    caller, person = await find_person(request)
    settings, project = request.app.state.settings, request.path_params["project"]
    async with administer(settings) as gateway:
        previous = await find_keys(request, gateway, caller, person)
        created = await keys.create(
            settings, person.id, project, caller.application, 1, application=caller.application
        )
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


async def check_projects(request: Request) -> Response:
    """Which of the projects that the application received have been deleted."""
    caller = await identify(request)
    try:
        uids = (await request.json())["uids"]
        valid = len(uids) <= MOST and all(isinstance(uid, str) for uid in uids)
    except (ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise ApplicationError(
            400, "invalid_request", f"It needs a list `uids`, of {MOST} at most."
        )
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
            return JSONResponse({"error": error}, problem.status)
        except httpx2.HTTPError:
            log.exception("The application could not be answered")
            error = {"type": "busy", "message": "The platform is busy. Try again later."}
            return JSONResponse({"error": error}, 503, {"Retry-After": "5"})

    return handle


ROUTES = [
    Route("/applications/projects", answering(show_projects)),
    Route("/applications/projects/check", answering(check_projects), methods=["POST"]),
    Route("/applications/projects/{project}/key", answering(give_key), methods=["PUT"]),
    Route("/applications/projects/{project}/key", answering(end_key), methods=["DELETE"]),
]
