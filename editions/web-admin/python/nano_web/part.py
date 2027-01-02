"""The pages and the people, as a part of the platform."""

from nano.part import Command, Part
from starlette.routing import Route

from nano_web import applications, pages, people, projects, register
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
    """
    -- `projects` has identifiers, `personal` or `all`.
    CREATE TABLE applications (name text PRIMARY KEY, url text NOT NULL, projects text[] NOT NULL);
    -- The projects that each one has received, to tell it when they are deleted.
    CREATE TABLE application_projects (
        application text NOT NULL REFERENCES applications ON DELETE CASCADE,
        uid text NOT NULL,
        project text NOT NULL,
        PRIMARY KEY (application, uid)
    );
    """,
    """
    -- The addresses of other machines from which it can ask, or `any`. Without them, only from the
    -- internal network. If it is not trusted, each person accepts it. The ones before were.
    ALTER TABLE applications ADD sources text[] NOT NULL DEFAULT '{}';
    ALTER TABLE applications ADD trusted boolean NOT NULL DEFAULT true;
    """,
    # It spends its own project, that has its name, and not the ones of each person.
    "ALTER TABLE applications ADD own_project boolean NOT NULL DEFAULT false;",
    # Who can use it, as in `access.py`. Without any, everybody.
    "ALTER TABLE applications ADD rules text[] NOT NULL DEFAULT '{}';",
    """
    -- Who is in each shared project. The ones from before arrive from LiteLLM: see `roles.py`.
    CREATE TABLE places (
        project text NOT NULL,
        person text NOT NULL,
        email text NOT NULL,
        role text NOT NULL CHECK (role IN ('owner', 'editor', 'consumer')),
        credit double precision CHECK (credit >= 0),
        PRIMARY KEY (project, person)
    );
    CREATE INDEX ON places (person);
    -- What its owners choose for all its consumers.
    CREATE TABLE consumers (
        project text PRIMARY KEY,
        credit double precision CHECK (credit >= 0),
        have_keys boolean NOT NULL DEFAULT false
    );
    ALTER TABLE invitations ADD role text NOT NULL DEFAULT 'editor'
        CHECK (role IN ('owner', 'editor', 'consumer'));
    UPDATE invitations SET role = 'owner' WHERE owner;
    """,
    # The AI services that they can use, besides what is published for them: see `offers.py`.
    "ALTER TABLE consumers ADD services text[] NOT NULL DEFAULT '{}';",
    """
    -- Who can join a project by themselves, as consumers: see `opening.py`.
    ALTER TABLE consumers ADD open text[] NOT NULL DEFAULT '{}';
    ALTER TABLE places ADD by_rule boolean NOT NULL DEFAULT false;
    -- Whom an owner took out of an open project. They do not join again by themselves.
    CREATE TABLE left_out (
        project text NOT NULL,
        person text NOT NULL,
        PRIMARY KEY (project, person)
    );
    """,
    """
    -- What their keys can use: see `offers.py`. Who already had them keeps what they used.
    ALTER TABLE consumers ADD models text[] NOT NULL DEFAULT '{}';
    UPDATE consumers SET models =
        '{chat,search,image,speech,transcription,music,video}' WHERE have_keys;
    """,
    """
    -- The project of an application is as any other. Nobody was asked to accept those ones.
    UPDATE applications SET trusted = true WHERE own_project;
    ALTER TABLE applications DROP own_project;
    -- The application with which a project was created. It has no AI services.
    ALTER TABLE consumers ADD application text;
    """,
    """
    -- Whether their keys say that they are of consumers: see `mark_all` in `moving.py`.
    ALTER TABLE consumers ADD marked boolean NOT NULL DEFAULT true;
    UPDATE consumers SET marked = false WHERE have_keys;
    """,
)

PART = Part(
    settings=Settings,
    routes=(Route("/internal/sign-in", people.sign_in), *applications.ROUTES, *pages.ROUTES),
    tasks=(people.repeat,),
    migrations=MIGRATIONS,
    commands={
        "projects": Command("create projects", projects.add_arguments, projects.run),
        "people": Command("check the people", projects.add_people_arguments, projects.run),
        "applications": Command(
            "applications that spend in the name of people", register.add_arguments, register.run
        ),
        "examples": Command(
            "create the example projects of a trial", projects.add_example_arguments, projects.run
        ),
    },
)
