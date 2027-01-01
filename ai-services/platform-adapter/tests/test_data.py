"""What the container gives to a service that keeps data (documents): its database, the settings of its conf.py."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from database import postgresql
from people import environ_of

URL = "http://127.0.0.1:8091"


def asked(folder, code: str, **more) -> subprocess.CompletedProcess:
    """What a process of the container answers to some Python."""
    return subprocess.run([sys.executable, "-c", f"import django, json; django.setup()\n{code}"], cwd=folder, capture_output=True, text=True,
                          env=environ_of(folder, "http://127.0.0.1:9", SERVICES_URL=URL, **more))


def says(folder, code: str, **more):
    found = asked(folder, code, **more)
    assert found.returncode == 0, found.stderr
    return json.loads(found.stdout)


def test_a_service_that_needs_postgresql_does_not_start_without_it(tmp_path):
    found = asked(tmp_path, "", QUEVE_SERVICES="summary_now,documents")
    assert found.returncode != 0 and "SERVICE_DATABASE_URL is missing" in found.stderr and "documents (vector)" in found.stderr


@pytest.mark.parametrize("wrong", ["mysql://services@database/services", "postgresql://database", "postgresql:///services"])
def test_an_address_of_the_database_that_is_none(tmp_path, wrong):
    assert "SERVICE_DATABASE_URL: postgresql://" in asked(tmp_path, "", SERVICE_DATABASE_URL=wrong).stderr


def test_the_settings_of_a_service(tmp_path):
    """Those of its conf.py, with the models of the container: never those of the double of the tests."""
    show = "from django.conf import settings as s; print(json.dumps([getattr(s, n) for n in %r]))"
    names = ["DOCUMENTS_DEFAULT_MODEL", "DOCUMENTS_MODELS", "DOCUMENTS_EMBEDDING_MODEL", "DOCUMENTS_RERANK_MODEL", "PUBLIC_URL",
             "SERVICE_DISPLAY_NAME", "STANDALONE_OBJECTS", "DOCUMENTS_TOP_K"]
    services = {"QUEVE_SERVICES": "documents", "SERVICE_DATABASE_URL": "postgresql://services:x%2F@127.0.0.1/services", "SERVICES_TITLE": "IA"}
    assert says(tmp_path, show % names, **services) == ["llm", ["llm"], "", "", URL, "IA", str(tmp_path / "objects"), 6]
    given = says(tmp_path, show % names, **services, ADAPTER_MODELS="chat=llm,agent=big,embedding=bge", DOCUMENTS_TOP_K="9")
    assert (given[0], given[1], given[2], given[7]) == ("big", ["big", "llm"], "bge", 9)
    assert says(tmp_path, "from django.db import connection as c; print(json.dumps(c.settings_dict['PASSWORD']))", **services) == "x/"


@pytest.fixture(scope="session")
def database():
    if (server := postgresql()) is None:
        pytest.skip("without Docker")
    with server as url:
        yield url


def test_the_migrations_of_documents_on_its_postgresql(tmp_path, database):
    environ = environ_of(tmp_path, "http://127.0.0.1:9", SERVICES_URL=URL, QUEVE_SERVICES="documents,summary_page", SERVICE_DATABASE_URL=database)
    found = subprocess.run([sys.executable, "-m", "django", "migrate", "--no-input"], env=environ, cwd=tmp_path, capture_output=True, text=True)
    assert found.returncode == 0, found.stderr
    vector = """
from django.db import connection
with connection.cursor() as c:
    c.execute("SELECT format_type(atttypid, atttypmod) FROM pg_attribute WHERE attname = 'embedding' AND attrelid = 'documents_chunk'::regclass")
    found = c.fetchall()
    c.execute("SELECT usesuper FROM pg_user WHERE usename = current_user")
    print(json.dumps([found, c.fetchall()]))"""
    assert says(tmp_path, vector, QUEVE_SERVICES="documents", SERVICE_DATABASE_URL=database) == [[["vector(1024)"]], [[False]]]
