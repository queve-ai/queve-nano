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

    @property
    def manages(self) -> bool:
        return self.role is Role.OWNER


def can_have_keys(role: Role, *, consumers_have_keys: bool) -> bool:
    return role is not Role.CONSUMER or consumers_have_keys


def payer(project: str, person: str) -> str:
    """The end user of LiteLLM. `payer.py`, in the gateway, writes the same."""
    return f"{project}:{person}"


def place(row: DictRow) -> Place:
    return Place(row["project"], row["person"], row["email"], Role(row["role"]), row["credit"])


async def find(pool: Pool, project: str, person: str) -> Place | None:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT * FROM places WHERE project = %s AND person = %s", (project, person)
        )
        row = await rows.fetchone()
    return place(row) if row else None


async def of_person(pool: Pool, person: str) -> dict[str, Place]:
    """Their projects."""
    async with pool.connection() as connection:
        rows = await connection.execute("SELECT * FROM places WHERE person = %s", (person,))
        return {row["project"]: place(row) async for row in rows}


async def lock(connection: Connection, project: str) -> None:
    """Two changes at once could leave it without owners."""
    await connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (project,))


async def keep_an_owner(connection: Connection, project: str, person: str) -> None:
    rows = await connection.execute(
        "SELECT 1 FROM places WHERE project = %s AND role = 'owner' AND person <> %s LIMIT 1",
        (project, person),
    )
    if not await rows.fetchone():
        raise LastOwnerError(project)


async def add(pool: Pool, project: str, person: str, email: str, role: Role) -> None:
    """Who is already there keeps their role."""
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO places (project, person, email, role) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING",
            (project, person, email, role),
        )


async def change(pool: Pool, project: str, person: str, role: Role) -> None:
    async with pool.connection() as connection, connection.transaction():
        await lock(connection, project)
        if role is not Role.OWNER:
            await keep_an_owner(connection, project, person)
        await connection.execute(
            "UPDATE places SET role = %s WHERE project = %s AND person = %s",
            (role, project, person),
        )


async def remove(pool: Pool, project: str, person: str) -> None:
    async with pool.connection() as connection, connection.transaction():
        await lock(connection, project)
        await keep_an_owner(connection, project, person)
        await connection.execute(
            "DELETE FROM places WHERE project = %s AND person = %s", (project, person)
        )
