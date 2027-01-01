"""What is left of the jobs and the files (services_container/jobs/) when a project no longer exists, or a person: nothing, also with a
model still answering."""

from __future__ import annotations

import contextlib
import sqlite3
import subprocess
import sys
import time

import pytest

from behind import SUBJECT, TEAM
from people import OTHER, Browser, People, container, environ_of
from running import serving
from sources import project_id
from test_container import free_port
from test_events import HERE, heard
from test_jobs import FILES, JOBS, order, page, program, until, wait_for

UID = f"uid-of-{TEAM}"
PROJECT = project_id(UID)


@pytest.fixture
def place(tmp_path):
    people, port = People(), free_port()
    with serving(lambda request: people(request)) as people.url:
        people.project(TEAM, "Humanidades", SUBJECT, OTHER)
        people.project("teaching", "Docencia", SUBJECT)
        more = {"QUEVE_SERVICES": "keeper,summary_queue", "KEEPER_ORDERS": str(tmp_path), "SERVICES_PERIOD": "1", "QUEVE_OUTBOX_SECONDS": "1",
                "PYTHONPATH": f"{environ_of(tmp_path, people.url)['PYTHONPATH']}:{HERE}", "ADAPTER_APPLICATIONS_URL": f"{people.url}/applications"}
        with container(tmp_path, people, port, **more) as url:
            yield people, tmp_path, url, more


def said(folder, database: str, sql: str, *values) -> list[tuple]:
    with contextlib.closing(sqlite3.connect(folder / database, timeout=20)) as db:
        return db.execute(sql, values).fetchall()


def state(folder) -> str:
    return said(folder, "adapter/adapter.sqlite3", "SELECT state FROM projects WHERE id = ?", PROJECT)[0][0]


def left(folder, whose: str, value: str) -> dict:
    """What there is of a project (`project`), or of a person (`subject`)."""
    return {**{table: said(folder, "service.sqlite3", f"SELECT count(*) FROM container_jobs_{table} WHERE {whose} = ?", value)[0][0] for table in ("job", "file")},
            "keys": said(folder, "adapter/adapter.sqlite3", f"SELECT count(*) FROM data_keys WHERE {whose} = ?", value)[0][0]}


NOTHING = {"job": 0, "file": 0, "keys": 0}


def with_work(people, api) -> str:
    """A job that has ended, a file, and a job whose model is answering."""
    until(api, order(api)["id"], "completed")
    assert api.post(FILES, data={"purpose": "user_data"}, files={"file": ("a.txt", b"Acta")}).status_code == 200
    people.takes, asked = 2.0, len(people.chats)
    running = order(api)["id"]
    wait_for(lambda: len(people.chats) > asked)
    return running


def test_a_deleted_project_leaves_no_job_nor_file(place):
    people, folder, url, _ = place
    with Browser(url) as eva, program(url) as api:
        eva.sign_in()
        with page(eva, "summary_queue", project_id("uid-of-teaching")) as other:
            another = order(other)["id"]
        with_work(people, api)
        with page(eva, "keeper") as own:
            assert own.post(f"/api/queve/v1/projects/{PROJECT}/notes", json={"note": "una", "text": "Algo."}).status_code == 200
        kept = folder / "adapter/files/files" / PROJECT
        assert kept.is_dir() and left(folder, "project", PROJECT)["job"] == 2
        (folder / "stuck").touch()                          # a service that has not deleted its data yet
        people.gone = {UID}
        wait_for(lambda: state(folder) == "deleting")
        # Nothing new is ordered in it meanwhile, though its key still counts.
        for refused in (api.post(JOBS, json={"type": "summary_queue", "text": "Más."}), api.post(FILES, files={"file": ("b.txt", b"Otra")})):
            assert (refused.status_code, refused.json()["error"]["code"]) == (404, "not_found"), refused.text
        (folder / "stuck").unlink()
        wait_for(lambda: state(folder) == "deleted")
        time.sleep(2.5)                                     # what the model was answering has come
        assert left(folder, "project", PROJECT) == NOTHING and not kept.exists()
        # The other projects of the person stay as they were.
        people.takes = 0
        with page(eva, "summary_queue", project_id("uid-of-teaching")) as other:
            assert until(other, another, "completed", "failed")["status"] == "completed"
    assert "Traceback" not in (folder / "log").read_text()


def test_a_deleted_person_leaves_no_job_nor_file(place):
    people, folder, url, more = place
    with program(url) as api:
        with_work(people, api)
        environ = environ_of(folder, people.url, SERVICES_URL=url, ADAPTER_SOURCE="nano", ADAPTER_KEYCLOAK_URL=people.url, ADAPTER_KEYCLOAK_REALM="r",
                             ADAPTER_KEYCLOAK_CLIENT="adapter", ADAPTER_KEYCLOAK_SECRET="secret-of-the-client", **more)
        subprocess.run([sys.executable, "-m", "django", "forget", "--person", SUBJECT], env=environ, cwd=folder, check=True, capture_output=True)
        wait_for(lambda: heard(folder, "person.deleted"))
        wait_for(lambda: left(folder, "subject", SUBJECT) == NOTHING)
        time.sleep(2.5)
        assert left(folder, "subject", SUBJECT) == NOTHING
        assert not [f for f in (folder / "adapter/files").rglob("*") if f.is_file()]
    assert state(folder) == "active" and "Traceback" not in (folder / "log").read_text()


def test_what_came_in_the_middle_of_the_end_goes_later(tmp_path):
    """A request that was being answered when its project was deleted may leave something: it goes when the container tidies up."""
    people, port = People(), free_port()
    more = {"QUEVE_SERVICES": "summary_queue", "SERVICES_PERIOD": "1"}
    late = tmp_path / "adapter/files/files" / PROJECT / "somebody/files/late"
    with serving(lambda request: people(request)) as people.url:
        people.project(TEAM, "Humanidades", SUBJECT)
        more["ADAPTER_APPLICATIONS_URL"] = f"{people.url}/applications"
        with container(tmp_path, people, port, **more) as url, program(url) as api:
            order(api)
            people.gone = {UID}
            wait_for(lambda: state(tmp_path) == "deleted")
        late.parent.mkdir(parents=True)
        late.write_bytes(b"late")
        with container(tmp_path, people, port, **more):
            wait_for(lambda: not late.exists())
