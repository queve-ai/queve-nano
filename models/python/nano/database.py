"""The database of `nano`, and its schema."""

from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

# Each one runs once, in this order. A released one never changes: add another. In an upgrade the
# previous version goes on for some minutes, so it has to work with them: add, and do not remove.
MIGRATIONS = (
    """
    CREATE TABLE files (
        id text PRIMARY KEY,
        owner text NOT NULL,
        filename text NOT NULL,
        content bytea NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ON files (owner, created_at);

    CREATE TABLE batches (
        id text PRIMARY KEY,
        owner text NOT NULL,
        -- The key of the person, encrypted, only while the batch runs.
        key bytea,
        endpoint text NOT NULL,
        input_file_id text NOT NULL,
        completion_window text NOT NULL,
        metadata jsonb,
        status text NOT NULL DEFAULT 'validating',
        model text,
        errors jsonb,
        total integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        started_at timestamptz,
        cancelling_at timestamptz,
        ended_at timestamptz,
        -- With the budget exhausted, it does nothing until then.
        paused_until timestamptz
    );
    CREATE INDEX ON batches (owner, created_at);
    CREATE INDEX ON batches (created_at) WHERE ended_at IS NULL;

    CREATE TABLE requests (
        batch_id text NOT NULL REFERENCES batches ON DELETE CASCADE,
        line integer NOT NULL,
        custom_id text NOT NULL,
        body text NOT NULL,
        attempts integer NOT NULL DEFAULT 0,
        next_at timestamptz NOT NULL DEFAULT '-infinity',
        -- With a result, it is done: `ok` says in which of the two files it goes.
        ok boolean,
        result text,
        PRIMARY KEY (batch_id, line)
    );
    CREATE INDEX ON requests (batch_id, line) WHERE ok IS NULL;
    """,
    """
    -- Who has never signed in, so that LiteLLM does not know them yet.
    CREATE TABLE invitations (
        project text NOT NULL,
        email text NOT NULL,
        expires_at timestamptz NOT NULL,
        PRIMARY KEY (project, email)
    );
    CREATE INDEX ON invitations (email);
    """,
    """
    CREATE TABLE nodes (
        -- It is also the port of the tunnel, and is never used again.
        id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name text NOT NULL UNIQUE,
        engine_address text NOT NULL,
        -- The passwords of the tunnel and of the engine, encrypted.
        secrets bytea NOT NULL,
        -- Its engine is chosen on the platform, and Komodo starts it.
        managed boolean NOT NULL DEFAULT false,
        paused boolean NOT NULL DEFAULT false,
        engine text,
        models jsonb NOT NULL DEFAULT '[]',
        seen_at timestamptz
    );
    """,
    """
    -- For a managed node on a machine that is already here: the node whose command it ran.
    ALTER TABLE nodes ADD COLUMN machine text REFERENCES nodes (name);
    """,
    """
    -- What a batch makes, such as an image: its content is on the disk, with this name.
    ALTER TABLE files ALTER COLUMN content DROP NOT NULL;
    ALTER TABLE files ADD COLUMN batch_id text REFERENCES batches ON DELETE CASCADE;
    ALTER TABLE files ADD COLUMN kind text;
    ALTER TABLE files ADD COLUMN size bigint;
    CREATE INDEX ON files (batch_id);
    """,
    """
    -- The name that the engine gave to a long work, such as a video.
    ALTER TABLE requests ADD COLUMN job text;
    """,
    """
    -- Who can use a node: these projects, or all of them if there is none. And if it is of
    -- trust, for the projects that only use those.
    ALTER TABLE nodes ADD COLUMN projects jsonb NOT NULL DEFAULT '[]';
    ALTER TABLE nodes ADD COLUMN trusted boolean NOT NULL DEFAULT false;
    """,
    """
    -- When a node can be used. Empty: always.
    ALTER TABLE nodes ADD COLUMN hours text NOT NULL DEFAULT '';
    """,
    """
    -- If its owner is using the machine, and their project, that goes first on it.
    ALTER TABLE nodes ADD COLUMN taken boolean NOT NULL DEFAULT false;
    ALTER TABLE nodes ADD COLUMN first text NOT NULL DEFAULT '';
    """,
)
LOCK = 1  # of the migrations; the worker has another

Pool = AsyncConnectionPool[AsyncConnection[DictRow]]


def create_pool(url: str) -> Pool:
    options: dict[str, Any] = {"row_factory": dict_row, "autocommit": True}
    return AsyncConnectionPool(url, min_size=1, max_size=8, open=False, kwargs=options)


async def migrate(pool: Pool) -> None:
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        await connection.execute("CREATE TABLE IF NOT EXISTS migrations (id integer PRIMARY KEY)")
        cursor = await connection.execute("SELECT count(*) AS done FROM migrations")
        row = await cursor.fetchone()
        done = row["done"] if row else 0
        for number, migration in enumerate(MIGRATIONS[done:], start=done):
            await connection.execute(migration)
            await connection.execute("INSERT INTO migrations VALUES (%s)", (number,))
