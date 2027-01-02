"""The engine of long jobs that the GPU services of video and music share (queve_common.engines;
docs/design/video-audio.md, 3): its contract with a backend of the tests (engine_backend.py, no model), one request at
a time, the cancellation that ends the model process, the failures and the results; and the side of the executor
(engines.client), against an engine in memory."""

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import httpx
import pytest

from queve_common.engines import EngineError, Invalid, integer, is_oom, text
from queve_common.engines import client
from queve_common.engines.server import Engine, Spec, make_handler, serve
from queve_common.engines.settings import EngineSettings
from queve_common.executors import Cancelled, Context, Permanent

KEY = "engine-test-key"
client.POLL_SECONDS = 0


def check(request: dict, settings, work) -> dict:
    return {"text": text(request, "text", 100), "n": integer(request, "n", 1, 5, default=1)}


SPEC = Spec(task="echo", check=check, version="3",
            backends={"echo": "engine_backend:Echo", "broken": "engine_backend:Broken",
                      "slow": "engine_backend:Slow"})


def settings(tmp_path, **kw) -> EngineSettings:
    return EngineSettings(**{"backend": "echo", "api_key": KEY, "work_dir": tmp_path / "work", "preload": True,
                             "options": {"seconds": 0.2}, **kw})


def start(eng: Engine):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(eng))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture
def engine(tmp_path):
    eng = Engine(SPEC, settings(tmp_path))
    server, base = start(eng)
    yield base, eng
    server.shutdown()
    eng.runner.close()


def call(base, method, path, body=None, key=KEY):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if r.headers.get_content_type() == "application/json" else raw)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_a_refusal_before_the_body_does_not_leave_it_for_the_next_request(engine):
    base, _ = engine
    with httpx.Client(base_url=base, headers={"Authorization": f"Bearer {KEY}"}, timeout=30) as client:
        for path, headers, status in (("/v1/jobs", {"Authorization": "Bearer other"}, 401), ("/v1/other", {}, 404)):
            refused = client.post(path, headers=headers, json={"text": "hola"})
            assert (refused.status_code, refused.headers["connection"]) == (status, "close")
            assert client.get("/v1/jobs/nothing").status_code == 404
        # A request that is read keeps the connection, also if it is refused.
        assert "connection" not in client.post("/v1/jobs", json={"n": 1}).headers


def wait(base, job_id, seconds=60):
    for _ in range(seconds * 10):
        status, job = call(base, "GET", f"/v1/jobs/{job_id}")
        if job["status"] in ("done", "failed", "cancelled"):
            return job
        time.sleep(0.1)
    raise AssertionError(job)


ECHO = {"task": "echo", "text": "hola"}


def loaded(base, seconds=60):
    """Its health once the model is loaded (503 until then)."""
    for _ in range(seconds * 20):
        status, health = call(base, "GET", "/health", key="")
        if status != 503:
            return status, health
        time.sleep(0.05)
    raise AssertionError(health)


def test_health_needs_no_key_and_says_its_version_and_the_rest_needs_it(engine):
    base, _ = engine
    status, health = loaded(base)
    assert status == 200 and health["task"] == "echo" and health["backend"] == "echo" and health["version"] == "3"
    assert call(base, "POST", "/v1/jobs", ECHO, key="wrong")[0] == 401


def test_the_engine_does_not_start_without_a_key(tmp_path, monkeypatch):
    """The key is the only access to the engine (docs/design/video-audio.md, 3.1): without one, it does not start,
    before loading its model."""
    import queve_common.engines.server as server

    class Started(Exception):
        pass

    def started(*args, **kwargs):
        raise Started

    monkeypatch.setattr(server, "Engine", started)
    monkeypatch.setattr(server, "ThreadingHTTPServer", started)
    with pytest.raises(SystemExit, match="ENGINE_API_KEY"):
        serve(SPEC, settings(tmp_path, api_key="", preload=False))


def test_without_a_key_the_engine_answers_only_its_health(tmp_path):
    eng = Engine(SPEC, settings(tmp_path, api_key="", preload=False))
    server, base = start(eng)
    try:
        assert call(base, "GET", "/health", key="")[0] == 200
        assert call(base, "GET", "/v1/jobs/0123456789abcdef01234567", key="")[0] == 401
    finally:
        server.shutdown()
        eng.runner.close()


