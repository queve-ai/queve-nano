"""The API keys of each person, and the ones of a project, from the page.

`nano` acts with a temporary key of the person, and not as an administrator: LiteLLM decides
in which projects they can create keys, and which ones they can revoke. The ones of a project are
of nobody: its owners manage them, and here it is seen who is one.
"""

import secrets
from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from nano.gateway import Gateway, Row, administer

from nano_web.settings import Settings

PERIODS = (30, 180, 365)  # days
NAME = 60  # characters at most
WEEK = "7d"
NOBODY = {None, "", "default_user_id"}  # the last one is what LiteLLM writes from its own page


@dataclass(frozen=True)
class Key:
    token: str  # its hash, which is not secret
    name: str
    hint: str
    spend: float
    expires: datetime | None
    blocked: bool
    limit: float | None = None
    by: str = ""  # who created one of a project


@asynccontextmanager
async def act_as(settings: Settings, person: str) -> AsyncIterator[Gateway]:
    """The gateway, with the permissions of a person. The key cannot use models."""
    async with administer(settings) as gateway:
        body = {"user_id": person, "duration": "1m", "max_budget": 0}
        answer = await gateway.client.post(
            "/key/generate", json={**body, "metadata": {"temporary": True}}
        )
        secret = answer.raise_for_status().json()["key"]
        gateway.client.headers["Authorization"] = f"Bearer {secret}"
        try:
            yield gateway
        finally:
            gateway.client.headers["Authorization"] = f"Bearer {settings.gateway_key}"
            await gateway.post("/key/delete", {"keys": [secret]})


def read(info: dict[str, Any], project: str, services: Collection[str] = ()) -> list[Key]:
    """The keys of a person in a project, without the ones that the platform uses for them: the chat
    and its services."""
    found = []
    for key in info["keys"]:
        metadata = key["metadata"] or {}
        if key["team_id"] != project or metadata.get("chat"):
            continue
        if metadata.get("application") in services:
            continue
        found.append(describe(key))
    return sorted(found, key=lambda key: key.name.lower())


def describe(key: Row) -> Key:
    metadata, expires = key["metadata"] or {}, key["expires"]
    return Key(
        token=key["token"],
        name=metadata.get("name") or key["key_alias"] or key["key_name"],
        hint=key["key_name"],
        spend=key["spend"] or 0,
        expires=datetime.fromisoformat(expires) if expires else None,
        blocked=bool(key["blocked"]),
        limit=key.get("max_budget"),
        by=metadata.get("by") or "",
    )


async def of_project(gateway: Gateway, project: str) -> list[Key]:
    """The ones of nobody, also those that an administrator has created in LiteLLM. Not the ones
    with which a service of the platform asks for its people."""
    found = [
        describe(key)
        for key in await gateway.project_keys(project)
        if key["user_id"] in NOBODY
        and not {"service", "chat", "application"} & (key["metadata"] or {}).keys()
    ]
    return sorted(found, key=lambda key: key.name.lower())


async def create(  # noqa: PLR0913
    settings: Settings,
    person: str | None,
    project: str,
    name: str,
    days: int,
    *,
    as_administrator: bool = False,
    limit: float | None = None,
    **metadata: Any,
) -> dict[str, Any]:
    """Return what LiteLLM answers, with the key and when it expires.

    LiteLLM does not know who is in a shared project, so there it is not done as the person. Without
    a person, it is of the project.
    """
    acting = act_as(settings, person) if person and not as_administrator else administer(settings)
    async with acting as gateway:
        body = {
            **({"user_id": person} if person else {}),
            **({} if limit is None else {"max_budget": limit}),
            # Always: a key without a project would not have a budget.
            "team_id": project,
            # It has to be unique in the whole platform, so it cannot be the name.
            "key_alias": f"key-{secrets.token_hex(8)}",
            "metadata": {"name": name, **metadata},
            "duration": f"{days}d",
            # Without a limit, but its spend starts again from zero each week.
            "budget_duration": WEEK,
        }
        answer = await gateway.client.post("/key/generate", json=body)
        created: dict[str, Any] = answer.raise_for_status().json()
        return created


async def revoke(settings: Settings, person: str, token: str) -> None:
    async with act_as(settings, person) as gateway:
        await gateway.post("/key/delete", {"keys": [token]})
