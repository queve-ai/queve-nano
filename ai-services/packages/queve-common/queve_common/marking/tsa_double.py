"""A time-stamping authority of tests (RFC 3161), with `openssl ts`: that of the environments cpu and sim (tsa-double in
their Compose files), so that every signature has its stamp there without Internet, and that of the unit tests, which make
it fail (`way`). Its chain, that of scripts/content-signing.sh test-ca or make(). Never in production: anyone who has its
key may date what they want.

    python -m queve_common.marking tsa-double   on port 8000, with TEST_TSA_CHAIN and TEST_TSA_KEY, PEM in base64"""

from __future__ import annotations

import base64
import logging
import os
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

log = logging.getLogger("queve.tsa_double")
MAX_QUERY = 4096
CONFIG = """[tsa]
default_tsa = queve
[queve]
serial = {folder}/serial
crypto_device = builtin
signer_cert = {folder}/chain.pem
certs = {folder}/chain.pem
signer_key = {folder}/key.pem
signer_digest = sha256
default_policy = 1.2.3.4.1
digests = sha256, sha384, sha512
ordering = yes
tsa_name = no
ess_cert_id_chain = no
"""


def make(folder: Path, **chain) -> Path:
    """A chain of a time-stamping authority in `folder`: root.pem, chain.pem and key.pem (certs.make_test_chain)."""
    from cryptography.x509.oid import ExtendedKeyUsageOID

    from . import certs

    return certs.make_test_chain(folder, **{"organization": "Una TSA", "eku": [ExtendedKeyUsageOID.TIME_STAMPING], **chain})


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], folder: Path):
        super().__init__(address, Handler)
        self.folder = Path(folder)
        self.way = "ok"                 # the tests: how it fails (Handler.do_POST)
        self.asked: list[bytes] = []    # the tests: the last requests that came
        self.last = b""                 # and the last answer
        self.turn = threading.Lock()
        (self.folder / "ts.cnf").write_text(CONFIG.format(folder=self.folder))
        (self.folder / "serial").write_text("01\n")

    def reply(self, query: bytes) -> bytes:
        with self.turn, tempfile.NamedTemporaryFile(dir=self.folder) as file:      # openssl keeps the serial in a file
            file.write(query)
            file.flush()
            self.last = subprocess.run(["openssl", "ts", "-reply", "-config", str(self.folder / "ts.cnf"), "-queryfile",
                                        file.name], capture_output=True, check=True).stdout
        return self.last


class Handler(BaseHTTPRequestHandler):
    disable_nagle_algorithm = True      # or each answer in several writes waits 40 ms for an ACK
    protocol_version = "HTTP/1.1"
    timeout = 60
    server: Server

    def do_POST(self) -> None:
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_QUERY:
            return self._send(400, b"")
        query, way = self.rfile.read(size), self.server.way
        self.server.asked = [*self.server.asked[-99:], query]
        if way == "hang":               # it takes the request and never answers
            time.sleep(60)
            self.close_connection = True
        elif way == "drips":            # it answers so slowly that it never ends
            self.send_response(200)
            self.send_header("Content-Length", "5000")
            self.end_headers()
            try:
                for _ in range(200):
                    self.wfile.write(b"0")
                    time.sleep(0.2)
            except OSError:
                self.close_connection = True
        elif way == "error":
            self._send(500, b"")
        elif way == "redirect":
            self._send(302, b"", ("Location", f"http://127.0.0.1:{self.server.server_port}/other"))
        elif way == "garbage":
            self._send(200, b"<html>hello</html>")
        elif way == "replay":           # the stamp of another request: another nonce
            self._send(200, self.server.last)
        elif way == "other-hash":       # a right stamp, with its nonce, of something else
            at = query.index(b"\x04\x20") + 2
            self._send(200, self.server.reply(query[:at] + bytes([query[at] ^ 0xFF]) + query[at + 1:]))
        else:
            self._send(200, self.server.reply(query))

    def do_GET(self) -> None:           # the health check
        self._send(200 if self.path == "/health" else 404, b"")

    def _send(self, status: int, body: bytes, *headers: tuple[str, str]) -> None:
        self.send_response(status)
        for name, value in (("Content-Type", "application/timestamp-reply"), *headers):
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        # In one write with its headers: apart, the second one waits 40 ms for the ACK of the first.
        self._headers_buffer += [b"\r\n", body]
        self.flush_headers()

    def log_message(self, *args) -> None:
        pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    folder = Path(tempfile.mkdtemp())
    for file, name in (("chain.pem", "TEST_TSA_CHAIN"), ("key.pem", "TEST_TSA_KEY")):
        (folder / file).write_bytes(base64.b64decode(os.environ[name]))
    log.info("time-stamping authority of tests, without any value outside this deployment")
    Server(("0.0.0.0", 8000), folder).serve_forever()
