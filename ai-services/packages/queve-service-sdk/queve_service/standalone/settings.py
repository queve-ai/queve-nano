"""The settings of Django of a service alone, without queve (scripts/service-dev.sh run, migrations and test;
docs/service-development-guide.md): the service of QUEVE_SERVICE (its app, whose folder is in the PYTHONPATH), whose SDK
talks to the double of queve (queve_service.double: a project and a person of its own) or, with QUEVE_URL, to the
public API and the models of a deployed queve (against.py); its pages with their static files (standalone.py); SQLite in
a file (STANDALONE_DB) and http on this machine. Never for a deployment.

With STANDALONE_LINKED=1 (linked.py; scripts/service-dev.sh run --link), registered in a queve that is running: its SDK talks to
that queve by the way back of its tunnel (GOVERNANCE_URL, QUEVE_OPENAI_URL) with what its registration gave (QUEVE_PROCESS_TOKEN,
QUEVE_SERVICES_EVENTS_KEY), as in the services host, and what comes, comes by the tunnel.

    DJANGO_SETTINGS_MODULE=queve_service.standalone.settings QUEVE_SERVICE=<its app> STANDALONE_DB=<file>
"""

import os
from pathlib import Path

from queve_common.texts import default


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


SERVICE = env("QUEVE_SERVICE")
# The services that run (one: this one; none, the tests of the SDK), as in the services host of queve.
HOSTED_SERVICES = [SERVICE] if SERVICE else []

SECRET_KEY = env("PORTAL_SECRET_KEY", "standalone-only")
# Registered in a queve that is running (linked.py).
STANDALONE_LINKED = env("STANDALONE_LINKED") == "1"
DEBUG = env("STANDALONE_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
# The tables of the SDK (state/: the outbox of the events and the forgotten events), in the database of the service.
INSTALLED_APPS = ["queve_service.state", *HOSTED_SERVICES]
MIDDLEWARE = [
    "queve_service.languages.middleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]
ROOT_URLCONF = "queve_service.standalone.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [], "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request"]}}]
_db = Path(env("STANDALONE_DB", str(Path.home() / ".cache" / "queve" / "service-dev" / "standalone.sqlite3")))
DATABASES: dict[str, dict] = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(_db)}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# As in queve (portal/config/settings.py).
LANGUAGE_CODE = {"es": "es-es"}.get(default(), default())         # of the texts of Django
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
_loggers: dict[str, dict] = {"services_host": {"handlers": ["console"], "level": "INFO"}}
LOGGING = {"version": 1, "disable_existing_loggers": False,
           "handlers": {"console": {"class": "logging.StreamHandler"}},
           "loggers": _loggers}

# The project and the person of the service alone, and the token of its API and of its pages.
GOVERNANCE_URL = ""
STANDALONE_PROJECT = env("STANDALONE_PROJECT", "0000000001")
STANDALONE_PERSON = env("STANDALONE_PERSON", "standalone")
STANDALONE_TOKEN = env("STANDALONE_TOKEN", "standalone")
# The visual double of the shell (shell_double.py): the folder of its build, which scripts/service-dev.sh makes; without
# it, each page of the service in a plain page.
STANDALONE_SHELL = env("STANDALONE_SHELL")
# The static files built of a service with a page of its own build (frontend/ of its folder: static/<app>/ of this
# folder, which scripts/service-dev.sh build makes outside the repository), served before those of its folder.
STANDALONE_STATIC = env("STANDALONE_STATIC")
# The key of API of the person, which the routes of a member with keys=True also take (queve_service.double).
STANDALONE_KEY = env("STANDALONE_KEY", "sk-standalone")
# The credential of the process in the double (queve_service.double): as QUEVE_PROCESS_TOKEN in queve.
SERVICES_TOKEN = env("QUEVE_PROCESS_TOKEN", "standalone-process")
# The key of the signature of the events of the SDK (hooks.py), as QUEVE_SERVICES_EVENTS_KEY in queve: another one
# than the credential, which never travels.
SERVICES_EVENTS_KEY = env("QUEVE_SERVICES_EVENTS_KEY", "standalone-events")
# The mode «against queve» (against.py; queve_service.web): the public API and the models of a deployed queve with
# the key of API of a member of a project there (scripts/service-dev.sh --queve).
QUEVE_URL = env("QUEVE_URL").rstrip("/")
QUEVE_API_KEY = env("QUEVE_API_KEY")

if STANDALONE_LINKED:
    from queve_common.link import URL as _LINK

    from queve_service.capabilities import manifest_of as _manifest_of

    # The names with which queve asks it: that of the link (its calls back) and its public one (its routes).
    ALLOWED_HOSTS += [_LINK.split("//", 1)[1].split(":")[0], *filter(None, env("STANDALONE_HOSTS").split(","))]
    GOVERNANCE_URL, QUEVE_OPENAI_URL = env("GOVERNANCE_URL").rstrip("/"), env("QUEVE_OPENAI_URL")
    PROCESS_TOKEN = SERVICES_TOKEN
    # Several requests at once write: they wait for each other instead of failing.
    DATABASES["default"]["OPTIONS"] = {"timeout": 20, "transaction_mode": "IMMEDIATE", "init_command": "PRAGMA journal_mode=WAL;"}
    # What its pages need of the process that serves them, as in the services host.
    MIDDLEWARE += ["django.middleware.clickjacking.XFrameOptionsMiddleware", *_manifest_of(SERVICE).get("middleware", [])]
    STANDALONE_CALLS = env("STANDALONE_CALLS")
    if STANDALONE_CALLS:
        MIDDLEWARE.insert(0, "queve_service.standalone.calls.middleware")
    # What goes wrong, in the terminal: without DEBUG, the browser is told nothing.
    _loggers["django.request"] = {"handlers": ["console"], "level": "ERROR", "propagate": False}

# The settings of the service itself, as queve takes them (portal/config/settings.py): those of its conf.py, if it has one.
from queve_service.settings import of_conf as _of_conf  # noqa: E402

globals().update({k: v for k, v in _of_conf(SERVICE).items() if k not in globals()})