def test_a_request_is_made_and_downloaded_and_then_forgotten(engine):
    base, eng = engine
    status, job = call(base, "POST", "/v1/jobs", ECHO)
    assert status == 202 and job["status"] == "queued"
    done = wait(base, job["id"])
    assert done["status"] == "done" and done["progress"] == 1.0 and done["info"]["file"] == "echo.wav"
    assert call(base, "GET", f"/v1/jobs/{job['id']}/result")[1] == b"HOLA"
    folder = eng.get(job["id"]).out_dir
    assert call(base, "DELETE", f"/v1/jobs/{job['id']}")[0] == 200
    assert not folder.exists() and call(base, "GET", f"/v1/jobs/{job['id']}")[0] == 404


@pytest.mark.parametrize("change, message", [({"task": "video"}, "makes echo"), ({"text": ""}, "text is required"),
                                             ({"n": 9}, "between 1 and 5"), ({"n": "x"}, "an integer")])
def test_what_the_engine_does_not_take(engine, change, message):
    base, _ = engine
    status, body = call(base, "POST", "/v1/jobs", {**ECHO, **change})
    assert status == 400 and message in body["error"]["message"] and body["error"]["kind"] == "invalid"


def test_one_request_at_a_time(engine):
    base, _ = engine
    first = call(base, "POST", "/v1/jobs", {**ECHO, "text": "uno [slow]"})[1]
    status, body = call(base, "POST", "/v1/jobs", ECHO)
    assert status == 409 and body["error"]["kind"] == "busy" and body["error"]["current"] == first["id"]


def test_cancelling_ends_the_model_process_and_the_next_request_works(engine):
    base, eng = engine
    job = call(base, "POST", "/v1/jobs", {**ECHO, "text": "largo [slow]"})[1]
    for _ in range(100):
        if call(base, "GET", f"/v1/jobs/{job['id']}")[1]["status"] == "running":
            break
        time.sleep(0.05)
    pid = eng.runner.process.pid
    status, cancelled = call(base, "DELETE", f"/v1/jobs/{job['id']}")
    assert status == 200 and cancelled["status"] == "cancelled"
    assert eng.runner.process is None or eng.runner.process.pid != pid
    again = call(base, "POST", "/v1/jobs", ECHO)[1]
    assert wait(base, again["id"])["status"] == "done"


@pytest.mark.parametrize("marker, kind", [("[fail:nan]", "nan"), ("[fail:oom]", "oom")])
def test_failures_say_their_kind(engine, marker, kind):
    base, _ = engine
    job = call(base, "POST", "/v1/jobs", {**ECHO, "text": f"falla {marker}"})[1]
    done = wait(base, job["id"])
    assert done["status"] == "failed" and done["error_kind"] == kind


def test_the_child_dying_fails_the_request_as_retryable(engine):
    base, eng = engine
    job = call(base, "POST", "/v1/jobs", {**ECHO, "text": "largo [slow]"})[1]
    for _ in range(100):
        if eng.runner.process is not None and eng.runner.process.is_alive() and eng.runner.ready:
            break
        time.sleep(0.05)
    os.kill(eng.runner.process.pid, 9)
    done = wait(base, job["id"])
    assert done["status"] == "failed" and done["error_kind"] == "crash"


def test_a_model_that_cannot_be_loaded_says_so_in_its_health(tmp_path, capfd):
    """A load that fails is not healthy (docs/design/video-audio.md, 3.1): /health answers 500 with the reason, at
    once, so whoever waits for the engine (a healthcheck, the benchmarks) stops waiting; and the log has the
    traceback. Before, it answered 200 with ready false, and the bench of the H100 waited its 30 minutes."""
    eng = Engine(SPEC, settings(tmp_path, backend="broken"))
    server, base = start(eng)
    try:
        for _ in range(100):
            status, health = call(base, "GET", "/health", key="")
            if health["load_error"]:
                break
            time.sleep(0.1)
        assert status == 500 and health["status"] == "failed"
        assert "no weights here" in health["load_error"] and not health["ready"]
        assert "Traceback (most recent call last)" in capfd.readouterr().err
    finally:
        server.shutdown()
        eng.runner.close()


def test_while_the_model_loads_the_engine_is_not_healthy(tmp_path):
    """503 while the model loads, 200 once it is loaded: a healthcheck that sees 200 can send requests."""
    eng = Engine(SPEC, settings(tmp_path, backend="slow", options={"seconds": 0.2, "load_seconds": 1.5}))
    server, base = start(eng)
    try:
        status, health = call(base, "GET", "/health", key="")
        assert status == 503 and health["status"] == "loading" and not health["ready"] and not health["load_error"]
        status, health = loaded(base)
        assert status == 200 and health["status"] == "ok" and health["ready"]
    finally:
        server.shutdown()
        eng.runner.close()


