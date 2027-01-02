"""call.service: a deferred call to a route of a service (portal/jobs/calls/deferred_service.py), sent as it came to where the
service answers, with the headers that the portal gives with the part (the token of the execution, Idempotency-Key and
Queve-Deferred): the answer kept as it went out (a 4xx too), a 5xx retried by the queue, a part without where to send it
and a job cancelled while the service answers."""

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executors.base import Permanent
from executors.calls import steps


class Service(BaseHTTPRequestHandler):
    seen: list = []
    status = 200
    delay = 0.0

    def do_POST(self):  # noqa: N802 - the name of http.server
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Service.seen.append({"path": self.path, "headers": dict(self.headers), "body": body})
        time.sleep(Service.delay)
        answer = json.dumps({"summary": "corto", "got": body.decode(errors="replace")}).encode()
        self.send_response(Service.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *args):
        pass


@pytest.fixture
def service():
    Service.seen, Service.status, Service.delay = [], 200, 0.0
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def context(tmp_path, head: dict, body: bytes, call: dict | None, cancelled=lambda: False) -> steps.Context:
    src = tmp_path / "request"
    src.write_bytes(json.dumps(head).encode() + b"\n" + body)
    part = {"id": 4, "params": {"timeout": 30, "max_response_bytes": 1 << 20}, **({"call": call} if call else {})}
    return steps.Context(part=part, input=src, work=tmp_path, slot={}, models=httpx.Client(), cancelled=cancelled)


HEAD = {"method": "POST", "path": "/api/queve/v1/summary_now?lang=es", "headers": {"accept": "application/json"},
        "raw": {"content_type": "application/json", "size": 15}}
CALL = {"headers": {"Authorization": "Bearer eyJ.execution.token", "Idempotency-Key": "call_1",
                    "Queve-Deferred": "call_1"}}


def test_the_request_as_it_came_with_the_token_of_the_execution_and_the_answer_as_it_went(tmp_path, service):
    ctx = context(tmp_path, HEAD, b'{"text":"hola"}', {**CALL, "url": f"{service}/api/queve/v1/summary_now?lang=es"})
    out, usage = steps.call_service(ctx)
    seen = Service.seen[0]
    assert seen["path"] == "/api/queve/v1/summary_now?lang=es" and seen["body"] == b'{"text":"hola"}'
    assert seen["headers"]["Authorization"] == "Bearer eyJ.execution.token"
    assert seen["headers"]["Idempotency-Key"] == "call_1" and seen["headers"]["Queve-Deferred"] == "call_1"
    assert seen["headers"]["Content-Type"] == "application/json" and seen["headers"]["accept"] == "application/json"
    assert json.loads(out.read_bytes())["summary"] == "corto"
    assert usage == {"response": {"status": 200, "content_type": "application/json"}}


def test_a_json_body_of_the_envelope_and_a_4xx_kept_as_the_answer(tmp_path, service):
    Service.status = 422
    head = {"method": "POST", "path": "/api/queve/v1/summary_now", "headers": {}, "json": {"text": "hola"}}
    out, usage = steps.call_service(context(tmp_path, head, b"", {**CALL, "url": f"{service}/api/queve/v1/summary_now"}))
    assert json.loads(Service.seen[0]["body"]) == {"text": "hola"}
    assert usage["response"]["status"] == 422 and json.loads(out.read_bytes())["summary"] == "corto"


def test_a_5xx_is_retried_by_the_queue(tmp_path, service):
    Service.status = 503
    with pytest.raises(RuntimeError, match="503"):
        steps.call_service(context(tmp_path, HEAD, b'{"text":"hola"}', {**CALL, "url": f"{service}/x"}))


def test_without_where_to_send_it_the_part_fails_for_good(tmp_path):
    with pytest.raises(Permanent, match="no_longer_allowed"):
        steps.call_service(context(tmp_path, HEAD, b'{"text":"hola"}', None))


def test_a_job_cancelled_while_its_service_answers_cuts_the_call(tmp_path, service):
    Service.delay = 3.0
    started = time.monotonic()
    ctx = context(tmp_path, HEAD, b'{"text":"hola"}', {**CALL, "url": f"{service}/x"},
                  cancelled=lambda: time.monotonic() - started > 0.5)
    with pytest.raises(Permanent, match="cancelled"):
        steps.call_service(ctx)
    assert time.monotonic() - started < 2.5
