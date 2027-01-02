"""What the tests of the adapter share: an adapter as a service apart (its process, as its image starts it) or in this
process, a connection of the SDK to it, as that of a service, and what is behind it."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from queve_service.connection import Connection

import adapter

HERE = Path(__file__).resolve().parents[1]
CREDENTIAL, PERSON_KEY, SECRET = "process-of-summary-now", "sk-key-of-the-person", "a-secret-of-the-adapter-of-the-tests"
UPSTREAM_KEY = "sk-upstream-that-nobody-sees"
SERVICE = "summary_now"


def settings(folder, openai_url: str = "http://127.0.0.1:9/v1", **more) -> dict[str, str]:
    return {"ADAPTER_OPENAI_URL": openai_url, "ADAPTER_OPENAI_KEY": UPSTREAM_KEY, "ADAPTER_MODELS": "chat=llm",
            "ADAPTER_SERVICES": f"{SERVICE}={CREDENTIAL},other=process-of-another-one", "ADAPTER_SECRET": SECRET,
            "ADAPTER_DATA": str(folder), "ADAPTER_PERSON_KEY": PERSON_KEY, "ADAPTER_PERSON": "ana", **more}


@dataclass
class Running:
    """An adapter, and how its services ask it. `here`: in their process, by its transport and without a credential."""

    url: str
    transport: Callable[[str], httpx.BaseTransport | None]
    here: bool = False
    log: Path | None = None

    def connection(self, service: str = SERVICE, credential: str = CREDENTIAL) -> Connection:
        return Connection(self.url, f"{self.url}/api/openai/v1", credential, service, manifest={}, platform_key="",
                          transport=self.transport(service))

    @property
    def http(self) -> httpx.Client:
        """Whoever reaches it from outside: without the service that a connection of this process says."""
        return httpx.Client(base_url=self.url, transport=self.transport(""))


def here(platform: adapter.Adapter) -> Running:
    return Running("http://adapter", partial(adapter.Local, platform), here=True)


@contextlib.contextmanager
def in_this_process(folder, **more) -> Iterator[Running]:
    environ = settings(folder, **more)
    config, client = adapter.load(environ), adapter.client_of_the_platform()
    platform = adapter.Adapter(config, adapter.source_of(environ, config, client), client)
    try:
        yield here(platform)
    finally:
        platform.close()


@contextlib.contextmanager
def apart(folder, **more) -> Iterator[Running]:
    environ = {"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1", "QUEVE_LANGUAGE": "es", **settings(folder, **more)}
    Path(folder).mkdir(parents=True, exist_ok=True)
    with gunicorn("server:make()", HERE, environ, Path(folder) / "log") as url:
        yield Running(url, lambda service: None, log=Path(folder) / "log")


MODES = {"apart": apart, "here": in_this_process}


@contextlib.contextmanager
def gunicorn(application: str, folder: Path, environ: dict[str, str], log: Path) -> Iterator[str]:
    """An application of WSGI in its process, on a free port of this machine or in that of PORT: its address."""
    with log.open("wb") as out:
        process = subprocess.Popen([sys.executable, "-m", "gunicorn", application, "--bind", f"127.0.0.1:{environ.get('PORT', 0)}", "--no-control-socket",
                                    "--worker-class", "gthread", "--threads", "8", "--graceful-timeout", "2", "--keep-alive", "150"],
                                   env=environ, cwd=folder, stdout=out, stderr=subprocess.STDOUT)
    try:
        yield _address(process, log)
    finally:
        process.send_signal(signal.SIGQUIT)         # without waiting for the connections of the tests
        process.wait(20)


def _address(process: subprocess.Popen, log: Path) -> str:
    for _ in range(300):
        text = log.read_text()
        if "Booting worker" in text:
            return text.split("Listening at: ")[1].split()[0]
        assert process.poll() is None, text
        time.sleep(0.1)
    raise AssertionError(log.read_text())


@contextlib.contextmanager
def serving(answer: Callable[[httpx.Request], httpx.Response]) -> Iterator[str]:
    """What is behind, on a free port of this machine: each request of HTTP, to `answer`. An answer whose stream fails is cut."""
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            found = answer(httpx.Request(self.command, f"http://{self.headers['Host']}{self.path}", headers=list(self.headers.items()),
                                         content=body))
            whole = "content-length" in found.headers or found.status_code == 204
            self.send_response(found.status_code)
            for name, value in found.headers.items():
                self.send_header(name, value)
            if not whole:
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                for piece in filter(None, found.stream):
                    self.wfile.write(piece if whole else b"%x\r\n%s\r\n" % (len(piece), piece))
                self.wfile.write(b"" if whole else b"0\r\n\r\n")
            except httpx.HTTPError:
                self.close_connection = True

        do_GET = do_POST = do_PUT = do_DELETE = do

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def context(conn: Connection, key: str = PERSON_KEY, **more):
    asked = {"method": "POST", "path": "/api/queve/v1/summary_now", "keys": True, "delegate": True, **more}
    return conn.context(headers={"authorization": f"Bearer {key}"} if key else {}, **asked)