def test_an_engine_that_loads_with_its_first_request_is_healthy_before(tmp_path):
    """Without preload, the model is loaded with the first request: until then the engine is healthy (200, ready
    false), since it takes requests."""
    eng = Engine(SPEC, settings(tmp_path, preload=False))
    server, base = start(eng)
    try:
        status, health = call(base, "GET", "/health", key="")
        assert status == 200 and health["status"] == "ok" and not health["ready"]
    finally:
        server.shutdown()
        eng.runner.close()


def unloading(tmp_path, **kw):
    """An engine that shares its GPU by turns (ENGINE_UNLOAD): its model is out of memory between requests."""
    eng = Engine(SPEC, settings(tmp_path, unload=True, **kw))
    server, base = start(eng)
    return eng, server, base


def without_child(eng, seconds=30) -> bool:
    for _ in range(seconds * 20):
        if eng.runner.process is None:
            return True
        time.sleep(0.05)
    return False


def test_an_engine_that_unloads_has_no_model_process_between_requests(tmp_path):
    """It loads its model once at its start, to know that it can, and ends it; each request loads it, and the process
    has ended, with all its memory, before the request is seen as done: whoever has the turn next finds the GPU free."""
    eng, server, base = unloading(tmp_path, backend="slow", options={"seconds": 0.2, "load_seconds": 0.5})
    try:
        assert call(base, "GET", "/health", key="")[0] == 503                  # it is still checking its model
        assert loaded(base) == (200, {**loaded(base)[1], "status": "ok", "load_error": None})
        assert without_child(eng)
        for _ in range(2):
            job = call(base, "POST", "/v1/jobs", ECHO)[1]
            child = eng.runner.process
            assert wait(base, job["id"])["status"] == "done"
            assert not child.is_alive() and eng.runner.process is None
            assert call(base, "GET", f"/v1/jobs/{job['id']}/result")[1] == b"HOLA"
            assert call(base, "GET", "/health", key="")[0] == 200
    finally:
        server.shutdown()
        eng.runner.close()


@pytest.mark.parametrize("marker, status", [("[fail:oom]", "failed"), ("[slow]", "cancelled")])
def test_nor_after_a_failure_or_a_cancellation(tmp_path, marker, status):
    eng, server, base = unloading(tmp_path)
    try:
        assert loaded(base)[0] == 200 and without_child(eng)
        job = call(base, "POST", "/v1/jobs", {**ECHO, "text": f"uno {marker}"})[1]
        if status == "cancelled":
            assert call(base, "DELETE", f"/v1/jobs/{job['id']}")[1]["status"] == "cancelled"
        else:
            assert wait(base, job["id"])["status"] == status
        assert eng.runner.process is None
        assert wait(base, call(base, "POST", "/v1/jobs", ECHO)[1]["id"])["status"] == "done"
    finally:
        server.shutdown()
        eng.runner.close()


def test_a_model_that_no_longer_loads_is_not_healthy(tmp_path):
    """The load of a later request fails (a driver that broke): the engine says it in its health, as at its start."""
    eng, server, base = unloading(tmp_path)
    try:
        assert loaded(base)[0] == 200 and without_child(eng)
        eng.runner.backend = "engine_backend:Broken"
        job = call(base, "POST", "/v1/jobs", ECHO)[1]
        assert wait(base, job["id"])["error_kind"] == "load"
        assert call(base, "GET", "/health", key="")[0] == 500
    finally:
        server.shutdown()
        eng.runner.close()


def test_backends_and_their_errors():
    assert is_oom(RuntimeError("CUDA out of memory. Tried to allocate")) and not is_oom(RuntimeError("other"))
    with pytest.raises(ValueError, match="unknown backend"):
        SPEC.backend("comfyui")
    with pytest.raises(Invalid):
        text({"text": "x" * 101}, "text", 100)
    assert EngineError("nan", "black").kind == "nan"


def test_on_start_the_results_left_by_a_restart_are_removed(tmp_path):
    """The requests live in memory: after a restart nobody asks for the results of before, nor deletes them. On
    start, the folders of the requests of before are removed; the rest of the work folder stays (the folder of
    links of HeartMuLa)."""
    work = tmp_path / "work"
    (work / "0123456789abcdef01234567").mkdir(parents=True)
    (work / "0123456789abcdef01234567" / "video.mp4").write_bytes(b"video")
    (work / "heartmula-ckpt").mkdir()
    Engine(SPEC, settings(tmp_path, preload=False)).runner.close()
    assert sorted(p.name for p in work.iterdir()) == ["heartmula-ckpt"]


