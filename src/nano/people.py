"""People, who are in Keycloak, and their keys and personal projects, which are in LiteLLM.

Each person has a personal project with their own budget, for the chat and for their keys.
LiteLLM does not know when somebody arrives, or is disabled, in Keycloak: it is looked at in
each sign-in of the chat, and periodically by the worker. The account of `nano` in Keycloak
can only read people.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import httpx2

from nano.database import Pool
from nano.settings import Settings

log = logging.getLogger("nano.people")

LOCK = 3  # one check at a time
PAGE = 100
RECENT = 600  # seconds since somebody arrived
PERSONAL = "personal-"  # the start of the identifiers of the personal projects
# What the members of a project can do with its keys, and only with their own.
PERMISSIONS = ["/key/generate", "/key/delete", "/key/info", "/key/list"]
Row = dict[str, Any]


@dataclass(frozen=True)
class Person:
    id: str
    email: str
    enabled: bool


def allowed(person: Person, domains: tuple[str, ...]) -> bool:
    """Whether they can use the platform."""
    return person.enabled and (not domains or person.email.rpartition("@")[2] in domains)


async def read_people(settings: Settings, **search: str) -> dict[str, Person]:
    """Everybody who has signed in at least once, or only those of the search."""
    url = settings.identity_url
    credentials = {
        "grant_type": "client_credentials",
        "client_id": "nano",
        "client_secret": settings.identity_secret,
    }
    found: dict[str, Person] = {}
    async with httpx2.AsyncClient(timeout=30) as client:
        path = f"{url}/realms/nano/protocol/openid-connect/token"
        answer = (await client.post(path, data=credentials)).raise_for_status()
        headers = {"Authorization": f"Bearer {answer.json()['access_token']}"}
        first = 0
        while True:
            answer = await client.get(
                f"{url}/admin/realms/nano/users",
                params={**search, "first": str(first), "max": str(PAGE)},
                headers=headers,
            )
            users = answer.raise_for_status().json()
            for user in users:
                # The account of a client, such as the one of `nano`.
                if user["username"].startswith("service-account-"):
                    continue
                address = user.get("email", "").lower()
                found[user["id"]] = Person(user["id"], address, user["enabled"])
            first += PAGE
            if len(users) < PAGE:
                return found


class Gateway:
    """The administration of LiteLLM."""

    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def get(self, path: str, **options: str) -> Any:
        return (await self.client.get(path, params=options)).raise_for_status().json()

    async def post(self, path: str, body: Row, allow: Collection[int] = ()) -> None:
        answer = await self.client.post(path, json=body)
        if answer.status_code not in allow:
            answer.raise_for_status()

    async def pages(self, path: str, name: str, **options: str) -> list[Row]:
        found: list[Row] = []
        page = pages = 1
        while page <= pages:
            answer = await self.client.get(path, params={**options, "page": str(page)})
            content = answer.raise_for_status().json()
            found += content[name]
            page, pages = page + 1, content["total_pages"]
        return found

    async def users(self) -> list[Row]:
        return await self.pages("/user/list", "users", page_size=str(PAGE))

    async def keys(self, person: str) -> list[Row]:
        options = {"user_id": person, "return_full_object": "true", "size": str(PAGE)}
        return await self.pages("/key/list", "keys", **options)

    async def info(self, person: str) -> dict[str, list[Row]]:
        """Their projects and their keys. With many projects, `/user/info` is much slower."""
        options = {"user_id": person, "page_size": str(PAGE)}
        teams, keys = await asyncio.gather(
            self.pages("/v2/team/list", "teams", **options), self.keys(person)
        )
        return {"teams": teams, "keys": keys}


@asynccontextmanager
async def administer(settings: Settings) -> AsyncIterator[Gateway]:
    headers = {"Authorization": f"Bearer {settings.gateway_key}"}
    async with httpx2.AsyncClient(
        base_url=settings.gateway_url, headers=headers, timeout=30
    ) as client:
        yield Gateway(client)


async def set_blocked(gateway: Gateway, person: str, metadata: Row, *, blocked: bool) -> None:
    """Block all the keys of a person, or only unblock the ones that were blocked here.

    The list is kept in the gateway before blocking, so that a key that an administrator
    blocked by hand stays blocked.
    """
    ours: list[str] = metadata.get("blocked_keys", [])
    if blocked:
        new = [key["token"] for key in await gateway.keys(person) if not key["blocked"]]
        if new:
            metadata = {**metadata, "blocked_keys": sorted({*ours, *new})}
            await gateway.post("/user/update", {"user_id": person, "metadata": metadata})
            log.info("Person %s: %d keys blocked", person, len(new))
        for key in new:
            await gateway.post("/key/block", {"key": key})
    elif ours:
        for key in {key["token"] for key in await gateway.keys(person)} & set(ours):
            await gateway.post("/key/unblock", {"key": key})
        metadata = {**metadata, "blocked_keys": []}
        await gateway.post("/user/update", {"user_id": person, "metadata": metadata})
        log.info("Person %s: keys unblocked", person)


def chat_key(settings: Settings, person: str) -> str:
    """The key that the chat uses for a person. See `config/librechat/librechat.yaml`."""
    return f"sk-{settings.chat_secret}-{person}"


def is_complete(settings: Settings, metadata: Row) -> bool:
    return "personal" in metadata and bool(metadata.get("chat") or not settings.chat_secret)


async def welcome(gateway: Gateway, settings: Settings, person: Person) -> Row:
    """Create the personal project of a person, or what is missing of it.

    Return the metadata of the person, which says that it is complete.
    """
    exists = {HTTPStatus.BAD_REQUEST, HTTPStatus.CONFLICT}
    user: Row = {"user_id": person.id, "user_alias": person.email, "metadata": {"person": True}}
    user |= {"user_role": "internal_user", "auto_create_key": False}
    await gateway.post("/user/new", user, allow=exists)
    saved = await gateway.get("/v2/user/info", user_id=person.id)
    metadata: Row = saved["metadata"] or {}
    if is_complete(settings, metadata):
        return metadata

    quota: Row = {
        "max_budget": settings.personal_budget,
        "budget_duration": settings.personal_period,
    }
    team: Row = {"team_id": PERSONAL + person.id, "team_alias": person.email, **quota}
    team |= {"metadata": {"personal": True}, "team_member_permissions": PERMISSIONS}
    await gateway.post("/team/new", team, allow=exists)
    await join(gateway, PERSONAL + person.id, person.id)
    # If it neither existed nor could be created, this fails.
    await gateway.get("/team/info", team_id=PERSONAL + person.id)
    if settings.chat_secret:
        secret = chat_key(settings, person.id)
        key: Row = {"key": secret, "key_alias": f"chat-{person.id}", "metadata": {"chat": True}}
        key |= {"user_id": person.id, "team_id": PERSONAL + person.id}
        await gateway.post("/key/generate", key, allow=exists)
        await gateway.get("/key/info", key=secret)
    metadata = {"personal": quota, **metadata, "person": True, "chat": bool(settings.chat_secret)}
    await gateway.post("/user/update", {"user_id": person.id, "metadata": metadata})
    log.info("Person %s: personal project ready", person.id)
    return metadata


async def join(gateway: Gateway, project: str, person: str) -> None:
    """Being already a member, or a project that was deleted, is not a problem.

    With the members in `/team/new`, LiteLLM takes a while to list the project of each one.
    """
    member = {"role": "user", "user_id": person}
    allow = {HTTPStatus.BAD_REQUEST, HTTPStatus.CONFLICT, HTTPStatus.NOT_FOUND}
    await gateway.post("/team/member_add", {"team_id": project, "member": member}, allow=allow)


async def accept(gateway: Gateway, pool: Pool, person: Person) -> None:
    """Put a person who has signed in in the projects to which they are invited."""
    email = person.email.lower()
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT project FROM invitations WHERE email = %s AND expires_at > now()", (email,)
        )
        for project in [row["project"] async for row in rows]:
            await join(gateway, project, person.id)
            await connection.execute(
                "DELETE FROM invitations WHERE project = %s AND email = %s", (project, email)
            )
            log.info("Person %s: joined the project %s", person.id, project)


async def accept_all(gateway: Gateway, pool: Pool, present: list[Person]) -> None:
    """For who signed in when it failed. It also deletes the old invitations."""
    async with pool.connection() as connection:
        await connection.execute("DELETE FROM invitations WHERE expires_at <= now()")
        rows = await connection.execute("SELECT DISTINCT email FROM invitations")
        invited = {row["email"] async for row in rows}
    for person in present:
        if person.email.lower() in invited:
            await accept(gateway, pool, person)


async def welcome_recent(settings: Settings, pool: Pool) -> None:
    """The person who is signing in now is already in Keycloak."""
    since = int((time.time() - RECENT) * 1000)
    people = await read_people(settings, createdAfter=str(since))
    async with administer(settings) as gateway:
        for person in people.values():
            if allowed(person, settings.email_domains):
                await welcome(gateway, settings, person)
                await accept(gateway, pool, person)


async def update_quota(gateway: Gateway, settings: Settings, person: str, metadata: Row) -> Row:
    """Carry a new default to who still has the previous one, and not a budget of their own."""
    quota = {"max_budget": settings.personal_budget, "budget_duration": settings.personal_period}
    if metadata["personal"] == quota:
        return metadata
    team = PERSONAL + person
    current = (await gateway.get("/team/info", team_id=team))["team_info"]
    if all(current[name] == value for name, value in metadata["personal"].items()):
        await gateway.post("/team/update", {"team_id": team, **quota})
    metadata = {**metadata, "personal": quota}
    await gateway.post("/user/update", {"user_id": person, "metadata": metadata})
    return metadata


async def check(settings: Settings, pool: Pool) -> None:
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        # If this fails, nobody is blocked.
        people = await read_people(settings)
        async with administer(settings) as gateway:
            users = {user["user_id"]: user["metadata"] or {} for user in await gateway.users()}
            for name in users.keys() | people.keys():
                metadata = users.get(name, {})
                usable = name in people and allowed(people[name], settings.email_domains)
                if usable and not is_complete(settings, metadata):
                    metadata = await welcome(gateway, settings, people[name])
                elif usable:
                    metadata = await update_quota(gateway, settings, name, metadata)
                # Any other user was added by an administrator, and is not touched.
                if metadata.get("person") or name in (users.keys() & people.keys()):
                    await set_blocked(gateway, name, metadata, blocked=not usable)
            present = [who for who in people.values() if allowed(who, settings.email_domains)]
            await accept_all(gateway, pool, present)


async def repeat(settings: Settings, pool: Pool) -> None:
    while True:
        try:
            await check(settings, pool)
        except Exception as problem:
            log.error("The check of the people failed: %s", problem)
        await asyncio.sleep(settings.people_seconds)
