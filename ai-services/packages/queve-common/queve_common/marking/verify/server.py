"""The service content-verify (docs/design/content-marking.md, 6.2): the portal, the only one that reaches it, sends it the
bytes of a file and gets what check.py says of it.

    POST /verify   the file as the body, with its Content-Length: 200 with the result (verify.answer), or a refusal,
                   {"error": {"code": …}}: 413 too_large and too_long, 415 unsupported, 422 unreadable (it is not what it
                   seems) and not_checked (the check did not end), 503 saturated
    GET /health    whether it can check: the lists of trust and the tools of the watermark

This process does not read a file: it looks at its first bytes, leaves it in a folder of its own in memory (tmpfs), which
goes whatever happens, and starts check.py on it, in a group of processes that is killed when its time is over. In the
log, the type of each file, its size, its result and how long it took: never its name, which does not even arrive, nor
anything of its content.

Standard library, a thread per request, as the marking proxy (../proxy.py)."""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import watermark
from . import Refused, answer, max_bytes, max_seconds, reader_settings, retired, simultaneous, type_of

log = logging.getLogger("queve.content_verify")
PORT = 8000
CHUNK = 1 << 16
HEAD = 1 << 20                      # what is looked at to know a type: the ID3 of a FLAC may be long
STALLED = 15                        # seconds without a byte of who sends the file
WAIT = 10                           # seconds that a file received waits for its turn
FILES = 3                           # files here at a time for each one being checked: those that arrive, and those that wait
SAID = 64 << 10                     # of the output of a check
STATUS = {"too_large": 413, "too_long": 413, "unsupported": 415, "unreadable": 422, "not_checked": 422, "saturated": 503}
TOOLS = ("image-check", "speech-check", "music")


class Slots:
    """How many files are here at a time (what the memory holds) and how many are being checked."""

    def __init__(self, checks: int):
        self.files, self.checks = threading.BoundedSemaphore(checks * FILES), threading.BoundedSemaphore(checks)


def run(path: Path, mime: str) -> dict:
    """What check.py says of a file, however it ends: {"manifest": …, "watermark": …, "refused": …}, what it had time to."""
    # Only what it needs of the environment, and its temporary files beside the file, which go with it.
    env = {k: v for k, v in os.environ.items()
           if k in ("PATH", "LANG", "PYTHONPATH", "LD_LIBRARY_PATH", "VIRTUAL_ENV")
           or k.startswith(("CONTENT_SIGNING_ROOTS", "CONTENT_SIGNING_TSA_ROOTS", "CONTENT_VERIFY_", "WATERMARK_"))}
    env |= {"WORK_DIR": str(path.parent), "TMPDIR": str(path.parent), "HOME": str(path.parent), "PYTHONDONTWRITEBYTECODE": "1"}
    process = subprocess.Popen([sys.executable, "-m", *check_module(), str(path), mime], env=env, start_new_session=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(max_seconds(), _kill, [process])
    timer.start()
    try:
        # Up to SAID, and until it closes its output or is killed.
        said = process.stdout.read(SAID)
    finally:
        timer.cancel()
        _kill(process)              # also what it may have started and left behind
        process.stdout.close()
        process.wait()
    found: dict = {}
    for line in said.splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            found |= item
    return found


def check_module() -> tuple[str, ...]:
    """The module of the check (the tests put another one)."""
    return ("queve_common.marking.verify.check",)


def _kill(process) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def verify(path: Path) -> dict:
    """The result of a file, or Refused."""
    with path.open("rb") as file:
        mime = type_of(file.read(HEAD))
    if mime is None:
        raise Refused("unsupported")
    found = run(path, mime)
    if isinstance(found.get("refused"), str):
        raise Refused(found["refused"] if found["refused"] in STATUS else "not_checked")
    if not isinstance(found.get("manifest"), dict):
        raise Refused("not_checked")
    return answer(mime, found["manifest"], found.get("watermark"))


class Handler(BaseHTTPRequestHandler):
    disable_nagle_algorithm = True      # or each answer in several writes waits 40 ms for an ACK
    protocol_version = "HTTP/1.1"
    timeout = STALLED
    server: "Server"

    def log_message(self, *args) -> None:
        pass

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        # After a refusal there may be a body that was not read.
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True
        if status != 200 and self.command == "POST":
            self._drain()

    def _drain(self, seconds: float = 1) -> None:
        """What is on its way after a refusal, read and thrown away for a moment: closing the connection with bytes to read
        resets it, and who is still sending would lose the answer."""
        until = time.monotonic() + seconds
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(seconds)
            while time.monotonic() < until and self.connection.recv(CHUNK):
                pass
        except OSError:
            pass

    def do_GET(self) -> None:
        missing = [t for t in TOOLS if not (watermark.folder() / watermark.FILES[t]).is_file()]
        if self.path == "/health":
            self._send(503 if missing else 200, {"status": "missing tools" if missing else "ok", "missing": missing})
        else:
            self._send(404, {"error": {"code": "not_found"}})

    def do_POST(self) -> None:
        if self.path != "/verify":
            return self._send(404, {"error": {"code": "not_found"}})
        started, size, kind, said = time.monotonic(), 0, "-", ""
        slots = self.server.slots
        if not slots.files.acquire(blocking=False):
            return self._send(503, {"error": {"code": "saturated"}})
        folder = None
        try:
            try:
                size = int(self.headers.get("Content-Length") or -1)
                if size < 1:
                    raise Refused("unreadable")
                if size > max_bytes():
                    raise Refused("too_large")
                folder = Path(tempfile.mkdtemp(prefix="check-", dir=os.environ.get("WORK_DIR") or None))
                path = folder / "file"
                self._receive(path, size)
                if not slots.checks.acquire(timeout=WAIT):
                    raise Refused("saturated")
                try:
                    result = verify(path)
                finally:
                    slots.checks.release()
                kind, said = result["type"], f"{result['outcome']} watermark={result['watermark']}"
                shutil.rmtree(folder, ignore_errors=True)
                self._send(200, result)
            except Refused as e:
                said = e.code
                self._send(STATUS[e.code], {"error": {"code": e.code}})
            except OSError as e:
                # Who sent it left, or the memory for the files is full: nobody to answer, or not now.
                said = type(e).__name__
                self.close_connection = True
        finally:
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
            slots.files.release()
            log.info("%s %d bytes %s in %.1f s", kind, size, said, time.monotonic() - started)

    def _receive(self, path: Path, size: int) -> None:
        left = size
        with path.open("wb") as out:
            while left:
                chunk = self.rfile.read1(min(CHUNK, left))
                if not chunk:
                    raise ConnectionError("the file did not arrive whole")
                out.write(chunk)
                left -= len(chunk)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address=("0.0.0.0", PORT)):
        super().__init__(address, Handler)
        self.slots = Slots(simultaneous())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    # What it cannot work without fails at its start, not at the first file.
    lists = reader_settings()["trust"]["anchors"]
    log.info("content-verify: trust %s, %d retired certificates", ", ".join(a["trust_uri"] for a in lists), len(retired()))
    server = Server()
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
    server.serve_forever()


if __name__ == "__main__":
    main()
