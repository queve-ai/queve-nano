"""The settings of the tests of a service alone (scripts/service-dev.sh test, its first run) and of those of the SDK:
those of a service alone, with SQLite in memory and fixed tokens. The migrations of the service run, as they will in
queve: they cannot depend on those of queve."""

import os

os.environ.setdefault("STANDALONE_TOKEN", "standalone-test")
os.environ.setdefault("STANDALONE_KEY", "sk-standalone-test")

from queve_service.standalone.settings import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
if _server := os.environ.get("STANDALONE_TEST_POSTGRES"):       # host:port of a PostgreSQL for the tests, which make their database there
    _host, _, _port = _server.partition(":")
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": "postgres", "USER": "postgres", "PASSWORD": "ofthetests",
                             "HOST": _host, "PORT": _port}}
