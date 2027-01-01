"""Who is in each shared project, and what they can do there.

LiteLLM reads and writes the members of a team as a whole, which with thousands of them takes
seconds. So they are here, and LiteLLM has the budget of the project, and the limit of each person:
the one of its end user `project:person`, which counts whatever they use (see `payer.py`).
"""

from dataclasses import dataclass
from enum import StrEnum

from nano.database import Pool
from psycopg import AsyncConnection
from psycopg.rows import DictRow

Connection = AsyncConnection[DictRow]


class Role(StrEnum):
    OWNER = "owner"
    EDITOR = "editor"
    CONSUMER = "consumer"


class LastOwnerError(Exception):
    """A project always has somebody who can manage it."""


@dataclass(frozen=True)
class Place:
    """A person in a project."""

    project: str
    person: str
    email: str
    role: Role
    credit: float | None  # of each week. Without it, the one of the project for its consumers
    by_rule: bool = False  # they joined an open project by themselves: see `opening.py`

    @property
    def manages(self) -> bool:
        return self.role is Role.OWNER


@dataclass(frozen=True)
class Rules:
    """What the owners of a project choose for all its consumers."""

    credit: float | None = None
    have_keys: bool = False
    services: tuple[str, ...] = ()  # of the ones of `offers.py`
    models: tuple[str, ...] = ()  # the ones of their keys, also of `offers.py`
    open: tuple[str, ...] = ()  # who joins by themselves. Only the administrator changes it
    application: str | None = None  # the one with which it was created, which has no AI services

    def limit(self, place: Place) -> float | None:
        if place.credit is None and place.role is Role.CONSUMER:
            return self.credit
        return place.credit

    def can_have_keys(self, role: Role) -> bool:
        return role is not Role.CONSUMER or self.have_keys


def payer(project: str, person: str) -> str:
    """The end user of LiteLLM. `payer.py`, in the gateway, writes the same."""
    return f"{project}:{person}"


def place(row: DictRow) -> Place:
    return Place(
        row["project"],
        row["person"],
        row["email"],
        Role(row["role"]),
        row["credit"],
        row["by_rule"],
    )


async def find(pool: Pool, project: str, person: str) -> Place | None:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT * FROM places WHERE project = %s AND person = %s", (project, person)
        )
        row = await rows.fetchone()
    return place(row) if row else None


async def by_email(pool: Pool, project: str, email: str) -> Place | None:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT * FROM places WHERE project = %s AND email = %s", (project, email)
        )
        row = await rows.fetchone()
    return place(row) if row else None


@dataclass(frozen=True)
class Mine:
    """A project, as one of its people sees it."""

    role: Role
    can_have_keys: bool
    people: int
    services: tuple[str, ...] | None = None  # None: all of them
    application: str | None = None


async def mine(pool: Pool, person: str) -> dict[str, Mine]:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT project, role, have_keys, services, application,"
            " (SELECT count(*) FROM places AS others"
            " WHERE others.project = places.project) AS people"
            " FROM places LEFT JOIN consumers USING (project) WHERE person = %s",
            (person,),
        )
        found = {}
        async for row in rows:
            role, have_keys = Role(row["role"]), bool(row["have_keys"])
            able = Rules(have_keys=have_keys).can_have_keys(role)
            limited = tuple(row["services"] or ()) if role is Role.CONSUMER else None
            found[row["project"]] = Mine(role, able, row["people"], limited, row["application"])
        return found


async def rules(pool: Pool, project: str) -> Rules:
    async with pool.connection() as connection:
        rows = await connection.execute("SELECT * FROM consumers WHERE project = %s", (project,))
        row = await rows.fetchone()
    if not row:
        return Rules()
    return Rules(
        row["credit"],
        row["have_keys"],
        tuple(row["services"]),
        tuple(row["models"]),
        tuple(row["open"]),
        row["application"],
    )


