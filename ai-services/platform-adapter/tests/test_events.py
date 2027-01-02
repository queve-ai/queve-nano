"""What the container does around its services (events.py): the events between them, the projects that queve-nano no longer has, who leaves
one, the periodic tasks and what its process reads of the projects and the people. With two services of these tests (services/)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import subprocess
import sys
import time

import httpx
import pytest

from behind import SUBJECT
from people import OTHER, Browser, People, container, environ_of
from running import serving
from sources import project_id
from test_container import free_port

PROJECT, UID = project_id("uid-of-humanities"), "uid-of-humanities"
HERE = str(__import__("pathlib").Path(__file__).parent / "services")


@pytest.fixture
def place(tmp_path):
    people, port = People(), free_port()
    more = {"QUEVE_SERVICES": "keeper,follower", "ADAPTER_MODELS": "chat=llm,images=pictures", "KEEPER_ORDERS": str(tmp_path), "SERVICES_PERIOD": "1", "QUEVE_OUTBOX_SECONDS": "1"}
    with serving(lambda request: people(request)) as people.url:
        path = f"{environ_of(tmp_path, people.url)['PYTHONPATH']}:{HERE}"
        people.project("humanities", "Humanidades", SUBJECT, OTHER)
        more |= {"PYTHONPATH": path, "ADAPTER_APPLICATIONS_URL": f"{people.url}/applications"}
        with container(tmp_path, people, port, **more) as url:
            yield people, tmp_path, url, more


@pytest.fixture
def eva(place):
    with Browser(place[2]) as browser:
        browser.sign_in()
        yield browser


def heard(folder, what: str) -> list[dict]:
    file = folder / "heard.jsonl"
    return [line for line in map(json.loads, file.read_text().splitlines()) if line["what"] == what] if file.exists() else []


def until(check, seconds: float = 20):
    """What `check` says, once it is not empty."""
    end = time.time() + seconds
    while not (found := check()):
        assert time.time() < end, "too long"
        time.sleep(0.1)
    return found


def as_eva(eva, path: str, method: str = "GET", service: str = "keeper", project: str = PROJECT, **more) -> httpx.Response:
    token = eva.page_token(project, service).json()["token"]
    return httpx.request(method, f"{eva.url}/api/queve/v1/projects/{project}/{path}", headers={"Authorization": f"Bearer {token}"}, timeout=30, **more)


def keep(eva, note: str = "una", **more) -> dict:
    found = as_eva(eva, "notes", "POST", json={"note": note, "text": "Lo que Eva anota.", **more})
    assert found.status_code == 200, found.text
    return found.json()


def state(folder, project: str = PROJECT) -> str:
    with contextlib.closing(sqlite3.connect(folder / "adapter/adapter.sqlite3", timeout=20)) as db:
        return db.execute("SELECT state FROM projects WHERE id = ?", (project,)).fetchone()[0]


def test_an_event_goes_from_a_service_to_another(place, eva):
    folder = place[1]
    assert as_eva(eva, "hello", service="follower").json() == {"project": PROJECT}
    (folder / "deaf").touch()
    keep(eva, more={"words": 4})
    until(lambda: "an event waits: follower answers 500" in (folder / "log").read_text())
    (folder / "deaf").unlink()
    # It waits a minute for another attempt: here, not so much.
    with contextlib.closing(sqlite3.connect(folder / "adapter/adapter.sqlite3", isolation_level=None, timeout=20)) as db:
        db.execute("UPDATE deliveries SET due = 0")
    assert until(lambda: heard(folder, "note.kept")) == [{"who": "follower", "what": "note.kept", "project": PROJECT, "note": "una", "words": 4}]


def test_an_event_that_its_manifest_does_not_say(place, eva):
    folder = place[1]
    as_eva(eva, "hello", service="follower")
    keep(eva, more={"words": "cuatro"})
    until(lambda: "refused by queve" in (folder / "log").read_text())
    keep(eva, "otra")
    assert [e["note"] for e in until(lambda: heard(folder, "note.kept"))] == ["otra"]


def test_a_deleted_project_ends_with_its_data(place, eva):
    people, folder, url, _ = place
    assert keep(eva)["size"] > 0 and as_eva(eva, "notes?note=una").json()["text"] == "Lo que Eva anota."
    assert as_eva(eva, "hello", service="follower").status_code == 200
    (folder / "stuck").touch()
    people.projects, people.gone = [], {UID}
    until(lambda: "does not say that it has deleted" in (folder / "log").read_text())
    assert state(folder) == "deleting" and list((folder / "objects").rglob("una"))
    (folder / "stuck").unlink()
    until(lambda: state(folder) == "deleted")
    assert not list((folder / "objects").rglob("una"))
    with contextlib.closing(sqlite3.connect(folder / "adapter/adapter.sqlite3", timeout=20)) as db:
        for table in ("data_keys", "seen", "members"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,), table
    assert '"project.deleted"' in (folder / "adapter/audit.jsonl").read_text()
    with contextlib.closing(sqlite3.connect(folder / "service.sqlite3", timeout=20)) as db:
        assert db.execute("SELECT count(*) FROM services_container_personkey").fetchone() == (0,)
    # Another one with its name inherits nothing.
    again = people.project("humanities", "Humanidades", SUBJECT, uid="uid-of-another-one")
    another = project_id(again["uid"])
    assert as_eva(eva, "notes", project=another).json()["size"] == 0 and state(folder, another) == "active"


@pytest.mark.parametrize("silent", ["applications", "credential"])
def test_nothing_is_deleted_if_queve_nano_does_not_answer(place, eva, silent):
    people, folder, _, _ = place
    keep(eva)
    people.gone = {UID}
    before = type(people).on_applications
    try:
        if silent == "credential":
            type(people).on_applications = lambda self, request, rest: httpx.Response(401, json={"error": {"type": "invalid_application"}})
        else:
            people.down = {"applications"}
        people.gone = {UID}
        # The pass that was in course when it still answered may have deleted it.
        until(lambda: (folder / "log").read_text().count("the projects were not compared") > 1)
        kept = state(folder)
    finally:
        type(people).on_applications = before
    assert kept == "active"


def test_who_leaves_a_project_and_comes_back(place, eva):
    people, folder, _, _ = place
    keep(eva)
    members, people.projects[0]["members"] = people.projects[0]["members"], (OTHER,)
    assert eva.state()["projects"] == []
    here = {"who": "keeper", "project": PROJECT, "subject": SUBJECT}
    assert until(lambda: heard(folder, "member.removed")) == [{**here, "what": "member.removed"}]
    people.projects[0]["members"] = members
    keep(eva)
    assert until(lambda: heard(folder, "member.added")) == [{**here, "what": "member.added"}]


def test_the_periodic_tasks_and_the_checks(place, eva):
    folder = place[1]
    until(lambda: len(heard(folder, "count")) > 1)
    (folder / "full").touch()
    until(lambda: "the check keeper-full is wrong: no cabe nada más" in (folder / "log").read_text())
    assert (folder / "log").read_text().count("keeper-full is wrong") == 1
    (folder / "full").unlink()
    until(lambda: "the check keeper-full is well" in (folder / "log").read_text())


def test_what_the_process_reads(place, eva):
    people, _, _, _ = place
    nobody = httpx.get(f"{eva.url}/api/queve/v1/projects/{PROJECT}/reads", timeout=30)
    assert nobody.status_code == 500                    # a project where the service has not been
    people.project("others", "Otro", OTHER)
    kept = keep(eva)
    # The three services of the two apps, by the names of their manifests.
    assert kept["offers"] == ["notes", "albums", "follower"]
    found = httpx.get(f"{eva.url}/api/queve/v1/projects/{PROJECT}/reads", timeout=30).json()
    assert found == {"projects": {PROJECT: ["Humanidades", "humanities", "active"]}, "members": [[SUBJECT, "Eva Ruiz", "owner"]]}


def test_a_project_is_forgotten_by_hand(place, eva):
    """With pasted keys nobody says that a project is gone, nor ever that a person is."""
    people, folder, url, more = place
    keep(eva)
    environ = environ_of(folder, people.url, SERVICES_URL=url, ADAPTER_SOURCE="nano", ADAPTER_KEYCLOAK_URL=people.url, ADAPTER_KEYCLOAK_REALM="r",
                         ADAPTER_KEYCLOAK_CLIENT="adapter", ADAPTER_KEYCLOAK_SECRET="secret-of-the-client", **more)

    def forget(*args) -> int:
        return subprocess.run([sys.executable, "-m", "django", "forget", *args], env=environ, cwd=folder, capture_output=True).returncode
    assert forget("--project", "another") and forget("--person", "nobody")
    assert forget("--person", SUBJECT) == 0
    assert until(lambda: heard(folder, "person.deleted")) == [{"who": "keeper", "what": "person.deleted", "project": "", "subject": SUBJECT}]

    def known() -> list:
        with contextlib.closing(sqlite3.connect(folder / "adapter/adapter.sqlite3", timeout=20)) as db:
            return [db.execute(f"SELECT count(*) FROM {table} WHERE subject = ?", (SUBJECT,)).fetchone()[0] for table in ("members", "data_keys")]
    until(lambda: known() == [0, 0])                    # their name and their keys, once the services have taken it
    assert forget("--project", "humanities") == 0
    until(lambda: state(folder) == "deleted")
