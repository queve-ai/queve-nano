"""Several stores at once (queve_common.repositories; docs/design/software-architecture.md, 2.19): their configuration, the reach of a
client, that one that does not answer is Unavailable and never «it is not there»; and that what is read of them is what was
written (objects.Digests and Checked)."""

from __future__ import annotations

import hashlib
import io
import random
import stat

import pytest

from queve_common import objects, repositories
from queve_common.objects import BLOCK
from queve_common.repositories import Invalid

KEYS = "cpd:ACCESSCPD:SECRETCPD"
SIZES = [0, 1, BLOCK - 1, BLOCK, BLOCK + 1, 2 * BLOCK, 3 * BLOCK + 5]


def content_of(size: int) -> bytes:
    return random.Random(size).randbytes(size)


def varied(content: bytes, seed: int):
    """It by pieces of every size: of a byte, of what is left of a block, of more than one."""
    dice, at = random.Random(f"{len(content)}/{seed}"), 0
    while at < len(content):
        step = dice.choice([1, 700, BLOCK - at % BLOCK, BLOCK, BLOCK + 1, dice.randrange(1, 3 * BLOCK)])
        yield content[at:at + step]
        at += step


class Slow(io.BytesIO):
    """A stream that gives less than it is asked, as that of S3."""

    def read(self, n=-1):
        return super().read(n if n < 0 else min(n, 77_777))


# -- What was written, and nothing else

