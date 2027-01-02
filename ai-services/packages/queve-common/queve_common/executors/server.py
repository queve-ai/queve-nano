"""The contract of the executors (docs/design/custom-services.md, 2.5): a small HTTP server per module of steps (those
of the platform in worker/executors/, or the executor of a GPU service), which the agent of the node calls for each
part. It runs the step, reads its input and writes its output with the URLs
the agent gives it, and says what it consumed. It never sees the token of the worker, nor the store of objects.

    GET    /v1/steps                 {"steps": [...], "unsigned": [...], "marks": true|false}: the steps it runs (the health
                                     check too), those whose results it cannot mark as generated with AI (queve signs them)
                                     and whether it marks what the others give (not with the marking off)
    GET    /metrics/marking          what it counts of the contents that it signs, for Prometheus (queve_common.marking)
    POST   /v1/steps/<step>          runs the step of a part, with this body:
             part          the part as the service lent it (id, kind, params, units, slot, resource, queue…)
             input_url     where to GET its input (null: it has none)
             output_url    where to PUT its output
             slot          the slot of the part: the server, the address and the model of its resource
             slots         every slot of the node, by name: the addresses of the resources it may use
             models_key    the key of the model servers
             vllm_priority the priority of the deferred parts on vLLM
           and answers
             200 {"usage": {...}, "output": true|false}
             422 {"error": "...", "retryable": false}       an error a retry would not fix (Permanent)
             409 {"error": "Cancelado.", "cancelled": true}  the agent cancelled it while it ran (Cancelled)
             503 {"error": "...", "back_off": seconds}       what runs it is busy: back to the queue, without a failed
                                                             attempt (Busy)
             500 {"error": "...", "retryable": true, "unreachable": true|false}   any other error; unreachable: a
                 server it calls does not answer
             404 a step it does not run
    DELETE /v1/parts/<id>            cancels a part that runs: its step sees ctx.cancelled() and stops (a long part:
                                     video, music); the others end and their result is thrown away by the agent.
    DELETE /v1/parts                 cancels every part that runs: the agent, when it starts, for those of an agent of
                                     before that ended without saying it (killed, a restart).
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

from ..texts import Texts
from .base import GENERATING, HANDLERS, MARKING, Busy, Cancelled, Context, Permanent

t = Texts(Path(__file__).resolve().parents[1])

log = logging.getLogger("executor")

STEP = re.compile(r"^/v1/steps/([\w.-]+)$")
PART = re.compile(r"^/v1/parts/(\d+)$")
# Reading and writing the files of a part: the agent of the node is next to it.
FILES_TIMEOUT = httpx.Timeout(60, read=900)


class Executor:
    """The steps of this process (HANDLERS: those of the modules imported) and the parts it runs."""

    def __init__(self, work_dir: str, transport: httpx.BaseTransport | None = None):
        self.work_dir = Path(work_dir)
        self.transport = transport          # the tests: the model servers and the files, in memory
        self.running: dict[int, threading.Event] = {}
        self.lock = threading.Lock()

    def steps(self) -> list[str]:
        """The steps that it runs: without those that mark if this process cannot sign (queve_common.marking)."""
        from queve_common import marking

        hidden = MARKING if not marking.ready() else set()
        return sorted(set(HANDLERS) - hidden)

    def unsigned(self) -> list[str]:
        """The steps whose results leave this process without the marks of the content generated with AI, because it has
        no signer: queve signs them (docs/design/content-marking.md, 2.5)."""
        from queve_common import marking

        return [] if marking.ready() else sorted(GENERATING & set(HANDLERS))

    @staticmethod
    def marks() -> bool:
        """Whether what leaves this process leaves marked: not if the marking is off, though its steps run as well."""
        from queve_common import marking

        return marking.enabled() and marking.ready()

    def cancel(self, part_id: int | None = None) -> int:
        """Cancels a part (every part, without part_id): how many it cancelled."""
        with self.lock:
            flags = list(self.running.values()) if part_id is None else \
                [f for f in [self.running.get(part_id)] if f is not None]
        for flag in flags:
            flag.set()
        return len(flags)

    def run(self, step: str, body: dict) -> tuple[int, dict]:
        """Runs a step: (status, answer), as the contract says."""
        fn = HANDLERS.get(step) if step in self.steps() else None
        if fn is None:
            return 404, {"error": f"this executor does not run the step {step}", "retryable": False}
        part = body.get("part") or {}
        part_id = int(part.get("id", 0))
        flag = threading.Event()
        with self.lock:
            self.running[part_id] = flag
        self.work_dir.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"part-{part_id}-", dir=self.work_dir))
        key = body.get("models_key") or ""
        models = httpx.Client(headers={"Authorization": f"Bearer {key}"} if key else {},
                              timeout=httpx.Timeout(30, read=1800), transport=self.transport,
                              event_hooks={"response": [rests]})
        files = httpx.Client(timeout=FILES_TIMEOUT, transport=self.transport)
        try:
            source = self._download(files, body.get("input_url"), work / "input")
            ctx = Context(part=part, input=source, slot=body.get("slot") or {}, work=work, models=models,
                          vllm_priority=int(body.get("vllm_priority", 10)), cancelled=flag.is_set,
                          slots=body.get("slots") or {}, models_key=key)
            result, usage = fn(ctx)
            if result is not None:
                self._upload(files, result, body["output_url"])
            return 200, {"usage": usage, "output": result is not None}
        except Cancelled:
            return 409, {"error": t("Cancelled."), "cancelled": True}
        except Busy as e:
            log.info("part %s (%s): busy, back to the queue: %s", part_id, step, e)
            return 503, {"error": f"Busy: {e}"[:500], "back_off": e.seconds, "retryable": True}
        except Permanent as e:
            log.warning("part %s (%s) failed: %s", part_id, step, e)
            return 422, {"error": f"{type(e).__name__}: {e}"[:500], "retryable": False}
        except Exception as e:  # noqa: BLE001 - the agent reports it, and the service retries the part
            log.warning("part %s (%s) failed: %s", part_id, step, type(e).__name__)
            return 500, {"error": f"{type(e).__name__}: {e}"[:500], "retryable": True,
                         "unreachable": isinstance(e, httpx.TransportError)}
        finally:
            models.close()
            files.close()
            with self.lock:
                self.running.pop(part_id, None)
            shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _download(files: httpx.Client, url: str | None, target: Path) -> Path | None:
        if not url:
            return None
        with files.stream("GET", url) as r:
            _check(r, "the input of the part could not be read")
            with target.open("wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return target

    @staticmethod
    def _upload(files: httpx.Client, result: Path, url: str) -> None:
        with result.open("rb") as f:
            r = files.put(url, content=f, headers={"Content-Type": "application/octet-stream",
                                                   "Content-Length": str(result.stat().st_size)})
        _check(r, "the output of the part could not be written")


def _check(r: httpx.Response, what: str) -> None:
    """Without the address in the error, as raise_for_status says it: it has the secret of the files of the part."""
    if not r.is_success:
        raise RuntimeError(f"{what}: {r.status_code}")


# What the door says (door/app.py, busy) when a deployment that its owner lends only while idle does not take a part now.
BACK_OFF = "Queve-Back-Off"


def rests(r: httpx.Response) -> None:
    """Busy if the deployment that a step asked is resting, whatever the step does with its errors: insisting would take
    its time from its owner."""
    if BACK_OFF in r.headers:
        said = r.headers[BACK_OFF]
        raise Busy("the deployment is busy or does not answer", float(said) if said.isdigit() else 0)


def make_server(address: tuple[str, int], executor: Executor) -> ThreadingHTTPServer:
    """The HTTP server of an executor (port 0: any free one, the tests)."""

    class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm = True      # or each answer in several writes waits 40 ms for an ACK
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):     # its own log: the warnings of the parts
            pass

        def _answer(self, status: int, data: dict) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/v1/steps":
                return self._answer(200, {"steps": executor.steps(), "unsigned": executor.unsigned(), "marks": executor.marks()})
            if self.path == "/metrics/marking":
                from queve_common import marking

                raw = marking.metrics().encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self._answer(404, {"error": "not found"})

        def do_POST(self):
            match = STEP.match(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            if match is None:
                return self._answer(404, {"error": "not found"})
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self._answer(400, {"error": "the body is not JSON", "retryable": False})
            self._answer(*executor.run(match.group(1), body))

        def do_DELETE(self):
            if self.path == "/v1/parts":
                return self._answer(200, {"cancelled": executor.cancel()})
            match = PART.match(self.path)
            if match is None:
                return self._answer(404, {"error": "not found"})
            self._answer(200, {"cancelled": executor.cancel(int(match.group(1)))})

    server = Server(address, Handler)
    return server


def serve(modules: list[str], name: str) -> None:
    """Imports the steps of `modules` (their import paths: "executors.calls", "executor") and serves them on
    EXECUTOR_PORT (and, as a load of a runner, only on the loopback: EXECUTOR_HOST), with the work folders in WORK_DIR; `name` is that of the piece in GlitchTip ("exec-media")."""
    import importlib

    from queve_common.errors import init_error_tracking

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    init_error_tracking(name)
    for module in modules:
        importlib.import_module(module)
    port = int(os.environ.get("EXECUTOR_PORT", "8000"))
    work = Path(os.environ.get("WORK_DIR", "/work"))
    # The folders of the parts of before a restart (a volume): nothing runs yet, so every one of them is old.
    for old in work.glob("part-*"):
        shutil.rmtree(old, ignore_errors=True)
    server = make_server((os.environ.get("EXECUTOR_HOST") or "0.0.0.0", port), Executor(str(work)))
    log.info("executor of %s on port %s: %s", ", ".join(modules), port, ", ".join(sorted(HANDLERS)))
    from queve_common import marking

    if MARKING & set(HANDLERS) and not marking.ready():
        log.warning("content marking is on and there is no signer: this executor does not offer %s "
                    "(docs/design/content-marking.md)", ", ".join(sorted(MARKING & set(HANDLERS))))
    if GENERATING & set(HANDLERS) and not marking.ready():
        log.info("this executor has no signer: queve signs what %s generate", ", ".join(sorted(GENERATING & set(HANDLERS))))
    server.serve_forever()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Every thread of every slot of the node may ask at once (16 of llm-reasoning alone): the 5 of the standard library
    # reset some of them.
    request_queue_size = 128
