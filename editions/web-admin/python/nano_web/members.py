"""The members of a project, which its owners manage on the page.

They are in LiteLLM. Only the invitations of who has never signed in are in our database.
Whoever calls these functions has to check before that the person is an owner.
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from nano.database import Pool
from nano.gateway import administer

from nano_web import people
from nano_web.settings import Settings

INVITATION_DAYS = 30
MAXIMUM = 1_000_000  # credits
EMAILS = 200  # at most, in one form
# Only to find mistakes: the identity provider says which ones exist.
EMAIL = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+")
log = logging.getLogger("nano.members")


@dataclass(frozen=True)
class Member:
    id: str
    email: str
    owner: bool
    spend: float
    limit: float | None

    @property
    def stopped(self) -> bool:
        return self.limit is not None and self.spend >= self.limit


@dataclass(frozen=True)
class Invitation:
    email: str
    expires: datetime


def read(info: dict[str, Any]) -> list[Member]:
    """From the answer of LiteLLM about a team."""
    team = info["team_info"]
    owners = (team["metadata"] or {}).get("owners", [])
    spend = {item["user_id"]: item for item in info["team_memberships"]}
    found = []
    for member in team["members_with_roles"]:
        name = member["user_id"]
        if name == "default_user_id":  # LiteLLM adds it to every team
            continue
        own = spend.get(name) or {}
        found.append(
            Member(
                id=name,
                email=member.get("user_alias") or name,
                owner=name in owners,
                spend=own.get("spend") or 0,
                limit=(own.get("litellm_budget_table") or {}).get("max_budget"),
            )
        )
    return sorted(found, key=lambda member: (-member.spend, member.email))


def split_emails(text: str) -> tuple[list[str], list[str]]:
    """The emails of the form, and what is not an email."""
    words = dict.fromkeys(word for word in re.split(r"[\s,;]+", text.lower()) if word)
    good = [word for word in words if EMAIL.fullmatch(word)]
    return good, [word for word in words if word not in good]


async def invitations(pool: Pool, project: str) -> list[Invitation]:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT email, expires_at FROM invitations"
            " WHERE project = %s AND NOT owner AND expires_at > now() ORDER BY email",
            (project,),
        )
        return [Invitation(row["email"], row["expires_at"]) async for row in rows]


async def add(settings: Settings, pool: Pool, project: str, emails: list[str], owner: str) -> None:
    """Whoever has signed in before joins now, and the rest when they do it."""
    async with administer(settings) as gateway:
        for email in emails:
            async with pool.connection() as connection:
                await connection.execute(
                    "INSERT INTO invitations VALUES (%s, %s, now() + make_interval(days => %s))"
                    " ON CONFLICT (project, email) DO UPDATE"
                    " SET expires_at = greatest(invitations.expires_at, excluded.expires_at)",
                    (project, email, INVITATION_DAYS),
                )
            log.info("Person %s: invited %s to the project %s", owner, email, project)
            # After writing it: if they sign in at this moment, one of the two sees the other.
            for person in (await people.read_people(settings, email=email, exact="true")).values():
                if people.allowed(person, settings.email_domains):
                    await people.welcome(gateway, settings, person)
                    await people.accept(gateway, pool, person)


async def cancel(pool: Pool, project: str, email: str, owner: str) -> None:
    async with pool.connection() as connection:
        await connection.execute(
            "DELETE FROM invitations WHERE project = %s AND email = %s AND NOT owner",
            (project, email),
        )
    log.info("Person %s: cancelled the invitation of %s to %s", owner, email, project)


async def limit(
    settings: Settings, project: str, person: str, credit: float | None, owner: str
) -> None:
    async with administer(settings) as gateway:
        body = {"team_id": project, "user_id": person, "max_budget_in_team": credit}
        await gateway.post("/team/member_update", body)
    log.info("Person %s: limit of %s in %s: %s", owner, person, project, credit)


async def remove(settings: Settings, project: str, person: str, owner: str) -> None:
    """LiteLLM also deletes their keys of the project."""
    async with administer(settings) as gateway:
        await gateway.post("/team/member_delete", {"team_id": project, "user_id": person})
    log.info("Person %s: removed %s from the project %s", owner, person, project)


async def delete(settings: Settings, pool: Pool, project: str, owner: str) -> None:
    """LiteLLM also deletes its keys. Nobody who was invited joins another one with its name."""
    async with administer(settings) as gateway:
        await gateway.post("/team/delete", {"team_ids": [project]})
    async with pool.connection() as connection:
        await connection.execute("DELETE FROM invitations WHERE project = %s", (project,))
    log.info("Person %s: deleted the project %s", owner, project)
