"""What media and documents ask of the queue of the container, with a service made for it (trial/): files by their reference, a division
and a join by an executor, parts that lead to others, a job held until it is ready, and the addresses that a browser opens alone. The
executor is that of queve_common, with steps of the tests, in the process of the tests."""

from __future__ import annotations

import json
import threading
import time

import httpx
import pytest
from queve_common import executors
from queve_common.executors import server as executor_server

from behind import KEY, SUBJECT, TEAM
from people import ROOT, People, container
from running import serving
from test_container import free_port
from test_jobs import FILES, JOBS, KEY_OF_OTHER, Browser, page, program, until, wait_for

MORE = {"QUEVE_SERVICES": "summary_page,trial_jobs"}
ASKED: list[dict] = []          # what the steps got
CANCELLED = threading.Event()
BROKEN: list[int] = []
CONVERTING: list[int] = []
AT_ONCE: list[int] = []
LOCK = threading.Lock()


@executors.handler("trial.split")
def split(ctx):
    out = ctx.output()
    out.write_text(json.dumps(ctx.input.read_text().split()))
    return out, {"pieces": 3}


@executors.handler("trial.read")
def read(ctx):
    ASKED.append({"slot": ctx.slot, "slots": ctx.slots, "key": ctx.models_key})
    text = ctx.input.read_text()
    found = ctx.models.post(f"{ctx.model_url}/chat/completions", json={"model": ctx.model(ctx.slot["model"]), "messages": [
        {"role": "user", "content": text}]})
    found.raise_for_status()
    out = ctx.output()
    out.write_text(f"{text}: {found.json()['choices'][0]['message']['content']}")
    return out, {"output_tokens": 1}


@executors.handler("trial.merge")
def merge(ctx):
    return ctx.input, {}


@executors.handler("trial.fails")
def fails(ctx):
    raise executors.Permanent("no se puede leer")


@executors.handler("trial.busy")
def busy(ctx):
    raise executors.Busy("not now", 1)


@executors.handler("trial.breaks")
def breaks(ctx):
    BROKEN.append(ctx.part["id"])
    raise RuntimeError("the converter answered 500")


@executors.handler("trial.converts")
def converts(ctx):
    with LOCK:
        CONVERTING.append(ctx.part["id"])
        AT_ONCE.append(len(CONVERTING))
    time.sleep(0.4)
    with LOCK:
        CONVERTING.remove(ctx.part["id"])
    assert ctx.slot["server"] == "pdf-render"
    return None, {}


@executors.handler("trial.asks_a_tool")
def asks_a_tool(ctx):
    httpx.post(f"{ctx.slot['url']}/v1/convert/file", timeout=10).raise_for_status()


@executors.handler("trial.long")
def long(ctx):
    for _ in range(200):
        if ctx.cancelled():
            CANCELLED.set()
            raise executors.Cancelled
        time.sleep(0.05)
    return None, {}


@pytest.fixture(scope="module")
def executor(tmp_path_factory):
    server = executor_server.make_server(("127.0.0.1", 0), executor_server.Executor(tmp_path_factory.mktemp("work")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def running(tmp_path_factory, executor):
    people, folder, port = People(), tmp_path_factory.mktemp("trial"), free_port()
    path = ":".join(str(p) for p in (ROOT / "platform-adapter", ROOT / "platform-adapter/container", ROOT / "services", ROOT / "platform-adapter/tests/trial"))
    with serving(lambda request: people(request)) as people.url, container(
            folder, people, port, ADAPTER_APPLICATIONS_URL=f"{people.url}/applications", PYTHONPATH=path, SERVICES_EXECUTORS=executor,
            SERVICES_TOOLS="pdf-render=http://gotenberg:3000", SERVICES_INTERNAL_URL=f"http://localhost:{port}", **MORE) as url:
        people.project(TEAM, "Humanidades", SUBJECT)
        yield people, folder, url


@pytest.fixture
def api(running):
    running[0].takes = 0
    running[0].chats.clear()
    ASKED.clear()
    with program(running[2]) as client:
        yield client


def order(api: httpx.Client, text: bytes = b"uno dos tres") -> dict:
    found = api.post(JOBS, data={"type": "reading"}, files={"file": ("texto.txt", text, "text/plain")})
    assert found.status_code == 201, found.text
    return found.json()


def test_a_file_is_divided_read_and_joined(running, api):
    made = order(api)
    done = until(api, made["id"], "completed", "failed")
    assert done["status"] == "completed", done["error"]
    assert (done["title"], done["progress"]["parts_total"], done["details"]) == ("texto.txt", 5, {"pieces": 3})
    assert api.get(f"{JOBS}/{made['id']}/result").text == "uno: Hola, Eva\ndos: Hola, Eva\ntres: Hola, Eva"
    # The executor asks the model with the key of the person, and never has it.
    assert {key for key, _ in running[0].chats} == {KEY} and len(ASKED) == 3
    assert all(a["key"] == "" and KEY not in json.dumps(a) and a["slots"] == {"pdf-render": {"url": "http://gotenberg:3000"}} for a in ASKED)
    # And its addresses count no longer than its part, and not at the name that people use.
    address = ASKED[0]["slot"]["url"].removesuffix("/v1")
    assert httpx.get(f"{address}/input").status_code == 404
    assert httpx.get(f"{address}/input".replace("localhost", "127.0.0.1")).status_code == 404


def test_a_job_that_leads_itself_goes_on_with_what_ends_well(api):
    started = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["trial.read", "trial.fails"], "more": 2})
    assert started.status_code == 200, started.text
    assert started.json()["id"].startswith("gather_") and started.json()["metadata"] == {"left": 2}
    done = until(api, started.json()["id"], "completed", "failed")
    assert done["status"] == "completed", done["error"]
    assert api.get(f"{JOBS}/{done['id']}/result").text == "3 de 4"