@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("size", SIZES)
def test_the_digests_are_the_same_whatever_the_pieces(tmp_path, size, seed):
    content = content_of(size)
    bucket = objects.connect(str(tmp_path)).bucket("b")
    out = objects.Digested(bucket.writer("o"))
    for piece in varied(content, seed):
        out.write(piece)
    assert out.close() == size and bucket.get("o") == content
    found = out.digests.done()
    assert found == objects.digests_of(io.BytesIO(content)) == objects.digests_of(tmp_path / "b" / "o")
    assert objects.digested_size(found) == size and len(found) == 8 + 32 * max(1, -(-size // BLOCK))
    assert found[8:40] == hashlib.sha256(content[:BLOCK]).digest()


@pytest.mark.parametrize("size", SIZES)
def test_a_checked_object_is_read_whole_and_by_ranges(tmp_path, size):
    content = content_of(size)
    bucket = objects.connect(str(tmp_path)).bucket("b")
    bucket.put("o", content)
    checked = objects.Checked(bucket, objects.digests_of(io.BytesIO(content)))
    assert checked.get("o") == content and checked.size("o") == size
    with checked.open("o") as f:
        assert b"".join(iter(lambda: f.read(300_001), b"")) == content
    edges = [0, 1, BLOCK - 1, BLOCK, BLOCK + 1, 2 * BLOCK, size - 1, size, size + 5]
    for start in edges:
        for end in edges:
            if 0 <= start <= end:
                with checked.open("o", start, end) as f:
                    assert f.read() == content[start:end + 1], (start, end)
    with pytest.raises(objects.NotFound):
        checked.open("other")
    assert checked.size("other") is None


@pytest.mark.parametrize("what", ["first", "middle", "last", "longer", "shorter", "empty"])
def test_what_was_changed_is_not_given_nor_what_is_beside_it_in_its_block(tmp_path, what):
    content = bytearray(content_of(3 * BLOCK + 5))
    bucket, told = objects.connect(str(tmp_path)).bucket("b"), []
    checked = objects.Checked(bucket, objects.digests_of(io.BytesIO(content)), told.append)
    at = {"first": 0, "middle": BLOCK + 7, "last": 3 * BLOCK + 4}.get(what)
    if at is not None:
        content[at] ^= 1
    changed = {"longer": bytes(content) + b"x", "shorter": bytes(content[:-1]), "empty": b""}.get(what, bytes(content))
    bucket.put("o", changed)
    if what == "longer":                                # what is after the object is not given
        assert checked.get("o") == bytes(content)
        with pytest.raises(objects.Changed):
            checked.size("o")
        return
    with pytest.raises(objects.Changed):
        checked.get("o")
    assert told == ["o"] and issubclass(objects.Changed, objects.NotFound)
    if at is None:
        with pytest.raises(objects.Changed):
            checked.size("o")
        return
    n = at // BLOCK
    with pytest.raises(objects.Changed), checked.open("o", n * BLOCK, n * BLOCK) as f:
        f.read()
    other = 2 * BLOCK if n != 2 else 0                  # the blocks that were not touched are read
    with checked.open("o", other, other + 9) as f:
        assert f.read() == bytes(content[other:other + 10])


@pytest.mark.parametrize("wrong", [b"", b"x", b"\0" * 8, b"\0" * 39, b"\0" * 41, b"\0" * 72, b"\xff" * 8 + b"\0" * 32])
def test_what_is_not_the_digests_of_an_object(wrong):
    with pytest.raises(ValueError):
        objects.digested_size(wrong)


def test_a_store_that_gives_less_than_it_is_asked():
    content = content_of(2 * BLOCK + 9)

    class Bucket(objects.Bucket):
        name = "b"

        def open(self, key, start=None, end=None):
            return Slow(content[start:end + 1])

        def size(self, key):
            return len(content)

    assert objects.Checked(Bucket(), objects.digests_of(Slow(content))).get("o") == content


# -- Their configuration

def test_the_repositories_and_the_reach():
    found = repositories.parse("cpd=https://s3.cpd.example:8443/queve?region=cpd&signing=https://s3.example, nfs=/repositories/nfs/", KEYS)
    cpd, nfs = found["cpd"], found["nfs"]
    assert (cpd.kind, cpd.url, cpd.bucket, cpd.region, cpd.signing_url) == (
        "s3", "https://s3.cpd.example:8443", "queve", "cpd", "https://s3.example")
    assert (nfs.kind, nfs.folder) == ("folder", "/repositories/nfs") and list(found) == ["cpd", "nfs"]
    assert repositories.parse("") == {}
    reach = repositories.parse_reach("nfs=mount:/mnt/nfs cpd=credential:https://s3.cpd.example/queve, cpd=signed,queve=signed", KEYS)
    assert [str(w) for w in reach] == ["nfs=mount", "cpd=credential", "cpd=signed", "queve=signed"]
    assert reach[0].repository.folder == "/mnt/nfs" and reach[1].repository.access_key == "ACCESSCPD"
    assert repositories.said_reach(["nfs=mount", "queve=signed", "nfs=mount"]) == [("nfs", "mount"), ("queve", "signed")]


@pytest.mark.parametrize("text", ["cpd", "cpd=", "CPD=/x", "queve=/x", "a=/x a=/y", "cpd=https://s3.example", "cpd=https://s3.example/a/b",
                                  "cpd=https://SECRETCPD:x@s3.example/b", "cpd=ftp://s3.example/b", "other=https://s3.example/b",
                                  "cpd=https://s3.example/b?key=SECRETCPD"])
def test_what_is_not_a_repository_is_refused_without_its_keys(text):
    with pytest.raises(Invalid) as e:
        repositories.parse(text, KEYS)
    assert "SECRETCPD" not in str(e.value)


@pytest.mark.parametrize("text", ["nfs=/mnt", "nfs=mount", "nfs=mount:mnt", "cpd=credential", "cpd=credential:/mnt", "queve=mount:/mnt",
                                  "queve=credential:https://s3.example/b", "queve=signed queve=signed", "cpd=signed:x", "cpd=other"])
def test_what_is_not_a_reach_is_refused(text):
    with pytest.raises(Invalid):
        repositories.parse_reach(text, KEYS)


def test_the_keys_are_never_said():
    for wrong in ("cpd:SECRETCPD", "cpd:ACCESSCPD:SECRETCPD:x", "SECRETCPD"):
        with pytest.raises(Invalid) as e:
            repositories.parse("", wrong)
        assert "SECRETCPD" not in str(e.value)
    found = repositories.parse("cpd=https://s3.example/b", KEYS)["cpd"]
    [way] = repositories.parse_reach("cpd=credential:https://s3.example/b", KEYS)
    assert "CPD" not in repr(found) + repr(way) + str(way) + found.where


@pytest.mark.parametrize("wrong", [None, "nfs=mount", [1], ["nfs"], ["nfs=other"], ["../x=mount"], ["a=mount"] * 21])
def test_what_a_client_may_not_announce(wrong):
    with pytest.raises(Invalid):
        repositories.said_reach(wrong)


# -- One that does not answer

@pytest.fixture(scope="module")
def s3_url():
    moto_server = pytest.importorskip("moto.server")
    server = moto_server.ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    yield f"http://{host}:{port}"
    server.stop()


@pytest.fixture(params=["folder", "s3"])
def repository(request, tmp_path):
    if request.param == "folder":
        folder = tmp_path / "nfs"
        folder.mkdir()
        repositories.mark_folder(folder, "nfs")
        return repositories.parse(f"nfs={folder}")["nfs"]
    name = f"cpd-{tmp_path.name[-6:].replace('_', '')}"
    found = repositories.parse(f"cpd={request.getfixturevalue('s3_url')}/{name}", KEYS)["cpd"]
    found.store().ensure_bucket(name)
    return found


def guarded(repository, name="jobs", failed=None):
    return repositories.Guarded(repository, repository.store(1), name, (failed if failed is not None else []).append)


def test_a_repository_keeps_each_bucket_of_queve_under_its_name(repository, tmp_path):
    jobs, files = guarded(repository), guarded(repository, "documents")
    assert jobs.put("jobs/1/a", b"one") == 3 and files.put("jobs/1/a", b"other") == 5
    with jobs.writer("jobs/1/b") as out:
        out.write(b"two")
    assert jobs.copy("jobs/1/a", "jobs/1/c") == 3 and jobs.get("jobs/1/c") == b"one"
    assert [e.key for e in jobs.list("jobs/1")] == ["jobs/1/a", "jobs/1/b", "jobs/1/c"]
    with jobs.open("jobs/1/a", 1, 1) as f:
        assert f.read() == b"n"
    assert jobs.size("no") is None
    with pytest.raises(objects.NotFound):
        jobs.open("no")
    assert jobs.delete_prefix("jobs/1") == 3 and files.get("jobs/1/a") == b"other"
    whole = objects.FolderStore(repository.folder).bucket("documents") if repository.folder else repository.store().bucket(repository.bucket)
    assert whole.get("jobs/1/a" if repository.folder else "documents/jobs/1/a") == b"other"
    assert repositories.probe(repository, repository.store(1)) == ""
    signed = jobs.presign_put("jobs/1/a", 60, outside=True)
    assert signed is None if repository.folder else "X-Amz-Signature" in signed


def test_one_that_does_not_answer_is_not_one_without_the_object(repository, tmp_path):
    gone, failed = repository, []
    if repository.folder:
        (tmp_path / "nfs" / repositories.MARKER).unlink()               # it is no longer mounted: an empty folder
    else:
        gone = repositories.parse(f"cpd=http://127.0.0.1:9/{repository.bucket}", KEYS)["cpd"]
    bucket = guarded(gone, failed=failed)
    for ask in (lambda: bucket.size("a"), lambda: bucket.get("a"), lambda: bucket.put("a", b"x"), lambda: bucket.delete("a"),
                lambda: bucket.delete_prefix("a"), lambda: list(bucket.list("a"))):
        with pytest.raises(objects.Unavailable) as e:
            ask()
        assert "SECRETCPD" not in str(e.value) and "ACCESSCPD" not in str(e.value)
    assert len(failed) == 6 and repositories.probe(gone, gone.store(1))
    if repository.folder:
        assert [p.name for p in (tmp_path / "nfs").iterdir()] == []      # nothing was written in what is not it


def test_a_folder_of_another_repository_is_not_it(tmp_path):
    repositories.mark_folder(tmp_path, "other")
    assert not repositories.is_folder_of(tmp_path, "nfs") and repositories.is_folder_of(tmp_path, "other")
    with pytest.raises(objects.Unavailable):
        guarded(repositories.parse(f"nfs={tmp_path}")["nfs"]).put("a", b"x")


def test_what_is_in_a_shared_folder_is_of_its_group_too(tmp_path):
    repositories.mark_folder(tmp_path, "nfs")
    bucket = guarded(repositories.parse(f"nfs={tmp_path}")["nfs"])
    bucket.put("jobs/1/a", b"x")
    with bucket.writer("jobs/2/b") as out:
        out.write(b"x")
    for folder in ("jobs", "jobs/jobs", "jobs/jobs/1", "jobs/jobs/2"):
        assert stat.S_IMODE((tmp_path / folder).stat().st_mode) == 0o2770, folder
    for file in ("jobs/jobs/1/a", "jobs/jobs/2/b"):
        assert stat.S_IMODE((tmp_path / file).stat().st_mode) == 0o660, file
