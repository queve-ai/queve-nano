"""The HTTP contract of an engine of long jobs (docs/design/video-audio.md, 3.1; the api.yaml of each service).
Standard library only.

    GET    /health                 ready, busy, backend, task and the version of its API (no key needed): 200 if it
                                   takes requests, 503 while its model loads, 500 if it could not load it
    POST   /v1/jobs                a request (JSON) -> 202 {"id", "status"}; 409 if another one is in progress
    GET    /v1/jobs/{id}           status, progress, error and what was made
    DELETE /v1/jobs/{id}           cancel it (ends the model process) or forget it and its file
    GET    /v1/jobs/{id}/result    the file (video/mp4, audio/wav)

One request at a time: the GPU is the engine's alone and the jobs service sends one part per engine. The engine knows
nothing of people, projects or quotas: its key (ENGINE_API_KEY, in queve that of the model servers) is the only
access, and only the worker of the services VM has it.

What changes from one service to another is its Spec: its task, its backends and the check of its requests.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, field
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Callable

from .base import Invalid
from .runner import Runner, Task
from .settings import EngineSettings

log = logging.getLogger("engine")
TASK_ID = re.compile(r"[0-9a-f]{24}")      # secrets.token_hex(12): the name of the folder of a request
JOB_PATH = re.compile(r"^/v1/jobs/([a-z0-9]{8,40})(/result)?$")
CONTENT_TYPES = {".mp4": "video/mp4", ".wav": "audio/wav"}
MAX_BODY = 25 * 1024 * 1024


@dataclass(frozen=True)
class Spec:
    """An engine of a service: its task ("video", "music"), its backends by name ("<module>:<class>", loaded in the
    child process), the check of its requests (check(request, settings, folder) -> the request as its backend gets
    it, or Invalid; the folder of the request, for what it brings, such as an image) and the version of its API."""
    task: str
    backends: dict[str, str]
    check: Callable[[dict, EngineSettings, Path], dict]
    version: str = "1"
    content_types: dict[str, str] = field(default_factory=lambda: dict(CONTENT_TYPES))

    def backend(self, name: str) -> str:
        if name not in self.backends:
            raise ValueError(f"unknown backend {name!r} for {self.task}: {', '.join(sorted(self.backends))}")
        return self.backends[name]


class Engine:
    def __init__(self, spec: Spec, settings: EngineSettings):
        self.spec, self.settings = spec, settings
        self.task = spec.task
        backend = spec.backend(settings.backend)
        settings.work_dir.mkdir(parents=True, exist_ok=True)
        self.remove_old_results()
        self.runner = Runner(backend, settings)
        self.tasks: dict[str, Task] = {}
        self.lock = threading.Lock()
        if settings.preload:
            self.runner.start()

    def submit(self, request: dict) -> Task:
        with self.lock:
            current = self.runner.busy()
            if current is not None:
                raise Busy(current.id)
            self.purge()
            task_id = secrets.token_hex(12)
            out = self.settings.work_dir / task_id
            out.mkdir(parents=True)
            try:
                if request.get("task") != self.task:
                    raise Invalid(f"this engine makes {self.task}, not {request.get('task')!r}")
                checked = self.spec.check(request, self.settings, out)
            except Invalid:
                shutil.rmtree(out, ignore_errors=True)
                raise
            task = Task(id=task_id, request=checked, out_dir=out)
            self.tasks[task_id] = task
            self.runner.submit(task)
            log.info("request %s queued (%s)", task_id, self.task)
            return task

    def get(self, task_id: str) -> Task | None:
        return self.tasks.get(task_id)

    def delete(self, task_id: str) -> Task | None:
        with self.lock:
            task = self.tasks.get(task_id)
            if task is None:
                return None
            if not task.final:
                self.runner.cancel(task)
                log.info("request %s cancelled", task_id)
            self.tasks.pop(task_id, None)
            shutil.rmtree(task.out_dir, ignore_errors=True)
            return task

    def remove_old_results(self) -> None:
        """The folders of the requests of before a restart: they live in memory, so nobody asks for those results
        nor deletes them. Only the folders of requests (named by their id); the rest stays (HeartMuLa's links)."""
        old = [p for p in self.settings.work_dir.iterdir() if p.is_dir() and TASK_ID.fullmatch(p.name)]
        for p in old:
            shutil.rmtree(p, ignore_errors=True)
        if old:
            log.info("removed the results of %s requests of before the start", len(old))

    def purge(self) -> None:
        """Forget the finished requests that nobody deleted."""
        limit = time.time() - self.settings.keep_seconds
        for task_id, task in list(self.tasks.items()):
            if task.final and (task.finished or 0) < limit:
                self.tasks.pop(task_id, None)
                shutil.rmtree(task.out_dir, ignore_errors=True)

    def health(self) -> tuple[int, dict]:
        """Its HTTP status and its body (docs/design/video-audio.md, 3.1): 200 "ok" when it takes requests (its model
        loaded, or loaded with the first request without preload), 503 "loading" while a child loads the model and
        500 "failed" with the reason if it could not: whoever waits for the engine (a healthcheck, the benchmarks)
        sees it at once, not a 200 with ready false."""
        busy = self.runner.busy()
        load_error = self.runner.load_error
        if load_error:
            code, status = 500, "failed"
        elif self.runner.loading():
            code, status = 503, "loading"
        else:
            code, status = 200, "ok"
        return code, {"status": status, "version": self.spec.version, "backend": self.settings.backend,
                      "task": self.task, "ready": self.runner.ready, "busy": busy.id if busy else None,
                      "load_error": load_error or None}


class Busy(Exception):
    def __init__(self, current: str):
        super().__init__(current)
        self.current = current


def make_handler(engine: Engine):
    class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm = True      # or each answer in several writes waits 40 ms for an ACK
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # one line per request, without query strings
            log.info("%s %s %s", self.command, self.path.split("?")[0], args[1] if len(args) > 1 else "")

        def _json(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def _error(self, status: int, message: str, kind: str, **extra) -> None:
            self._json(status, {"error": {"message": message, "kind": kind, **extra}})

        def _authorised(self) -> bool:
            # Without a key nobody is let in (serve() does not even start).
            key = engine.settings.api_key
            given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if key and hmac.compare_digest(given.encode(), key.encode()):
                return True
            self._error(401, "invalid key", "unauthorised")
            return False

        def do_GET(self):  # noqa: N802
            if self.path == "/health":
                return self._json(*engine.health())
            if not self._authorised():
                return None
            m = JOB_PATH.match(self.path)
            task = engine.get(m.group(1)) if m else None
            if task is None:
                return self._error(404, "no such request", "not_found")
            if not m.group(2):
                return self._json(200, task.public())
            if task.status != "done":
                return self._error(409, f"the request is {task.status}", "not_done")
            path = task.out_dir / task.info["file"]
            self.send_response(200)
            self.send_header("Content-Type", engine.spec.content_types.get(path.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(path.stat().st_size))
            self.end_headers()
            with path.open("rb") as f:
                shutil.copyfileobj(f, self.wfile)
            return None

        def do_POST(self):  # noqa: N802
            # A refusal before the body is read closes the connection (_json says so): kept, the body would be taken
            # for the start of the next request.
            length = int(self.headers.get("Content-Length") or 0)
            closing = self.close_connection
            self.close_connection = closing or length > 0
            if not self._authorised():
                return None
            if self.path != "/v1/jobs":
                return self._error(404, "not found", "not_found")
            if length > MAX_BODY:
                return self._error(413, "the request is too large", "invalid")
            body = self.rfile.read(length)
            self.close_connection = closing
            try:
                request = json.loads(body or b"{}")
                if not isinstance(request, dict):
                    raise ValueError
            except ValueError:
                return self._error(400, "the body must be a JSON object", "invalid")
            try:
                task = engine.submit(request)
            except Busy as e:
                return self._error(409, "another request is in progress", "busy", current=e.current)
            except Invalid as e:
                return self._error(400, str(e), "invalid")
            return self._json(202, task.public())

        def do_DELETE(self):  # noqa: N802
            if not self._authorised():
                return None
            m = JOB_PATH.match(self.path)
            task = engine.delete(m.group(1)) if m and not m.group(2) else None
            if task is None:
                return self._error(404, "no such request", "not_found")
            return self._json(200, task.public())

    return Handler


def serve(spec: Spec, settings: EngineSettings) -> None:
    if not settings.api_key:
        raise SystemExit("ENGINE_API_KEY is empty: the key of the model servers is the only access to the engine, "
                         "without it anybody in the network would use it (docs/design/video-audio.md, 3.1)")
    engine = Engine(spec, settings)
    server = ThreadingHTTPServer(("0.0.0.0", settings.port), make_handler(engine))
    log.info("engine %s (%s) on port %s", settings.backend, engine.task, settings.port)
    try:
        server.serve_forever()
    finally:
        engine.runner.close()
