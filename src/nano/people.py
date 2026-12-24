"""People, who are in Keycloak, and their keys, which are in LiteLLM.

LiteLLM does not know when somebody is disabled in Keycloak: the worker looks at it
periodically, and blocks their keys. The account of `nano` in Keycloak can only read people.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx2

from nano.database import Pool
from nano.settings import Settings

log = logging.getLogger("nano.people")

LOCK = 3  # one check at a time
PAGE = 100
Row = dict[str, Any]


@dataclass(frozen=True)
class Person:
    id: str
    email: str
    enabled: bool


def allowed(person: Person, domains: tuple[str, ...]) -> bool:
    """Whether they can use the platform."""
    return person.enabled and (not domains or person.email.rpartition("@")[2] in domains)


async def read_people(settings: Settings, email: str | None = None) -> dict[str, Person]:
    """Everybody who has signed in at least once, or only who has that email."""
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
        search = {"email": email, "exact": "true"} if email else {}
        first = 0
        while True:
            answer = await client.get(
                f"{url}/admin/realms/nano/users",
                params={**search, "first": str(first), "max": str(PAGE)},
                headers=headers,
            )
            users = answer.raise_for_status().json()
            for user in users:
                address = user.get("email", "").lower()
                found[user["id"]] = Person(user["id"], address, user["enabled"])
            first += PAGE
            if len(users) < PAGE:
                return found


class Gateway:
    """The administration of LiteLLM."""

    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def post(self, path: str, **body: Any) -> Any:
        return (await self.client.post(path, json=body)).raise_for_status().json()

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
            await gateway.post("/user/update", user_id=person, metadata=metadata)
            log.info("Person %s: %d keys blocked", person, len(new))
        for key in new:
            await gateway.post("/key/block", key=key)
    elif ours:
        for key in {key["token"] for key in await gateway.keys(person)} & set(ours):
            await gateway.post("/key/unblock", key=key)
        await gateway.post(
            "/user/update", user_id=person, metadata={**metadata, "blocked_keys": []}
        )
        log.info("Person %s: keys unblocked", person)


async def check(settings: Settings, pool: Pool) -> None:
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        # If this fails, nobody is blocked.
        people = await read_people(settings)
        async with administer(settings) as gateway:
            for user in await gateway.users():
                name, metadata = user["user_id"], user["metadata"] or {}
                if name in people and not metadata.get("person"):
                    # To recognize them if they are deleted from Keycloak.
                    metadata = {**metadata, "person": True}
                    await gateway.post("/user/update", user_id=name, metadata=metadata)
                # Any other was added by an administrator, and is not touched.
                if metadata.get("person"):
                    usable = name in people and allowed(people[name], settings.email_domains)
                    await set_blocked(gateway, name, metadata, blocked=not usable)


async def repeat(settings: Settings, pool: Pool) -> None:
    while True:
        try:
            await check(settings, pool)
        except Exception as problem:
            log.error("The check of the people failed: %s", problem)
        await asyncio.sleep(settings.people_seconds)
