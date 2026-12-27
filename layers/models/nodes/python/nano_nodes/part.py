"""The machines that lend their engine, as a part of the platform."""

from nano.part import Command, Part

from nano_nodes import metrics, nodes, owners
from nano_nodes.settings import Settings

MIGRATIONS = (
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
        seen_at timestamptz,
        -- For a managed node on a machine that is already here: the node whose command it ran.
        machine text REFERENCES nodes (name),
        -- Who can use it: these projects, or all of them if there is none. And if it is of trust,
        -- for the projects that only use those.
        projects jsonb NOT NULL DEFAULT '[]',
        trusted boolean NOT NULL DEFAULT false,
        -- When it can be used. Empty: always.
        hours text NOT NULL DEFAULT '',
        -- If its owner is using the machine, and their project, that goes first on it.
        taken boolean NOT NULL DEFAULT false,
        first text NOT NULL DEFAULT ''
    );
    """,
)

PART = Part(
    settings=Settings,
    routes=(*owners.ROUTES, *metrics.ROUTES),
    tasks=(nodes.repeat, nodes.repeat_updates, nodes.repeat_hours),
    migrations=MIGRATIONS,
    commands={"nodes": Command("machines that lend their engine", nodes.add_arguments, nodes.run)},
)
