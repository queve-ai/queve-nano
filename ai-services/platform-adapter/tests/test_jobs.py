"""The queue and the files of the container (container/services_container/jobs/): the jobs of summary_queue and hello, ordered by a
program and from a page, what they do when the person leaves, when the process ends in the middle and when somebody cancels, and
who sees what."""

from __future__ import annotations

import contextlib
import os
import re
import signal
import socket
import sqlite3
import time

import httpx
import pytest

from adapter import SPENT
from behind import KEY, SUBJECT, TEAM
from people import KEY_OF_OTHER, OTHER, Browser, People, container, content_of
from running import serving
from sources import project_id
from test_container import free_port

PROJECT, JOBS, FILES = project_id(f"uid-of-{TEAM}"), "/api/queve/v1/jobs", "/api/openai/v1/files"
SERVICES = {"QUEVE_SERVICES": "summary_now,summary_page,summary_queue,hello"}
LONG = "Las bibliotecas prestan libros. " * 400              # three pieces of summary_queue
SUMMARY = "Hola, Eva\n\nHola, Eva\n\nHola, Eva"
TABLES = ("container_jobs_part", "container_jobs_job", "container_jobs_file", "django_session", "services_container_personkey",
          "services_container_signin")


@pytest.fixture(scope="module")
def running(tmp_path_factory):
    people, folder = People(), tmp_path_factory.mktemp("jobs")
    with serving(lambda request: people(request)) as people.url, \
            container(folder, people, free_port(), ADAPTER_APPLICATIONS_URL=f"{people.url}/applications", **SERVICES) as url:
        yield people, folder, url


@pytest.fixture
def place(running):
    people, folder, url = running
    fresh = People()
    people.__dict__.update({**fresh.__dict__, "url": people.url})
    people.project(TEAM, "Humanidades", SUBJECT, OTHER)
    people.project("teaching", "Docencia", SUBJECT)
    with contextlib.closing(sqlite3.connect(folder / "service.sqlite3", isolation_level=None, timeout=20)) as db:
        for table in TABLES:
            db.execute(f"DELETE FROM {table}")
    return people, folder, url


@pytest.fixture
def people(place):
    return place[0]


def program(url: str, key: str = KEY) -> httpx.Client:
    return httpx.Client(base_url=url, headers={"Authorization": f"Bearer {key}"}, timeout=30)


@pytest.fixture
def api(place):
    with program(place[2]) as client:
        yield client


@pytest.fixture
def eva(place):
    with Browser(place[2]) as browser:
        browser.sign_in()
        yield browser


def page(browser: Browser, service: str, project: str = PROJECT) -> httpx.Client:
    """What the page of a service asks: with its token of context, and without a cookie."""
    token = browser.page_token(project, service).json()["token"]
    return httpx.Client(base_url=browser.url, headers={"Authorization": f"Bearer {token}", "Origin": browser.url}, timeout=30)


def order(api: httpx.Client, text: str = LONG, **headers) -> dict:
    found = api.post(JOBS, json={"type": "summary_queue", "text": text}, headers=headers)
    assert found.status_code == 201, found.text
    return found.json()


def until(api: httpx.Client, job: str, *statuses: str, seconds: float = 20) -> dict:
    end = time.monotonic() + seconds
    while (found := api.get(f"{JOBS}/{job}").json())["status"] not in statuses:
        assert time.monotonic() < end, found
        time.sleep(0.05)
    return found