def test_a_job_held_and_discarded_leaves_nothing(running, api):
    held = api.post("/api/queve/v1/trial_jobs/gather", json={"discard": True}).json()["id"]
    assert api.get(f"{JOBS}/{held}").status_code == 404 and not list((running[1] / "adapter/files").rglob(f"*{held}*/*"))


def test_a_job_without_parts_is_joined_at_once(api):
    done = until(api, api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": []}).json()["id"], "completed", "failed")
    assert done["status"] == "completed"


def test_what_nobody_runs_is_said_when_it_is_ordered(api):
    found = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["video.run"]})
    assert found.status_code == 501 and "Aquí no hay quien haga «video.run»" in found.json()["error"]["message"]


def test_an_executor_that_is_busy_is_waited_for_and_one_that_runs_is_cancelled(api):
    busy_one = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["trial.busy"]}).json()["id"]
    long_one = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["trial.long"]}).json()["id"]
    until(api, long_one, "running")
    time.sleep(1.5)
    assert api.get(f"{JOBS}/{busy_one}").json()["status"] == "running"
    for job in (busy_one, long_one):
        assert api.post(f"{JOBS}/{job}/cancel").json()["status"] == "cancelled"
    assert CANCELLED.wait(5)


def test_a_step_that_fails_each_time_is_tried_a_few_times_and_the_others_go_on(api):
    """A file that breaks its converter was tried for six hours."""
    BROKEN.clear()
    made = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["trial.read", "trial.breaks"]}).json()["id"]
    assert until(api, made, "completed", "failed")["status"] == "completed"
    assert api.get(f"{JOBS}/{made}/result").text == "1 de 2" and len(BROKEN) == 3


def test_a_part_without_its_tool_does_not_end_a_job_that_goes_on(running, api):
    made = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["trial.read", "trial.asks_a_tool"]}).json()["id"]
    assert until(api, made, "completed", "failed")["status"] == "completed"
    assert api.get(f"{JOBS}/{made}/result").text == "1 de 2"


def test_a_batch_leaves_a_place_on_the_tool(api):
    """It does two parts at once, but one, at most, of the jobs that nobody follows where they were asked (test_jobs_order.py)."""
    AT_ONCE.clear()
    made = api.post("/api/queve/v1/trial_jobs/gather", json={"kinds": ["trial.converts"] * 5, "resource": "pdf-render"}).json()["id"]
    assert until(api, made, "completed", "failed")["status"] == "completed"
    assert len(AT_ONCE) == 5 and max(AT_ONCE) == 1


def test_a_file_that_is_already_here_goes_by_its_reference(running, api):
    kept = api.post(FILES, data={"purpose": "user_data"}, files={"file": ("suyo.txt", b"uno", "text/plain")}).json()["id"]
    made = api.post(JOBS, json={"type": "reading", "file_id": kept})
    assert until(api, made.json()["id"], "completed", "failed")["title"] == "suyo.txt"
    with program(running[2], KEY_OF_OTHER) as other:
        assert other.post(JOBS, json={"type": "reading", "file_id": kept}).json()["error"]["code"] == "file_not_found"


def test_a_type_limits_how_many_at_once(running, api):
    running[0].takes = 1.0
    made = [order(api)["id"] for _ in range(2)]
    assert api.post(JOBS, data={"type": "reading"}, files={"file": ("a", b"uno")}).json()["error"]["code"] == "too_many_jobs"
    for job in made:
        api.post(f"{JOBS}/{job}/cancel")


def test_an_address_that_a_browser_opens_alone(running, api):
    with Browser(running[2]) as eva:
        eva.sign_in()
        with page(eva, "trial_jobs") as own:
            kept = own.post(FILES, data={"purpose": "user_data"}, files={"file": ("acta.txt", b"Acta", "text/plain")}).json()["id"]
            path = f"/api/queve/v1/trial_jobs/files/{kept}"
            link = own.post(path).json()["link"]
        assert link.startswith(f"{path}?access=")
        opened = httpx.get(f"{running[2]}{link}", headers={"Range": "bytes=1-2"})
        assert (opened.status_code, opened.text) == (206, "ct")
        assert httpx.get(f"{running[2]}{link[:-4]}AAAA").status_code == 401
        assert httpx.get(f"{running[2]}{link.replace(kept, 'file-other')}").status_code == 401
        eva.change("POST", "/sign-out")
    assert httpx.get(f"{running[2]}{link}").status_code == 401                    # who left opens nothing


def test_a_large_file_is_refused_and_leaves_nothing(tmp_path):
    people, port = People(), free_port()
    with serving(lambda request: people(request)) as people.url, container(tmp_path, people, port, SERVICES_FILE_MB="1", SERVICES_ROOM_MB="2") as url:
        with program(url) as api:
            def keep(size: int) -> httpx.Response:
                return api.post(FILES, data={"purpose": "user_data"}, files={"file": ("a", b"a" * size)})
            assert keep(1024 * 1024 + 1).json()["error"]["code"] == "file_too_large"
            assert [keep(900_000).status_code for _ in range(3)] == [200, 200, 413]
            assert len(api.get(FILES).json()["data"]) == 2
        wait_for(lambda: not list(tmp_path.rglob("*.partial")))
