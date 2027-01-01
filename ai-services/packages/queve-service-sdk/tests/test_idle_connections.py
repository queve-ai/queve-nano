"""Who closes first a connection kept open without use between a service and queve (portal-internal, the portal): the
SDK (connection.py, IDLE_SECONDS), before gunicorn (its keepalive, 2 s: portal/config/gunicorn.py). With the 5 s of
httpx, a request sent on a connection that gunicorn had just closed was lost («Server disconnected without sending a
response»): the hook project.deleting of the chat, which asks queve for the identities of the project, answered 500 and
the deletion of the project waited for the next try (prune_test_projects in cpu, 20/12/2026). The server here makes
the moment certain, as worker/tests/test_idle_connections.py does: a request that arrives on a connection that was its
keepalive without use is closed without an answer. docs/design/addresses.md, 10."""

from __future__ import annotations

import socket
import threading
import time

import pytest

from queve_service import Connection

KEEPALIVE = 2.0     # gunicorn's (portal/config/gunicorn.py)


class Gunicorn:
    """A server on the loopback that keeps a connection open, and closes without an answer the request that arrives
    after KEEPALIVE seconds without use."""

    def __init__(self):
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}"
        self.lost = 0
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn: socket.socket):
        last, data = time.monotonic(), b""
        with conn:
            while True:
                while b"\r\n\r\n" not in data:
                    chunk = conn.recv(65536)
                    if not chunk:
                        return
                    data += chunk
                head, _, data = data.partition(b"\r\n\r\n")
                length = next((int(line.split(b":")[1]) for line in head.split(b"\r\n")
                               if line.lower().startswith(b"content-length:")), 0)
                while len(data) < length:
                    data += conn.recv(65536)
                data = data[length:]
                if time.monotonic() - last >= KEEPALIVE:
                    self.lost += 1
                    return
                body = b'{"identities": []}'
                conn.sendall(b"HTTP/1.1 200 OK\r\nConnection: keep-alive\r\nContent-Type: application/json\r\n"
                             b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
                last = time.monotonic()

    def close(self):
        self.sock.close()


@pytest.fixture
def server():
    s = Gunicorn()
    yield s
    s.close()


def test_a_call_after_the_keepalive_of_gunicorn_goes_on_a_new_connection(server):
    conn = Connection(server.url, server.url, "credential", "chat", platform_key="")
    try:
        assert conn.call("GET", "identities").json() == {"identities": []}
        time.sleep(KEEPALIVE)
        assert conn.call("GET", "identities").json() == {"identities": []}
    finally:
        conn.close()
    assert server.lost == 0