async def search(  # noqa: PLR0913
    pool: Pool, project: str, text: str, most: int, skip: int, *, everybody: bool = False
) -> tuple[list[Place], int]:
    """Those whose email has a text, and how many there are. Without who joined an open project by
    themselves, unless it is for the administrator: its owners do not know who they are."""
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT *, count(*) OVER () AS total FROM places"
            " WHERE project = %s AND strpos(email, %s) > 0 AND (%s OR NOT by_rule)"
            " ORDER BY array_position(ARRAY['owner', 'editor', 'consumer'], role), email"
            " LIMIT %s OFFSET %s",
            (project, text.lower(), everybody, most, skip),
        )
        found = [row async for row in rows]
    return [place(row) for row in found], found[0]["total"] if found else 0


async def joined(pool: Pool, project: str) -> int:
    """How many people have joined it by themselves."""
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT count(*) AS people FROM places WHERE project = %s AND by_rule", (project,)
        )
        row = await rows.fetchone()
    return int(row["people"]) if row else 0


async def lock(connection: Connection, project: str) -> None:
    """Two changes at once could leave it without owners."""
    await connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (project,))


async def keep_an_owner(connection: Connection, project: str, person: str) -> None:
    """One that was of an application, before 0.13, has none until an administrator says it."""
    rows = await connection.execute(
        "SELECT bool_or(person = %(person)s) AS theirs, count(*) AS owners FROM places"
        " WHERE project = %(project)s AND role = 'owner'",
        {"project": project, "person": person},
    )
    row = await rows.fetchone()
    if row and row["theirs"] and row["owners"] == 1:
        raise LastOwnerError(project)


async def add(  # noqa: PLR0913
    pool: Pool, project: str, person: str, email: str, role: Role, *, by_rule: bool = False
) -> None:
    """Who is already there keeps their role. Who joined by themselves, and is now added, is as the
    others who were added."""
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO places (project, person, email, role, by_rule) VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (project, person) DO UPDATE SET by_rule = excluded.by_rule,"
            " role = CASE WHEN places.by_rule THEN excluded.role ELSE places.role END"
            " WHERE NOT excluded.by_rule",
            (project, person, email, role, by_rule),
        )
        if not by_rule:
            await connection.execute(
                "DELETE FROM left_out WHERE project = %s AND person = %s", (project, person)
            )


async def change(pool: Pool, project: str, person: str, role: Role, credit: float | None) -> None:
    async with pool.connection() as connection, connection.transaction():
        await lock(connection, project)
        if role is not Role.OWNER:
            await keep_an_owner(connection, project, person)
        await connection.execute(
            "UPDATE places SET role = %s, credit = %s, by_rule = by_rule AND %s"
            " WHERE project = %s AND person = %s",
            (role, credit, role is Role.CONSUMER, project, person),
        )


async def remove(pool: Pool, project: str, person: str) -> None:
    async with pool.connection() as connection, connection.transaction():
        await lock(connection, project)
        await keep_an_owner(connection, project, person)
        await connection.execute(
            "DELETE FROM places WHERE project = %s AND person = %s", (project, person)
        )


async def leave_out(pool: Pool, project: str, person: str) -> None:
    """If the project is open, they do not join again."""
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO left_out SELECT project, %s FROM consumers"
            " WHERE project = %s AND open <> '{}' ON CONFLICT DO NOTHING",
            (person, project),
        )


async def set_rules(pool: Pool, project: str, new: Rules) -> None:
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO consumers (project, credit, have_keys, services, models)"
            " VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (project) DO UPDATE SET credit = excluded.credit,"
            " have_keys = excluded.have_keys, services = excluded.services,"
            " models = excluded.models",
            (project, new.credit, new.have_keys, list(new.services), list(new.models)),
        )


async def set_application(pool: Pool, project: str, application: str) -> None:
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE consumers SET application = %s WHERE project = %s", (application, project)
        )


async def consumers(pool: Pool, project: str, *, without_their_own: bool = False) -> set[str]:
    """`without_their_own`: only the ones that have the limit of all of them."""
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT person FROM places WHERE project = %s AND role = 'consumer'"
            " AND (credit IS NULL OR NOT %s)",
            (project, without_their_own),
        )
        return {row["person"] async for row in rows}
