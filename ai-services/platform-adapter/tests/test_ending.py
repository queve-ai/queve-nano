"""The end of the process of the container (services_container/server.py)."""

import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

SLOW = """
import time
def application(environ, start_response):
    time.sleep(2 if environ["PATH_INFO"] == "/slow" else 0)
    start_response("200 OK", [("Content-Length", "2")])
    return [b"ok"]
"""


@pytest.fixture
def process(tmp_path):
    (tmp_path / "slow.py").write_text(SLOW)
    log = tmp_path / "log"
    container = str(Path(__file__).resolve().parents[1] / "container")
    with log.open("wb") as out:
        found = subprocess.Popen([sys.executable, "-m", "gunicorn", "slow:application", "--bind", "127.0.0.1:0", "--no-control-socket", "--worker-class",
                                  "services_container.server.Worker", "--threads", "4", "--graceful-timeout", "20", "--keep-alive", "150",
                                  "--pythonpath", container], cwd=tmp_path, stdout=out, stderr=subprocess.STDOUT)
    for _ in range(100):
        if "Booting worker" in log.read_text():
            break
        time.sleep(0.1)
    host, port = log.read_text().split("Listening at: http://")[1].split()[0].split(":")
    time.sleep(0.5)
    yield found, (host, int(port))
    found.kill()
    found.wait()


def ask(address, path):
    connection = socket.create_connection(address, timeout=10)
    connection.sendall(f"GET {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    return connection


def answer(connection) -> bytes:
    """The headers and the body may come apart."""
    found = b""
    while not found.endswith(b"ok") and (more := connection.recv(1000)):
        found += more
    return found


def test_an_idle_connection_does_not_hold_it(process):
    running, address = process
    idle = ask(address, "/")
    assert answer(idle).endswith(b"ok")
    began = time.monotonic()
    running.send_signal(signal.SIGTERM)
    assert running.wait(15) == 0 and time.monotonic() - began < 5


def test_what_is_being_answered_is_waited_for(process):
    running, address = process
    answers = []
    asking = threading.Thread(target=lambda: answers.append(answer(ask(address, "/slow"))))
    asking.start()
    time.sleep(0.5)
    running.send_signal(signal.SIGTERM)
    asking.join(10)
    assert answers and answers[0].endswith(b"ok") and running.wait(10) == 0
