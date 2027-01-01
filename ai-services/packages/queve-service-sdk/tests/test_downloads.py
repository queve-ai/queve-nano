"""files.download (docs/design/software-architecture.md, 2.20): a file straight from the store with its signed URL and its key, checked,
or from queve if that way is not there or does not give what it should. The store, a real server of HTTP; queve, a transport
of httpx."""

import base64
import hashlib
import http.server
import io
import json
import logging
import os
import threading
import traceback

import httpx
import pytest

from queve_common import objects, sealing
from queve_service import Refused, Unavailable, files

URL, KEY, FILE = "https://queve.example", "sk-the-key-of-api", "file-1"
DATA = os.urandom(3 * 1024 * 1024 + 77)
SECRET = "X-Amz-Signature=0123456789abcdef"


class _Memory(objects.Writer):
    def __init__(self):
        self.data = bytearray()

    def write(self, data):
        self.data += data

    def close(self):
        return len(self.data)


def sealed(data: bytes) -> tuple[bytes, str]:
    out = _Memory()
    key = sealing.key_for(7, b"k" * 32, b"one")
    with sealing.Sealer.with_key(out, key) as f:
        f.write(data)
    return bytes(out.data), key.as_text()


@pytest.fixture
def store():
    """What is served in /object, with ranges; and what each request brought."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            server.asked.append(dict(self.headers))
            if server.answers:
                self.send_response(server.answers)
                self.send_header("Location", "/elsewhere?" + SECRET)
                self.end_headers()
                return
            start, _, end = self.headers["Range"].removeprefix("bytes=").partition("-")
            body = server.data[int(start):int(end) + 1]
            self.send_response(206)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.asked, server.answers, server.data = [], 0, b""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


class Queve(httpx.MockTransport):
    """queve, with where the file is and the file itself."""

    def __init__(self, location=None, status: int = 200, content: bytes = DATA):
        super().__init__(self.answer)
        self.location, self.status, self.content, self.paths = location, status, content, []

    def answer(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        self.paths.append(request.url.path)
        if request.url.path == f"/api/queve/v1/files/{FILE}/location":
            return httpx.Response(self.status, json=self.location or {"error": {"message": "no", "code": "direct_access_required"}})
        assert request.url.path == f"/api/openai/v1/files/{FILE}/content"
        asked = request.headers.get("Range", "")
        if not asked:
            return httpx.Response(200, content=self.content)
        start, _, end = asked.removeprefix("bytes=").partition("-")
        found = self.content[int(start):int(end) + 1 if end else None]
        return httpx.Response(206, content=found) if found else httpx.Response(416, json={"error": {"message": "fuera", "code": "invalid_range"}})


def location(store, data: bytes = DATA, **changed) -> dict:
    kept, key = sealed(data)
    store.data = kept
    return {"id": FILE, "url": f"http://127.0.0.1:{store.server_port}/object?{SECRET}", "expires_at": 0, "format": "queve-sealed-1", "key": key,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "digests": None, **changed}


def get(queve, target, **more):
    return files.download(URL, KEY, FILE, target, transport=queve, **more)


@pytest.mark.parametrize("data", [DATA, b"", b"x", os.urandom(sealing.PIECE), os.urandom(2 * sealing.PIECE)], ids=len)
def test_straight_from_the_store_decrypted_here(store, tmp_path, data):
    queve = Queve(location(store, data))
    assert get(queve, tmp_path / "a").read_bytes() == data
    assert queve.paths == [f"/api/queve/v1/files/{FILE}/location"]
    assert all("Authorization" not in asked for asked in store.asked), "the key of API is not for the store"
    assert [p.name for p in tmp_path.iterdir()] == ["a"]


@pytest.mark.parametrize("start, end", [(0, 0), (10, 19), (65_530, 65_545), (3_000_000, None), (None, 99), (3_145_800, 9_999_999)])
def test_a_range(store, tmp_path, start, end):
    queve = Queve(location(store))
    found = get(queve, tmp_path / "a", start=start, end=end).read_bytes()
    assert found == DATA[start or 0:None if end is None else end + 1] and len(queve.paths) == 1
    assert sum(1 for _ in store.asked) == 2


def test_by_queve_without_direct_access(tmp_path):
    for status in (403, 409, 500):
        queve = Queve(status=status)
        assert get(queve, tmp_path / "a").read_bytes() == DATA and len(queve.paths) == 2
        assert get(queve, tmp_path / "b", start=5, end=9).read_bytes() == DATA[5:10]


def test_what_does_not_exist_is_said(tmp_path):
    (tmp_path / "a").write_bytes(b"what was there")
    queve = Queve({"error": {"message": "No existe", "code": "not_found"}}, status=404)
    with pytest.raises(Refused) as e:
        get(queve, tmp_path / "a")
    assert (e.value.status, e.value.code, len(queve.paths)) == (404, "not_found", 1)
    assert (tmp_path / "a").read_bytes() == b"what was there" and len(list(tmp_path.iterdir())) == 1
    with pytest.raises(Refused) as e:
        get(Queve(status=403), tmp_path / "a", start=10**9)
    assert e.value.status == 416

    def down(request):
        raise httpx.ConnectError("https://queve.example/?" + SECRET)
    with pytest.raises(Unavailable) as e:
        get(httpx.MockTransport(down), tmp_path / "a")
    assert SECRET not in "".join(traceback.format_exception(e.value))


@pytest.mark.parametrize("wrong", ["changed", "cut", "other", "sha256", "key", "size", "format", "url", "404", "302", "digests"])
def test_what_is_not_the_file_is_not_written_and_comes_from_queve(store, tmp_path, wrong, caplog):
    """And neither its address nor its key are written anywhere."""
    found = location(store)
    good = store.data
    if wrong == "changed":
        store.data = good[:1_000_000] + bytes([good[1_000_000] ^ 1]) + good[1_000_001:]
    elif wrong == "cut":
        store.data = good[:2_000_000]
    elif wrong == "other":
        store.data = sealing.key_for(7, b"k" * 32, b"two").header + good[28:]
    elif wrong in ("404", "302"):
        store.answers = int(wrong)
    elif wrong == "digests":        # of another object that opens with its key
        found["digests"] = base64.b64encode(objects.digests_of(io.BytesIO(good[:-1] + b"x"))).decode()
    else:
        found[wrong] = {"sha256": "0" * 64, "key": "eA==", "size": 1, "format": "other", "url": "file:///etc/passwd"}[wrong]
        if wrong == "size":
            found["bytes"] = len(DATA) - 1
    queve = Queve(found)
    with caplog.at_level(logging.DEBUG):
        assert get(queve, tmp_path / "a").read_bytes() == DATA
    assert queve.paths[-1].endswith("/content") and [p.name for p in tmp_path.iterdir()] == ["a"]
    assert len(store.asked) <= 2 and "from queve" in caplog.text
    assert SECRET not in caplog.text and json.dumps(found["key"]) not in caplog.text and KEY not in caplog.text


def test_an_address_that_is_not_of_the_web_is_not_opened(store, tmp_path, monkeypatch):
    import urllib.request

    opened = []
    monkeypatch.setattr(urllib.request.FileHandler, "file_open", lambda self, request: opened.append(request))
    assert get(Queve(location(store, url="file:///etc/passwd")), tmp_path / "a").read_bytes() == DATA and not opened


def test_with_its_digests(store, tmp_path):
    found = location(store)
    found["digests"] = base64.b64encode(objects.digests_of(io.BytesIO(store.data))).decode()
    queve = Queve(found)
    assert get(queve, tmp_path / "a").read_bytes() == DATA and len(queve.paths) == 1


def test_good_and_bad_without_a_word_of_its_address(store, tmp_path, caplog):
    with caplog.at_level(logging.DEBUG):
        get(Queve(location(store)), tmp_path / "a")
    assert "X-Amz" not in caplog.text
