"""The pages and the people, as a part of the platform."""

from nano.part import Command, Part
from starlette.routing import Route

from nano_web import pages, people, projects
from nano_web.settings import Settings

MIGRATIONS = (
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
    "ALTER TABLE invitations ADD owner boolean NOT NULL DEFAULT false;",
)

PART = Part(
    settings=Settings,
    routes=(Route("/internal/sign-in", people.sign_in), *pages.ROUTES),
    tasks=(people.repeat,),
    migrations=MIGRATIONS,
    commands={
        "projects": Command("create projects", projects.add_arguments, projects.run),
        "people": Command("check the people", projects.add_people_arguments, projects.run),
        "examples": Command(
            "create the example projects of a trial", projects.add_example_arguments, projects.run
        ),
    },
)
