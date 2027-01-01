"""The members of a project, which its owners manage on the page.

Who they are is in our database (see `roles.py`), and what they have spent, in LiteLLM.
Whoever calls these functions has to check before that the person is an owner.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, replace
from datetime import datetime

from nano.database import Pool
from nano.gateway import Gateway, administer
from psycopg import sql

from nano_web import limits, offers, people, roles
from nano_web.roles import Role
from nano_web.settings import Settings

INVITATION_DAYS = 30
INVITED = 200  # that the page shows
MAXIMUM = 1_000_000  # credits
EMAILS = 200  # at most, in one form
# Only to find mistakes: the identity provider says which ones exist.
EMAIL = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+")
log = logging.getLogger("nano.members")


PAGE = 50  # people in each page: the spend of each one is a request to LiteLLM


@dataclass(frozen=True)
class Member:
    id: str
    email: str
    role: Role
    spend: float
    limit: float | None  # the one that is applied
    own_limit: bool  # and not the one of all the consumers

    @property
    def stopped(self) -> bool:
        return self.limit is not None and self.spend >= self.limit


@dataclass(frozen=True)
class Invitation:
    email: str
    role: Role
    expires: datetime | None  # an owner that the administrator has chosen can wait forever


@dataclass(frozen=True)
class Page:
    members: list[Member]
    total: int
    number: int

    @property
    def last(self) -> int:
        return max(1, -(-self.total // PAGE))


async def complete(gateway: Gateway, place: roles.Place, rules: roles.Rules) -> Member:
    own = await limits.read(gateway, place.project, place.person)
    return Member(
        id=place.person,
        email=place.email,
        role=place.role,
        spend=own["spend"] if own else 0,
        limit=rules.limit(place),
        own_limit=place.credit is not None,
    )


async def read(  # noqa: PLR0913
    gateway: Gateway, pool: Pool, project: str, search: str, number: int, *, everybody: bool = False
) -> Page:
    """First the owners, and then the editors. With thousands of people, by pages."""
    rules = await roles.rules(pool, project)
    places, total = await roles.search(
        pool, project, search, PAGE, (number - 1) * PAGE, everybody=everybody
    )
    found = await asyncio.gather(*(complete(gateway, place, rules) for place in places))
    return Page(list(found), total, number)


def split_emails(text: str) -> tuple[list[str], list[str]]:
    """The emails of the form, and what is not an email."""
    words = dict.fromkeys(word for word in re.split(r"[\s,;]+", text.lower()) if word)
    good = [word for word in words if EMAIL.fullmatch(word)]
    return good, [word for word in words if word not in good]


async def invitations(pool: Pool, project: str) -> list[Invitation]:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT email, role, nullif(expires_at, 'infinity') AS expires FROM invitations"
            " WHERE project = %s AND expires_at > now() ORDER BY email LIMIT %s",
            (project, INVITED),
        )
        return [Invitation(row["email"], Role(row["role"]), row["expires"]) async for row in rows]


async def add(  # noqa: PLR0913, PLR0917
    settings: Settings, pool: Pool, project: str, emails: list[str], role: Role, owner: str
) -> None:
    """Whoever has signed in before joins now, and the rest when they do it."""
    async with administer(settings) as gateway:
        for email in emails:
            async with pool.connection() as connection:
                await connection.execute(
                    "INSERT INTO invitations (project, email, role, expires_at)"
                    " VALUES (%s, %s, %s, now() + make_interval(days => %s))"
                    " ON CONFLICT (project, email) DO UPDATE SET role = excluded.role,"
                    " expires_at = greatest(invitations.expires_at, excluded.expires_at)",
                    (project, email, role, INVITATION_DAYS),
                )
            log.info("Person %s: invited %s to the project %s: %s", owner, email, project, role)
            # After writing it: if they sign in at this moment, one of the two sees the other.
            for person in (await people.read_people(settings, email=email, exact="true")).values():
                if people.allowed(person, settings.email_domains):
                    await people.welcome(gateway, settings, person)
                    await people.accept(gateway, pool, person)


async def cancel(pool: Pool, project: str, email: str, owner: str) -> None:
    async with pool.connection() as connection:
        await connection.execute(
            "DELETE FROM invitations WHERE project = %s AND email = %s", (project, email)
        )
    log.info("Person %s: cancelled the invitation of %s to %s", owner, email, project)


async def end_keys(gateway: Gateway, project: str, person: str) -> None:
    found = [key["token"] for key in await gateway.keys(person) if key["team_id"] == project]
    if found:
        await gateway.post("/key/delete", {"keys": found})


async def end_keys_of(gateway: Gateway, project: str, people: set[str]) -> None:
    """Most of them do not have any."""
    keys = await gateway.project_keys(project) if people else []
    found = [key["token"] for key in keys if key["user_id"] in people]
    for start in range(0, len(found), PAGE):
        await gateway.post("/key/delete", {"keys": found[start : start + PAGE]})


async def write_types(
    gateway: Gateway, project: str, people: set[str], types: list[str] | None
) -> None:
    """What the keys of these people can use from now on: all, without `types`. Not the ones of
    the applications, that never give them to the person."""
    for key in await gateway.project_keys(project) if people else []:
        metadata = key["metadata"] or {}
        if key["user_id"] in people and not metadata.get("application"):
            metadata = {**metadata, "types": types}
            await gateway.post("/key/update", {"key": key["token"], "metadata": metadata})


async def change(  # noqa: PLR0913, PLR0917
    settings: Settings,
    pool: Pool,
    before: roles.Place,
    role: Role,
    credit: float | None,
    owner: str,
) -> None:
    after = replace(before, role=role, credit=credit)
    await roles.change(pool, before.project, before.person, role, credit)
    rules = await roles.rules(pool, before.project)
    async with administer(settings) as gateway:
        await limits.apply(gateway, after)
        if not rules.can_have_keys(role):
            await end_keys(gateway, before.project, before.person)
        elif role is Role.CONSUMER:
            await write_types(gateway, before.project, {before.person}, offers.types(rules.models))
        elif before.role is Role.CONSUMER:
            await write_types(gateway, before.project, {before.person}, None)
    log.info(
        "Person %s: %s in %s: %s, limit %s", owner, before.person, before.project, role, credit
    )


async def set_rules(
    settings: Settings, pool: Pool, project: str, new: roles.Rules, owner: str
) -> None:
    before = await roles.rules(pool, project)
    await roles.set_rules(pool, project, new)
    async with administer(settings) as gateway:
        await limits.write(gateway, limits.consumers(project), new.credit)
        if before.credit != new.credit:
            people = await roles.consumers(pool, project, without_their_own=True)
            await limits.remind(gateway, project, people)
        if before.have_keys and not new.have_keys:
            await end_keys_of(gateway, project, await roles.consumers(pool, project))
        elif new.have_keys and before.models != new.models:
            await write_types(
                gateway, project, await roles.consumers(pool, project), offers.types(new.models)
            )
    log.info("Person %s: consumers of %s: %s", owner, project, new)


async def remove(settings: Settings, pool: Pool, project: str, person: str, owner: str) -> None:
    """First here, so that they cannot create another key, and then the ones that they have."""
    await roles.leave_out(pool, project, person)
    await roles.remove(pool, project, person)
    async with administer(settings) as gateway:
        await end_keys(gateway, project, person)
    log.info("Person %s: removed %s from the project %s", owner, person, project)


async def leave_out(settings: Settings, pool: Pool, project: str, email: str, owner: str) -> None:
    """Somebody of an open project, by their email. Nothing says if they were in it."""
    place = await roles.by_email(pool, project, email)
    if place and not place.by_rule:
        return  # they are in the list, and are removed there
    for person in (await people.read_people(settings, email=email, exact="true")).values():
        await roles.leave_out(pool, project, person.id)
    if place:
        await remove(settings, pool, project, place.person, owner)


async def delete(settings: Settings, pool: Pool, project: str, owner: str) -> None:
    """LiteLLM also deletes its keys. Nobody who was invited joins another one with its name."""
    async with administer(settings) as gateway:
        await gateway.post("/team/delete", {"team_ids": [project]})
    async with pool.connection() as connection, connection.transaction():
        for table in ("invitations", "places", "consumers", "left_out"):
            query = sql.SQL("DELETE FROM {} WHERE project = %s").format(sql.Identifier(table))
            await connection.execute(query, (project,))
    log.info("Person %s: deleted the project %s", owner, project)