def test_the_settings_of_every_engine_from_its_environment(monkeypatch):
    monkeypatch.setenv("ENGINE_BACKEND", "wan")
    monkeypatch.setenv("ENGINE_API_KEY", "k")
    monkeypatch.setenv("ENGINE_MODEL_HEARTMULA_GEN", "/hf/gen")
    monkeypatch.setenv("ENGINE_PRELOAD", "no")
    assert EngineSettings.common()["unload"] is False
    monkeypatch.setenv("ENGINE_UNLOAD", "true")
    common = EngineSettings.common()
    assert common["backend"] == "wan" and common["api_key"] == "k" and common["preload"] is False and common["unload"] is True
    assert common["models"] == {"heartmula_gen": "/hf/gen"}


# -- The side of the executor (engines.client) ----------------------------------------------------------------------

class MemoryEngine:
    """An engine in memory: each GET of a request advances it until it ends as `outcome`."""

    def __init__(self, outcome="done", busy_with=None, steps=2, kind=""):
        self.outcome, self.busy_with, self.steps, self.kind = outcome, busy_with, steps, kind
        self.posted, self.deleted = [], []

    def __call__(self, request):
        path = request.url.path
        if request.method == "POST":
            if self.busy_with:
                current, self.busy_with = self.busy_with, None
                return httpx.Response(409, json={"error": {"kind": "busy", "current": current}})
            self.posted.append(json.loads(request.content))
            return httpx.Response(202, json={"id": "abc12345", "status": "queued"})
        if request.method == "DELETE":
            self.deleted.append(path.rsplit("/", 1)[1])
            return httpx.Response(200, json={"status": "cancelled"})
        if path.endswith("/result"):
            return httpx.Response(200, content=b"\x00\x00\x00\x18ftypmp42 clip")
        self.steps -= 1
        if self.steps > 0:
            return httpx.Response(200, json={"id": "abc12345", "status": "running", "progress": 0.5})
        return httpx.Response(200, json={"id": "abc12345", "status": self.outcome, "error_kind": self.kind,
                                         "error": "boom" if self.kind else None, "info": {"seconds": 5.04, "seed": 3}})


def context(tmp_path, engine, cancelled=lambda: False) -> Context:
    return Context(part={"id": 9, "params": {}}, input=None, slot={"url": "http://video:8000/"}, work=tmp_path,
                   models=httpx.Client(transport=httpx.MockTransport(engine)), cancelled=cancelled)


def test_the_executor_sends_the_request_waits_and_downloads(tmp_path):
    engine = MemoryEngine()
    out, info = client.engine_request(context(tmp_path, engine), {"task": "video", "prompt": "un faro"}, "video.mp4")
    assert out.name == "video.mp4" and out.read_bytes()[4:8] == b"ftyp" and info == {"seconds": 5.04, "seed": 3}
    assert engine.posted == [{"task": "video", "prompt": "un faro"}]
    assert engine.deleted == ["abc12345"]       # the engine forgets it once downloaded


def test_a_request_left_in_the_engine_is_cancelled_first(tmp_path):
    engine = MemoryEngine(busy_with="old0000001")
    client.engine_request(context(tmp_path, engine), {"task": "video"}, "video.mp4")
    assert engine.deleted[0] == "old0000001" and len(engine.posted) == 1


@pytest.mark.parametrize("kind, error", [("nan", Permanent), ("invalid", Permanent), ("oom", RuntimeError),
                                         ("crash", RuntimeError)])
def test_failures_of_the_engine(tmp_path, kind, error):
    engine = MemoryEngine(outcome="failed", kind=kind)
    with pytest.raises(error):
        client.engine_request(context(tmp_path, engine), {"task": "video"}, "video.mp4")
    assert engine.deleted == ["abc12345"]


def test_a_cancelled_job_stops_the_engine(tmp_path):
    engine = MemoryEngine(steps=1000)
    polls = iter([False, False, True])
    with pytest.raises(Cancelled):
        client.engine_request(context(tmp_path, engine, cancelled=lambda: next(polls)), {"task": "video"}, "video.mp4")
    assert engine.deleted == ["abc12345"]


def test_a_request_that_the_engine_refuses_is_permanent(tmp_path):
    def refuses(request):
        return httpx.Response(400, json={"error": {"message": "frames must be 4n+1", "kind": "invalid"}})

    with pytest.raises(Permanent, match="4n\\+1"):
        client.engine_request(context(tmp_path, refuses), {"task": "video"}, "video.mp4")


def test_an_engine_without_its_model_is_a_server_that_does_not_answer(tmp_path):
    """Its slot stops asking for parts until its health is good again, instead of failing one after another
    (worker/agent/loop.py: the unreachable servers)."""
    engine = MemoryEngine(outcome="failed", kind="load")
    with pytest.raises(httpx.TransportError, match="boom"):
        client.engine_request(context(tmp_path, engine), {"task": "video"}, "video.mp4")
    assert engine.deleted == ["abc12345"]
