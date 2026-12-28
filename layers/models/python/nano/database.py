"""The database of the own code, where each part has its tables."""

from collections.abc import Sequence
from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

Pool = AsyncConnectionPool[AsyncConnection[DictRow]]


def create_pool(url: str) -> Pool:
    options: dict[str, Any] = {"row_factory": dict_row, "autocommit": True}
    return AsyncConnectionPool(url, min_size=1, max_size=8, open=False, kwargs=options)


async def migrate(pool: Pool, part: str, migrations: Sequence[str]) -> None:
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(hashtext('migrations'))")
        await connection.execute(
            "CREATE TABLE IF NOT EXISTS migrations"
            " (part text, number integer, PRIMARY KEY (part, number))"
        )
        cursor = await connection.execute(
            "SELECT count(*) AS done FROM migrations WHERE part = %s", (part,)
        )
        row = await cursor.fetchone()
        done = row["done"] if row else 0
        for number, migration in enumerate(migrations[done:], start=done):
            await connection.execute(migration.encode())
            await connection.execute("INSERT INTO migrations VALUES (%s, %s)", (part, number))
