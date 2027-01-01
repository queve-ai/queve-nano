"""The batches, as a part of the platform."""

from nano.part import Part
from starlette.exceptions import HTTPException

from nano_batches import batches, worker
from nano_batches.settings import Settings

MIGRATIONS = (
    """
    CREATE TABLE files (
        id text PRIMARY KEY,
        owner text NOT NULL,
        filename text NOT NULL,
        -- Without it, what a batch has made, such as an image: it is on the disk, with this name.
        content bytea,
        batch_id text,
        kind text,
        size bigint,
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
        -- The name that the engine gave to a long work, such as a video.
        job text,
        PRIMARY KEY (batch_id, line)
    );
    CREATE INDEX ON requests (batch_id, line) WHERE ok IS NULL;

    ALTER TABLE files ADD FOREIGN KEY (batch_id) REFERENCES batches ON DELETE CASCADE;
    CREATE INDEX ON files (batch_id);
    """,
    # Why it sends nothing until `paused_until`.
    "ALTER TABLE batches ADD paused_for text;",
    # A service of the platform ordered it, and not the person with their key.
    "ALTER TABLE batches ADD of_a_service boolean NOT NULL DEFAULT false;",
)

PART = Part(
    settings=Settings,
    routes=batches.ROUTES,
    tasks=(worker.work,),
    migrations=MIGRATIONS,
    errors={HTTPException: batches.show_error},
)
