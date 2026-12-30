"""The entry, alone, with a gateway that closes connections as when it is replaced."""

import re
import socket
import struct
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest

from .conftest import ROOT

NAME = "nano-entry-test"
CADDY = ROOT / "editions/models-api/caddy/Caddyfile"
COMPOSE = (ROOT / "editions/models-api/compose.yaml").read_text(encoding="utf-8")
ANSWER = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"


class Leaving:
    """It cuts the first connections, after reading the request, and then answers."""

    def __init__(self, cuts: int) -> None:
        self.cuts, self.received = cuts, 0
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self) -> None:
        while True:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return
            with connection:
                connection.recv(65536)
                self.received += 1
                if self.received <= self.cuts:
                    # A reset, and not a normal end.
                    linger = struct.pack("ii", 1, 0)
                    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
                else:
                    connection.sendall(ANSWER)


@pytest.fixture
def entry(tmp_path: Path) -> Iterator[tuple[str, Leaving]]:
    """Only the part of the real file that reaches the gateway."""
    gateway = Leaving(cuts=2)
    found = re.search(r"(?ms)^\(gateway\) \{.*?^\}", CADDY.read_text(encoding="utf-8"))
    image = re.search(r"image: (caddy:\S+)", COMPOSE)
    assert found
    assert image
    snippet = found[0].replace("litellm:4000", f"127.0.0.1:{gateway.port}")
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    text = f"{{\n\tadmin off\n}}\n{snippet}\nhttp://127.0.0.1:{port} {{\n\timport gateway\n}}\n"
    (tmp_path / "Caddyfile").write_text(text, encoding="utf-8")
    volume = f"{tmp_path}/Caddyfile:/etc/caddy/Caddyfile:ro"
    command = ["docker", "run", "--detach", "--rm", "--name", NAME, "--network", "host"]
    subprocess.run([*command, "--volume", volume, image[1]], check=True, capture_output=True)
    try:
        deadline = time.monotonic() + 20
        while True:
            with socket.socket() as probe:
                if not probe.connect_ex(("127.0.0.1", port)):
                    break
            assert time.monotonic() < deadline
            time.sleep(0.2)
        yield f"http://127.0.0.1:{port}", gateway
    finally:
        subprocess.run(["docker", "rm", "--force", NAME], check=True, capture_output=True)  # noqa: S607
        gateway.server.close()


def test_a_question_is_repeated(entry: tuple[str, Leaving]) -> None:
    address, gateway = entry
    assert httpx2.get(f"{address}/v1/models", timeout=20).status_code == 200
    assert gateway.received == 3


def test_what_costs_is_never_repeated(entry: tuple[str, Leaving]) -> None:
    """The engine may have started: the user would pay for it twice."""
    address, gateway = entry
    answer = httpx2.post(f"{address}/v1/chat/completions", json={"model": "a"}, timeout=20)
    assert answer.status_code == 502
    assert gateway.received == 1
