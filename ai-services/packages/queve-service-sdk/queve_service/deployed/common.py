"""What the settings of Django of the services deployed apart from queve have in common, whatever answers their contract
(docs/design/platform-adapter.md, 5): that of settings.py, a platform given by its address; that of the container of the
services (platform-adapter/container/), the adapter in the same process. Nothing of the standalone mode (its double, its
fixed tokens). A variable that is missing stops the start.

    QUEVE_SERVICES       the services that run, separated by commas: their apps, whose folders are in the PYTHONPATH
                         (or QUEVE_SERVICE, one)
    SERVICE_DATABASE_URL postgresql://<user>:<password>@<host>[:<port>]/<database>, their database. A service whose manifest asks
                         an extension (database_extensions) needs it, already made there
    SERVICE_DB           without it, the file of their database, SQLite
    SERVICE_OBJECTS      the folder of the files that they keep, sealed (beside SERVICE_DB by default)
    QUEVE_MODELS         «use=model,…», the models that the conf.py of a service takes by default, if it has one

What the conf.py of each service says is also here, as in queve (queve_service.settings.of_conf)."""

import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

from queve_common.texts import default
from queve_service.capabilities import manifest_of
from queve_service.settings import of_conf


def needed(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is missing: queve_service.deployed says what it is")
    return value


HOSTED_SERVICES = [name.strip() for name in (os.environ.get("QUEVE_SERVICES") or needed("QUEVE_SERVICE")).split(",") if name.strip()]
DEBUG = False
INSTALLED_APPS = ["queve_service.state", *HOSTED_SERVICES]
MIDDLEWARE = [
    "queve_service.languages.middleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # What the pages of the services need of the process that serves them.
    *dict.fromkeys(path for service in HOSTED_SERVICES for path in manifest_of(service).get("middleware", [])),
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [], "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request"]}}]
STATIC_URL = "/static/"


def _database() -> dict:
    url = os.environ.get("SERVICE_DATABASE_URL", "").strip()
    if not url:
        if asking := [f"{s} ({', '.join(e)})" for s in HOSTED_SERVICES if (e := manifest_of(s).get("database_extensions"))]:
            raise RuntimeError(f"SERVICE_DATABASE_URL is missing: these services need PostgreSQL with an extension: {', '.join(asking)}")
        # Several requests at once write: they wait for each other instead of failing.
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": needed("SERVICE_DB"),
                "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE", "init_command": "PRAGMA journal_mode=WAL;"}}
    given = urlsplit(url)
    if given.scheme not in ("postgresql", "postgres") or not given.hostname or len(given.path) < 2:
        raise RuntimeError("SERVICE_DATABASE_URL: postgresql://<user>:<password>@<host>[:<port>]/<database>")
    return {"ENGINE": "django.db.backends.postgresql", "NAME": unquote(given.path[1:]), "USER": unquote(given.username or ""),
            "PASSWORD": unquote(given.password or ""), "HOST": given.hostname, "PORT": str(given.port or ""),
            # Each thread keeps its own, and asks whether it still answers before using it again.
            "CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True}


DATABASES = {"default": _database()}
# Never in the folder of the temporary files, where the SDK leaves them in the tests (queve_service.files.default_store).
STANDALONE_OBJECTS = os.environ.get("SERVICE_OBJECTS") or str(
    Path(os.environ.get("SERVICE_DB") or needed("SERVICE_OBJECTS")).parent / "objects")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# As in queve (portal/config/settings.py).
LANGUAGE_CODE = {"es": "es-es"}.get(default(), default())         # of the texts of Django
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True
LOGGING = {"version": 1, "disable_existing_loggers": False, "handlers": {"console": {"class": "logging.StreamHandler"}},
           "root": {"handlers": ["console"], "level": "WARNING"}}

for _service in HOSTED_SERVICES:
    globals().update({name: value for name, value in of_conf(_service).items() if name not in globals()})
