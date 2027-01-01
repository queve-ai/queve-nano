"""The base of the executors of parts (queve_common.executors; docs/design/custom-services.md, 2.5): a step registered
with its module, served by HTTP as the agent of a node calls it, and run alone as the tests of a GPU service do."""

from __future__ import annotations

import threading
import time

import httpx
import pytest

from queve_common.executors import HANDLERS, Cancelled, Context, Permanent, handler
from queve_common.executors.server import Executor, make_server
from queve_common.executors.testing import run_step


@pytest.fixture
def steps(monkeypatch):
    """Steps made up here, removed afterwards."""
    registered = {}

    def register(name):
        def wrap(fn):
            monkeypatch.setitem(HANDLERS, name, fn)
            registered[name] = fn
            return fn
        return wrap

    @register("test.reverse")
    def reverse(ctx: Context):
        out = ctx.output()
        out.write_bytes(ctx.input.read_bytes()[::-1])
        return out, {"bytes": ctx.input.stat().st_size, "key": ctx.models_key, "server": ctx.slot.get("url"),
                     "times": ctx.params.get("times", 1)}

    @register("test.wrong")
    def wrong(ctx: Context):
        raise Permanent("the input is not valid")

    @register("test.long")
    def long(ctx: Context):
        for _ in range(500):
            if ctx.cancelled():
                raise Cancelled()
            time.sleep(0.01)
        return None, {}

    @register("test.engine")
    def engine(ctx: Context):
        answer = ctx.models.post(f"{ctx.slot['url']}/v1/greet", json={"name": ctx.params["name"]})
        answer.raise_for_status()
        out = ctx.output()
        out.write_text(answer.json()["text"])
        return out, {"requests": 1}

    return registered


def test_handler_registers_a_step():
    @handler("test.registered")
    def step(ctx):
        return None, {}

    try:
        assert HANDLERS["test.registered"] is step
    finally:
        HANDLERS.pop("test.registered")


def test_a_step_alone(steps):
    outcome = run_step("test.reverse", b"hola", params={"times": 2}, slot={"url": "http://engine:8000"},
                       models_key="k")
    assert outcome.output == b"aloh"
    assert outcome.usage == {"bytes": 4, "key": "k", "server": "http://engine:8000", "times": 2}
    with pytest.raises(Permanent):
        run_step("test.wrong")


def test_a_step_alone_with_its_engine_in_memory(steps):
    def engine(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer k" and request.url.path == "/v1/greet"
        return httpx.Response(200, json={"text": "Hola, Ana"})

    outcome = run_step("test.engine", params={"name": "Ana"}, slot={"url": "http://engine:8000"}, models_key="k",
                       transport=httpx.MockTransport(engine))
    assert outcome.output == b"Hola, Ana" and outcome.usage == {"requests": 1}


@pytest.fixture
def served(steps, tmp_path):
    """The executor, by HTTP, and the files of its parts in memory (where the agent would give them)."""
    files: dict[str, bytes] = {"/in": b"hola"}

    def store(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, content=files[request.url.path])
        files[request.url.path] = request.read()
        return httpx.Response(204)

    server = make_server(("127.0.0.1", 0), Executor(str(tmp_path / "work"), transport=httpx.MockTransport(store)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", files
    server.shutdown()
    server.server_close()


def part(kind: str, **extra) -> dict:
    return {"part": {"id": 7, "kind": kind, "params": {}}, "input_url": "http://files/in",
            "output_url": "http://files/out", "slot": {"url": "http://engine:8000"}, "models_key": "k", **extra}


def test_the_contract_of_the_server(served):
    url, files = served
    assert "test.reverse" in httpx.get(f"{url}/v1/steps").json()["steps"]
    answer = httpx.post(f"{url}/v1/steps/test.reverse", json=part("test.reverse"))
    assert answer.status_code == 200 and answer.json()["output"] is True and files["/out"] == b"aloh"
    answer = httpx.post(f"{url}/v1/steps/test.wrong", json=part("test.wrong"))
    assert answer.status_code == 422 and answer.json()["retryable"] is False
    assert httpx.post(f"{url}/v1/steps/mystery.run", json=part("mystery.run")).status_code == 404


def test_the_server_cancels_a_part_that_runs(served):
    url, _ = served
    outcome = []
    t = threading.Thread(target=lambda: outcome.append(httpx.post(f"{url}/v1/steps/test.long",
                                                                  json=part("test.long", input_url=None))))
    t.start()
    time.sleep(0.2)
    assert httpx.delete(f"{url}/v1/parts/7").json() == {"cancelled": 1}
    t.join(5)
    assert outcome[0].status_code == 409 and outcome[0].json()["cancelled"] is True


def test_a_deployment_that_rests_is_not_a_failure_of_the_part(tmp_path):
    """The door says that a deployment lent while idle does not take the part now (Queve-Back-Off): whatever step asked
    it, the part goes back to the queue with the time that it asked for."""
    import httpx

    from queve_common.executors import handler
    from queve_common.executors.base import HANDLERS
    from queve_common.executors.server import Executor

    @handler("rests.ask")
    def ask(ctx):
        ctx.models.post("http://door/deployment@dep-1/v1/chat/completions", json={"model": "x", **ctx.extra_body})
        return None, {}

    seen = []

    def answer(request):
        seen.append(request)
        return httpx.Response(503, headers={"Queve-Back-Off": "42"})
    try:
        executor = Executor(str(tmp_path), transport=httpx.MockTransport(answer))
        status, said = executor.run("rests.ask", {"part": {"id": 1, "queue": {"body": {"extra_body": {"priority": 9}}}}})
    finally:
        del HANDLERS["rests.ask"]
    assert status == 503 and said["back_off"] == 42 and len(seen) == 1
    assert b'"priority":9' in seen[0].content.replace(b" ", b"")
