"""The reach of a process of services in another machine (queve_service.reach; docs/design/software-architecture.md, 2.19): a file of
queve read straight from its repository, by the first way that works, checked and decrypted here; and from queve what no way gives,
also in the middle. The S3 with a credential, with that of queve: portal/jobs/tests/test_jobs_service_location.py."""

import base64
import io
import logging
import os
import tracemalloc

import httpx
import pytest

from queve_common import objects, repositories, sealing
from queve_common.objects import NotFound
from queve_service import Refused, Unavailable
from queve_service.connection import Connection
from queve_service.files import QueveFile
from queve_service.reach import REST_SECONDS, Reach

from test_downloads import DATA, SECRET, sealed, store  # noqa: F401  (a fixture)

FILE, KEY = "file-1", "jobs/files/file-1"
MB = 1024 * 1024


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Queve(httpx.MockTransport):
    """portal-internal: where the file is, by the reach that it is told, and its content."""

    def __init__(self, ways=(), data: bytes = DATA, **changed):
        super().__init__(self.answer)
        self.kept, self.key = sealed(data)
        self.data, self.ways, self.changed = data, list(ways), changed
        self.asked, self.status = [], 200

    def answer(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Queve-Service-Token"] == "the process" and request.headers["X-Queve-Service"] == "hello"
        what = request.url.path.removeprefix(f"/internal/v1/files/{FILE}/")
        self.asked.append(what if what == "content" else request.url.params["reach"])
        if what == "content":
            asked = request.headers.get("Range", "")
            if not asked:
                return httpx.Response(200, content=self.data)
            start, _, end = asked.removeprefix("bytes=").partition("-")
            found = self.data[int(start):int(end) + 1 if end else None]
            return httpx.Response(206, content=found) if found else httpx.Response(416, json={"error": {"message": "fuera", "code": "invalid_range"}})
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "no", "code": "not_reachable"}})
        said = request.url.params["reach"].split(",")
        return httpx.Response(200, json={
            "id": FILE, "ways": [w for w in self.ways if f"{w['repository']}={w['how']}" in said], "expires_at": 0, "format": "queve-sealed-1",
            "key": self.key, "bytes": len(self.data), "sha256": "", "digests": None, **self.changed})


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "nfs").mkdir()
    repositories.mark_folder(tmp_path / "nfs", "nfs")
    return tmp_path / "nfs"


MOUNT = {"repository": "nfs", "how": "mount", "key": KEY}


def put(folder, data: bytes) -> None:
    (folder / KEY).parent.mkdir(parents=True, exist_ok=True)
    (folder / KEY).write_bytes(data)


def by_url(store) -> dict:  # noqa: F811
    return {"repository": "queve", "how": "signed", "url": f"http://127.0.0.1:{store.server_port}/object?{SECRET}"}


def file_of(queve, folder=None, reach="", clock=None, **more) -> QueveFile:
    text = reach or f"nfs=mount:{folder}, queve=signed"
    conn = Connection("http://queve", "http://door", "the process", "hello", transport=queve, reach=Reach.from_text(text))
    conn.reach.clock = clock or Clock()
    return QueveFile(conn, FILE, "clase.wav", len(queve.data), **more)


@pytest.mark.parametrize("data", [DATA, b"x", b"", os.urandom(sealing.PIECE), os.urandom(2 * sealing.PIECE)], ids=len)
def test_straight_from_the_folder_that_it_has_mounted(folder, data):
    queve = Queve([MOUNT], data)
    put(folder, queve.kept)
    file = file_of(queve, folder)
    assert file.read() == data and queve.asked[0] == "nfs=mount,queve=signed"
    with file.local() as path:
        assert path.read_bytes() == data
    if data:
        assert "content" not in queve.asked


@pytest.mark.parametrize("start, end", [(0, 0), (10, 19), (65_530, 65_545), (3_000_000, None), (None, 99), (3_145_800, 9_999_999)])
def test_a_range(folder, start, end):
    queve = Queve([MOUNT])
    put(folder, queve.kept)
    with file_of(queve, folder).open(start, end) as f:
        first = f.read(3)
        assert first + f.read() == DATA[start or 0:None if end is None else end + 1] and f.read(5) == b""
    assert "content" not in queve.asked


def test_the_first_way_that_works_and_the_rest_wait(folder, store, caplog):  # noqa: F811
    """The folder is not mounted: by the signed URL; and it is not tried again for a while."""
    (folder / repositories.MARKER).unlink()
    queve, clock = Queve([MOUNT, by_url(store)]), Clock()
    store.data = queve.kept
    file = file_of(queve, folder, clock=clock)
    with caplog.at_level(logging.DEBUG):
        assert file.read() == DATA and file.read() == DATA
    assert queve.asked == ["nfs=mount,queve=signed", "queve=signed"]
    clock.now += REST_SECONDS + 1
    repositories.mark_folder(folder, "nfs")
    put(folder, queve.kept)
    before = len(store.asked)
    assert file.read() == DATA and len(store.asked) == before
    # Neither its address nor its key, whatever failed and whatever the level of the log.
    assert "by nfs=mount (Unavailable)" in caplog.text
    assert SECRET not in caplog.text and queve.key not in caplog.text and KEY not in caplog.text