def wait_for(what, seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end
        time.sleep(0.05)


def bearer_of(people: People) -> set[str]:
    return {key for key, _ in people.chats}


# -- A job, from its order to its result -----------------------------------------------------------------------------------------

def test_a_program_orders_a_long_text_and_reads_its_result(people, api):
    made = order(api)
    assert made["status_label"] and made["url"] == f"/p/{PROJECT}/jobs/{made['id']}" and made["project"] == PROJECT
    assert made["estimated_cost"] is None and made["cost"] is None            # there are no prices: never a zero
    done = until(api, made["id"], "completed", "failed")
    assert (done["status"], done["results"], done["progress"]) == ("completed", ["txt"], {"parts_total": 1, "parts_done": 1, "percent": 100})
    assert done["params"] == {"characters": len(LONG.strip()), "pieces": 3, "summarized": 3} and done["error"] is None
    result = api.get(f"{JOBS}/{made['id']}/result")
    assert result.text == SUMMARY and result.headers["content-disposition"] == f'attachment; filename="{made["id"]}.txt"'
    assert api.get(f"{JOBS}/{made['id']}/result", headers={"Range": "bytes=0-3"}).text == "Hola"
    assert api.get(f"{JOBS}/{made['id']}/result?format=pdf").json()["error"]["code"] == "invalid_format"
    # The program pays with its key, as one of those that give way to whoever waits.
    assert bearer_of(people) == {KEY} and all(body["service_tier"] == "flex" for _, body in people.chats)
    assert "links" not in done and "metadata" not in done
    assert [j["id"] for j in api.get(JOBS, params={"type": "summary_queue"}).json()["data"]] == [made["id"]]


def test_the_page_of_a_service_orders_and_its_link_opens_alone(people, eva):
    with page(eva, "hello") as hello:
        made = hello.post(JOBS, json={"type": "greetings", "names": ["Ana", "Luis"]})
        assert made.status_code == 201, made.text
        done = until(hello, made.json()["id"], "completed", "failed")
        assert done["status"] == "completed" and done["results"] == ["json", "txt"] and done["params"] == {"names": 2, "greeted": 2}
        link = done["links"]["result"]
    assert httpx.get(f"{eva.url}{link}&format=txt").text == "Ana: Hola, Eva\nLuis: Hola, Eva\n"
    assert httpx.get(f"{eva.url}{link.replace('/result', '')}").status_code == 401            # only that address
    assert bearer_of(people) == {k for k in people.keys if k.startswith("sk-given-")}


def test_a_greeting_is_kept_as_a_job_already_done(people, eva):
    with page(eva, "hello") as hello:
        made = hello.post(f"/api/queve/v1/projects/{PROJECT}/hello", json={"name": "Ana"})
        assert made.status_code == 201, made.text
        assert [g["text"] for g in hello.get(f"/api/queve/v1/projects/{PROJECT}/hello").json()["greetings"]][:1] == ["Hola, Eva"]
        assert hello.get(JOBS).json()["data"] == []                  # never in the API of the jobs, as in queve
    assert [j["type_label"] for j in eva.get("/frame/jobs").json()["jobs"]] == ["Saludo guardado"]


def test_what_the_service_refuses_is_what_the_person_reads(api):
    found = api.post(JOBS, json={"type": "summary_queue", "text": "corto"})
    assert found.status_code == 400 and found.json()["error"]["code"] == "text_too_short"
    assert api.post(JOBS, json={"type": "of_nobody"}).json()["error"]["code"] == "unsupported_type"
    assert api.post(JOBS, json={"type": "greeting", "params": {}}).json()["error"]["code"] == "unsupported_type"
    assert api.post(JOBS, content=b"{", headers={"Content-Type": "application/json"}).json()["error"]["code"] == "invalid_params"
    assert api.get(JOBS).json()["data"] == []


def test_an_estimate_orders_nothing(api, people):
    found = api.post(JOBS, json={"type": "summary_queue", "text": LONG, "estimate_only": True}).json()
    assert found == {"object": "job.estimate", "type": "summary_queue", "estimated_cost": None, "estimated_end": None, "parts": 1}
    assert api.get(JOBS).json()["data"] == [] and people.chats == []


def test_the_same_order_twice_is_one_job(api):
    made = order(api, **{"Idempotency-Key": "once"})
    again = api.post(JOBS, json={"type": "summary_queue", "text": LONG}, headers={"Idempotency-Key": "once"})
    assert (again.status_code, again.json()["id"]) == (200, made["id"])


# -- Who pays, and until when ----------------------------------------------------------------------------------------------------

def test_a_job_goes_on_when_the_person_leaves(people, eva, place):
    people.takes = 1.0
    with page(eva, "summary_page") as own:
        made = own.post(JOBS, json={"type": "summary_page", "text": LONG}).json()
        wait_for(lambda: people.chats)
    eva.change("POST", "/sign-out")
    assert ("DELETE", TEAM) not in people.changes                  # the key of the project where a job is not done stays
    wait_for(lambda: len(people.chats) >= 3)
    wait_for(lambda: _status(place, made["id"]) == "completed")
    assert _rows(place, "services_container_personkey") == 0                  # and with the job, it goes too
    with Browser(eva.url) as again:
        again.sign_in()
        assert [j["status"] for j in again.get("/frame/jobs").json()["jobs"]] == ["completed"]


def test_a_key_that_ends_without_the_person_stops_the_job_and_says_why(people, eva, place):
    people.takes = 0.5
    with page(eva, "summary_page") as own:
        made = own.post(JOBS, json={"type": "summary_page", "text": LONG * 4}).json()
    eva.change("POST", "/sign-out")
    for key in [k for k in people.keys if k.startswith("sk-given-")]:
        del people.keys[key]                                       # what queve-nano does when they leave the project
    wait_for(lambda: _status(place, made["id"]) == "failed")
    with Browser(eva.url) as again:
        again.sign_in()
        job = again.get(f"/frame/jobs/{made['id']}").json()
    assert "sin que hayas entrado no se puede pedir otra" in job["error"] and job["error_code"] == "key_ended"


def test_a_key_that_is_refused_is_changed_while_the_person_is_here(people, eva):
    people.takes = 0.3
    with page(eva, "summary_page") as own:
        made = own.post(JOBS, json={"type": "summary_page", "text": LONG * 3}).json()
        wait_for(lambda: people.chats)
        for key in [k for k in people.keys if k.startswith("sk-given-")]:
            del people.keys[key]
        done = until(own, made["id"], "completed", "failed")
        assert done["status"] == "completed", done["error"]
    assert people.changes.count(("PUT", TEAM)) == 2


def test_out_of_the_project_the_job_stops(people, eva):
    people.takes = 0.3
    with page(eva, "summary_page") as own:
        made = own.post(JOBS, json={"type": "summary_page", "text": LONG * 4}).json()
        wait_for(lambda: people.chats)
        people.projects.clear()
        for key in [k for k in people.keys if k.startswith("sk-given-")]:
            del people.keys[key]
    wait_for(lambda: eva.get(f"/frame/jobs/{made['id']}").json()["status"] == "failed")
    assert "Ya no puedes pagar con ese proyecto" in eva.get(f"/frame/jobs/{made['id']}").json()["error"]


def test_a_key_is_asked_with_time_enough_for_a_job(people, eva):
    people.key_lasts = 2 * 3600
    with page(eva, "summary_page"):
        assert people.changes.count(("PUT", TEAM)) == 1
    people.key_lasts = 24 * 3600
    with page(eva, "summary_page") as own:
        assert people.changes.count(("PUT", TEAM)) == 1            # it is good for the page
        until(own, own.post(JOBS, json={"type": "summary_page", "text": LONG}).json()["id"], "completed")
    assert people.changes.count(("PUT", TEAM)) == 2                # and not for a job, which may end without the person


def test_a_spent_limit_stops_the_job_and_says_it_in_the_words_of_the_place(people, api):
    people.refuses = [(422, {"message": "Budget has been exceeded!", "type": "budget_exceeded"})]
    done = until(api, order(api)["id"], "completed", "failed")
    assert (done["status"], done["error"], done["error_code"]) == ("failed", SPENT, "quota_exceeded")
    assert api.get(f"{JOBS}/{done['id']}/result").json()["error"]["code"] == "not_completed"


def test_a_job_goes_on_from_where_it_was_when_there_is_more_to_spend(people, eva, place):
    """What was answered before the limit ended is not asked nor paid again, though a program ordered it; until there is more, it says why."""
    with program(place[2]) as api:
        people.refuses = [(422, {"message": "Budget has been exceeded!", "type": "budget_exceeded"})]
        made = until(api, order(api)["id"], "failed")
        assert "goes_on" not in made
        shown = eva.get(f"/frame/jobs/{made['id']}").json()
        assert shown["goes_on"] and shown["error"] == SPENT
        people.projects[0].update(limit=1.0, limit_remaining=0.0)
        refused = eva.change("POST", f"/frame/jobs/{made['id']}/go-on")
        assert refused.status_code == 422 and refused.json()["error"]["message"] == SPENT
        people.projects[0].update(limit=2.0, limit_remaining=1.0)
        back = eva.change("POST", f"/frame/jobs/{made['id']}/go-on")
        assert back.status_code == 200 and back.json()["error"] is None and back.json()["expires_at"] is None and not back.json()["goes_on"]
        assert until(api, made["id"], "completed", "failed")["status"] == "completed"
        assert api.get(f"{JOBS}/{made['id']}/result").text == SUMMARY and len(people.chats) == 4         # three pieces, and that which was refused
        assert eva.change("POST", f"/frame/jobs/{made['id']}/go-on").status_code == 409


def test_nothing_is_ordered_when_it_is_known_that_nothing_is_left(people, api, eva):
    people.projects[0].update(limit=1.0, limit_remaining=0.0)
    with page(eva, "summary_queue") as own:
        for whose in (api, own):
            refused = whose.post(JOBS, json={"type": "summary_queue", "text": LONG})
            assert refused.status_code == 422 and refused.json()["error"]["message"] == SPENT
    assert not people.chats and eva.get("/frame/jobs").json()["jobs"] == []


def test_a_model_without_room_is_waited_for(people, api):
    people.refuses = [(429, {"message": "No room"}), (503, {"message": "Down"})]
    assert until(api, order(api)["id"], "completed", "failed")["status"] == "completed"
    assert len(people.chats) == 5


@pytest.mark.parametrize("status", [503, 403])
def test_a_model_whose_machine_is_stopped_is_waited_for(people, api, status):
    """queve-nano takes it from everybody meanwhile, and says so with a 503; until its 0.11, as if the project might not use it."""
    people.refuses = [(status, {"message": "litellm.PermissionDeniedError: Model is blocked", "type": "permission_error", "code": str(status)})] * 3
    now = api.post("/api/queve/v1/summary_now", json={"text": LONG[:300]})
    assert now.status_code == 503 and now.json()["error"]["code"] == "unavailable"
    assert until(api, order(api)["id"], "completed", "failed")["status"] == "completed"
    people.refuses = [(403, {"message": "team not allowed to access model llm", "type": "team_model_access_denied", "code": "403"})]
    assert until(api, order(api)["id"], "completed", "failed")["error_code"] == "model_refused"


def test_a_request_that_the_model_does_not_take_is_an_error_of_its_line(people, api):
    people.refuses = [(400, {"message": "Too long"})]
    done = until(api, order(api)["id"], "completed", "failed")
    assert done["status"] == "completed" and done["params"]["summarized"] == 2, done["error"]
    people.refuses = [(400, {"message": "Too long"})] * 3
    done = until(api, order(api)["id"], "completed", "failed")
    assert (done["status"], done["error"]) == ("failed", "El modelo no ha resumido ninguna parte del texto.")


# -- In the middle -----------------------------------------------------------------------------------------------------------------

def test_a_job_that_is_cancelled_asks_nothing_else(people, api):
    people.takes = 0.5
    made = order(api, LONG * 5)                                    # more pieces than requests at once
    wait_for(lambda: people.chats)
    assert api.post(f"{JOBS}/{made['id']}/cancel").json()["status"] == "cancelled"
    time.sleep(1.5)
    assert len(people.chats) == 4                                  # those that were already asked
    assert api.get(f"{JOBS}/{made['id']}").json()["status"] == "cancelled"
    assert api.post(f"{JOBS}/{made['id']}/cancel").json()["status"] == "cancelled"


def test_a_restart_goes_on_from_what_was_answered(tmp_path):
    people, port = People(), free_port()
    with serving(lambda request: people(request)) as people.url:
        people.project(TEAM, "Humanidades", SUBJECT)
        more = {"ADAPTER_APPLICATIONS_URL": f"{people.url}/applications", "SERVICES_JOBS_REQUESTS": "1", **SERVICES}
        with container(tmp_path, people, port, **more) as url, program(url) as api:
            people.takes = 0.6
            made = order(api, LONG * 2)                            # five pieces, one at a time
            wait_for(lambda: api.get(f"{JOBS}/{made['id']}").json()["progress"]["percent"] >= 40)
        asked = len(people.chats)                                  # the process was killed: at most one was being answered
        people.takes = 0
        with container(tmp_path, people, port, **more) as url, program(url) as api:
            done = until(api, made["id"], "completed", "failed")
            assert done["status"] == "completed" and done["params"]["summarized"] == done["params"]["pieces"] == 5
            assert 5 <= len(people.chats) <= 6 and asked < 5
            assert api.get(f"{JOBS}/{made['id']}/result").text == "\n\n".join(["Hola, Eva"] * 5)


def test_a_stop_asks_nothing_else_from_the_first_moment(tmp_path):
    """The server waits for its connections before it ends, and is killed if it takes too long: nothing starts meanwhile."""
    people, port = People(), free_port()
    with serving(lambda request: people(request)) as people.url:
        people.project(TEAM, "Humanidades", SUBJECT)
        with container(tmp_path, people, port, ADAPTER_APPLICATIONS_URL=f"{people.url}/applications", SERVICES_JOBS_REQUESTS="1",
                       **SERVICES) as url, program(url) as api, socket.create_connection(("127.0.0.1", port)) as slow:
            people.takes = 0.4
            order(api, LONG * 4)
            slow.sendall(b"POST /api/queve/v1/jobs HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer x\r\nContent-Length: 9\r\n\r\n{")
            wait_for(lambda: people.chats)
            asked = len(people.chats)
            os.kill(int(re.search(r"Listening at: \S+ \((\d+)\)", (tmp_path / "log").read_text())[1]), signal.SIGTERM)
            time.sleep(1.8)
            assert len(people.chats) <= asked + 1                  # that which was starting


# -- Who sees what ------------------------------------------------------------------------------------------------------------------

def test_nobody_sees_the_jobs_of_others(people, api, eva, place):
    made = order(api)
    until(api, made["id"], "completed")
    with program(place[2], KEY_OF_OTHER) as other:                 # in the same project
        assert other.get(JOBS).json()["data"] == []
        for method, path in (("GET", ""), ("GET", "/result"), ("POST", "/cancel")):
            assert other.request(method, f"{JOBS}/{made['id']}{path}").status_code == 404
    with page(eva, "hello") as hello:                              # the page of another service
        assert hello.get(JOBS).json()["data"] == [] and hello.get(f"{JOBS}/{made['id']}").status_code == 404
        assert hello.post(JOBS, json={"type": "summary_queue", "text": LONG}).json()["error"]["code"] == "unsupported_type"
    with page(eva, "summary_queue", project_id("uid-of-teaching")) as elsewhere:
        assert elsewhere.get(f"{JOBS}/{made['id']}").status_code == 404
    for path in ("/parts", "/files?folder=input", "/files/parts/00001.out"):       # what is inside is of its service
        assert api.get(f"{JOBS}/{made['id']}{path}").status_code == 403
    assert httpx.get(f"{place[2]}{JOBS}").status_code == 401
    assert httpx.get(f"{place[2]}/frame/jobs").status_code == 401


def test_what_is_kept_is_sealed(people, api, place):
    made = order(api, "El secreto de Eva. " * 500)
    until(api, made["id"], "completed")
    kept = content_of(place[1])
    assert b"El secreto de Eva" not in kept and b"Hola, Eva\n" not in kept and KEY.encode() not in kept


def test_a_file_of_a_person(api, place):
    kept = api.post(FILES, data={"purpose": "user_data"}, files={"file": ("acta.txt", b"Acta de la reunion", "text/plain")})
    assert kept.status_code == 200, kept.text
    file = kept.json()
    assert (file["filename"], file["bytes"], file["object"]) == ("acta.txt", 18, "file") and file["expires_at"] > time.time()
    content = api.get(f"{FILES}/{file['id']}/content")
    assert content.text == "Acta de la reunion" and "sandbox" in content.headers["content-security-policy"]
    assert api.get(f"{FILES}/{file['id']}/content", headers={"Range": "bytes=-7"}).text == "reunion"
    assert api.get(f"{FILES}/{file['id']}/content", headers={"Range": "bytes=90-"}).status_code == 416
    with program(place[2], KEY_OF_OTHER) as other:
        assert other.get(f"{FILES}/{file['id']}").status_code == 404 and other.get(FILES).json()["data"] == []
        assert other.delete(f"{FILES}/{file['id']}").status_code == 404
    assert [f["id"] for f in api.get(FILES).json()["data"]] == [file["id"]]
    assert api.delete(f"{FILES}/{file['id']}").json()["deleted"] and api.get(f"{FILES}/{file['id']}").status_code == 404


def _status(place, job: str) -> str:
    with contextlib.closing(sqlite3.connect(place[1] / "service.sqlite3", timeout=20)) as db:
        return db.execute("SELECT status FROM container_jobs_job WHERE id = ?", (job,)).fetchone()[0]


def _rows(place, table: str) -> int:
    with contextlib.closing(sqlite3.connect(place[1] / "service.sqlite3", timeout=20)) as db:
        return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