@pytest.mark.parametrize("wrong", ["cut", "changed", "other", "missing"])
def test_what_is_not_the_file_is_not_given(folder, wrong, caplog):
    """In the middle too: what is read goes on where it was, from queve, and it is the file."""
    queve = Queve([MOUNT])
    kept = queve.kept
    queve.changed["digests"] = base64.b64encode(objects.digests_of(io.BytesIO(kept))).decode()
    if wrong != "missing":
        put(folder, {"cut": kept[:2_000_000], "changed": kept[:2_500_000] + bytes([kept[2_500_000] ^ 1]) + kept[2_500_001:],
                     "other": sealed(b"x" * len(DATA))[0]}[wrong])
    with file_of(queve, folder).open() as f:
        found = b"".join(iter(lambda: f.read(300_000), b""))
    assert found == DATA and queve.asked[-1] == "content" and len(queve.asked) == 2
    assert KEY not in caplog.text


def test_a_change_with_the_key_is_found_by_its_digests(folder):
    """Who writes in the folder and has the key makes another object that opens: it is not that of queve."""
    queve = Queve([MOUNT])
    out = io.BytesIO()

    class To(objects.Writer):
        def write(self, data):
            out.write(data)

        def close(self):
            return 0
    with sealing.Sealer.with_key(To(), sealing.ObjectKey.from_text(queve.key)) as f:
        f.write(b"y" * len(DATA))
    put(folder, out.getvalue())
    assert file_of(queve, folder).read() == b"y" * len(DATA)
    queve.changed["digests"] = base64.b64encode(objects.digests_of(io.BytesIO(queve.kept))).decode()
    assert file_of(queve, folder).read() == DATA


def test_a_signed_url_that_stops_working_in_the_middle(folder, store):  # noqa: F811
    queve = Queve([by_url(store)])
    store.data = queve.kept[:2_000_000]             # it is cut, and then it refuses
    with file_of(queve, folder).open(100, len(DATA) - 5) as f:
        first = f.read(1_000_000)
        store.answers = 403
        assert first + f.read() == DATA[100:len(DATA) - 4]
    assert queve.asked[-1] == "content"


def test_queve_decides(folder):
    """What it says that there is not, there is not; when it gives no way, or one that nobody understands, its content."""
    queve = Queve([MOUNT])
    put(folder, queve.kept)
    queve.status = 404
    with pytest.raises(NotFound):
        file_of(queve, folder).open()
    assert queve.asked == ["nfs=mount,queve=signed"]
    for status, changed in ((409, {}), (500, {}), (200, {"format": "another"}), (200, {"key": "x"}), (200, {"ways": []}), (200, {"bytes": None})):
        queve = Queve([MOUNT])
        queve.status, queve.changed = status, changed
        assert file_of(queve, folder).read() == DATA and queve.asked[-1] == "content", (status, changed)
    # A way that this process did not say is not taken: it has no folder for it.
    queve = Queve([])
    queve.changed["ways"] = [{"repository": "other", "how": "mount", "key": KEY}]
    assert file_of(queve, folder).read() == DATA
    # What is out of the file, and what is of a person, as always.
    with pytest.raises(Refused) as beyond:
        file_of(Queve([MOUNT]), folder).open(10**9)
    assert beyond.value.status == 416


def test_of_a_person_and_without_a_reach_nothing_is_asked(folder):
    queve = Queve([MOUNT])
    conn = Connection("http://queve", "http://door", "the process", "hello", transport=queve)
    assert conn.reach is None and QueveFile(conn, FILE).read() == DATA and queve.asked == ["content"]
    assert Reach.from_text("") is None

    def theirs(request):
        assert request.url.path == f"/api/openai/v1/files/{FILE}/content" and request.headers["Authorization"] == "Bearer t"
        return httpx.Response(200, content=b"of the person")
    conn = Connection("http://queve", "http://door", "the process", "hello", transport=httpx.MockTransport(theirs),
                      reach=Reach.from_text(f"nfs=mount:{folder}"))
    assert QueveFile(conn, FILE, api=conn.api("t")).read() == b"of the person"


def test_queve_that_does_not_answer_is_said(folder):
    def down(request):
        raise httpx.ConnectError("no")
    conn = Connection("http://queve", "http://door", "c", "hello", transport=httpx.MockTransport(down), reach=Reach.from_text(f"nfs=mount:{folder}"))
    with pytest.raises(Unavailable):
        QueveFile(conn, FILE).open()


def test_a_reach_that_is_wrong_does_not_say_its_keys():
    with pytest.raises(repositories.Invalid) as e:
        Reach.from_text("cpd=credential:https://s3.example", "cpd:access:the-secret")
    assert "the-secret" not in str(e.value)


def test_a_large_file_by_pieces(folder):
    """64 MB made as it is written; what is in memory, a piece."""
    size, block = 64 * MB, bytes(range(256)) * 4096
    key = sealing.key_for(7, b"k" * 32, b"one")
    (folder / KEY).parent.mkdir(parents=True)
    with sealing.Sealer.with_key(objects.FileWriter(folder / KEY), key) as f:
        for _ in range(size // len(block)):
            f.write(block)
    queve = Queve([MOUNT], b"", bytes=size, key=key.as_text())
    tracemalloc.start()
    try:
        with file_of(queve, folder).open() as f:
            total = 0
            while chunk := f.read(MB):
                assert chunk == block[:len(chunk)]
                total += len(chunk)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert total == size and "content" not in queve.asked and peak < 12 * MB, peak / MB


def test_what_a_service_gives_of_a_file_is_not_a_page(rf):
    """Whatever type it says: it is given at the address of queve."""
    queve = Queve()
    conn = Connection("http://queve", "http://door", "the process", "hello", transport=queve)
    answer = QueveFile(conn, FILE, "x.html", content_type="text/html").response(rf.get("/"), attachment=False)
    assert "sandbox" in answer["Content-Security-Policy"] and answer["X-Content-Type-Options"] == "nosniff"
