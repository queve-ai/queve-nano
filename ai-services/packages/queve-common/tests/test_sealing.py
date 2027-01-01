"""What arrives by pieces, encrypted as it comes (queve_common.sealing.Sealer): the format of `encrypt`, and the memory
that it takes with 1 GB (docs/design/software-architecture.md, 2.15). The format and its readers: portal/data/tests/test_sealing.py."""

from __future__ import annotations

import io
import os
import random
import tracemalloc

import pytest

pytest.importorskip("cryptography")
from queve_common import objects, sealing

KEY = bytes(range(32))
MB = 1024 * 1024


@pytest.mark.parametrize("step", [1000, sealing.PIECE, 200_000])
@pytest.mark.parametrize("size", [0, 1, sealing.PIECE - 1, sealing.PIECE, sealing.PIECE + 1, 3 * sealing.PIECE,
                                  3 * sealing.PIECE + 5])
def test_it_is_the_same_format_whatever_the_pieces_that_arrive(tmp_path, size, step, monkeypatch):
    monkeypatch.setattr(sealing.os, "urandom", lambda n: b"s" * n)
    content = bytes(i % 251 for i in range(size))
    whole = io.BytesIO()
    sealing.encrypt(io.BytesIO(content), whole, 7, KEY)
    bucket = objects.connect(str(tmp_path)).bucket("b")
    sealer = sealing.Sealer(bucket.writer("o"), 7, KEY)
    for i in range(0, size, step):
        sealer.write(content[i:i + step])
    assert sealer.close() == size and bucket.get("o") == whole.getvalue()
    assert sealing.SealedBucket(bucket, lambda key_id: KEY).get("o") == content


class Parts:
    """A client of S3 that keeps nothing of what it gets, but its size."""

    def __init__(self):
        self.size = 0

    def create_multipart_upload(self, **args):
        return {"UploadId": "u"}

    def upload_part(self, Body, **args):    # noqa: N803 - the name of S3
        self.size += len(Body)
        return {"ETag": "e"}

    def complete_multipart_upload(self, **args):
        return {}


def test_1_gb_takes_the_memory_of_a_part():
    client = Parts()
    errors = type("Errors", (), {"ClientError": KeyError, "BotoCoreError": KeyError})
    bucket = objects.S3Bucket(type("Store", (), {"client": client, "errors": errors})(), "b")
    chunk = b"x" * MB
    tracemalloc.start()
    try:
        sealer = sealing.Sealer(bucket.writer("o"), 7, KEY)
        for _ in range(1024):
            sealer.write(chunk)
        sealer.close()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert sealing.plain_size(client.size) == 1024 * MB
    assert peak < 4 * objects.UPLOAD_PART, f"{peak / MB:.0f} MB"


# -- The key of one object ------------------------------------------------------------------------------------------------

EXACT = [0, 1, sealing.PIECE - 1, sealing.PIECE, sealing.PIECE + 1, 2 * sealing.PIECE, 3 * sealing.PIECE + 5]


def varied(size: int, seed: int = 0) -> list[int]:
    """Sizes that add up to `size`, each one different: some of nothing, of a byte, of a piece, of more than one."""
    dice, found = random.Random(f"{size}/{seed}"), []
    while sum(found) < size:
        step = dice.choice([0, 1, 7, sealing.PIECE - 1, sealing.PIECE, sealing.PIECE + 1, dice.randrange(1, 200_000)])
        found.append(min(step, size - sum(found)))
    return found


def content_of(size: int) -> bytes:
    return random.Random(size).randbytes(size)


@pytest.fixture
def bucket(tmp_path):
    return objects.connect(str(tmp_path)).bucket("b")


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("size", EXACT)
def test_the_key_of_an_object_writes_and_reads_it_without_that_of_the_data(tmp_path, bucket, size, seed):
    """What a node does with the key that queve gives it, with pieces of any size; and queve reads it with that of the data."""
    content, key = content_of(size), sealing.key_for(7, KEY, b"part 1")
    given = sealing.ObjectKey.from_text(key.as_text())
    out, at = sealing.Sealer.with_key(bucket.writer("o"), given), 0
    for step in varied(size, seed):
        out.write(content[at:at + step])
        at += step
    assert out.close() == size
    path = tmp_path / "b" / "o"
    assert content == b"" or content[:32] not in path.read_bytes() or size < 32
    with sealing.open_file(path, given) as f:
        found = [f.read(step) for step in varied(size, seed + 10)]
        assert b"".join(found) + f.read() == content
    assert sealing.file_size(path) == size
    mine = sealing.SealedBucket(bucket, {7: KEY}.__getitem__)
    assert mine.get("o") == content and mine.check("o", key) == size
    # Also what queve sealed: its key comes from its header.
    sealer = sealing.Sealer(bucket.writer("p"), 7, KEY)
    sealer.write(content)
    sealer.close()
    with sealing.open_file(tmp_path / "b" / "p", mine.object_key("p")) as f:
        assert f.read() == content


def test_a_key_opens_only_its_object(tmp_path, bucket):
    for name in ("one", "two"):
        with sealing.Sealer(bucket.writer(name), 7, KEY) as out:
            out.write(name.encode())
    mine = sealing.SealedBucket(bucket, {7: KEY}.__getitem__)
    one, two = mine.object_key("one"), mine.object_key("two")
    assert KEY not in (one.key, two.key) and one.key != two.key
    with pytest.raises(sealing.Unreadable):
        sealing.open_file(tmp_path / "b" / "two", one)
    # Nor with the header of the other: the key itself does not open it.
    with sealing.open_file(tmp_path / "b" / "two", sealing.ObjectKey(two.header, one.key)) as f, \
            pytest.raises(sealing.Unreadable):
        f.read()
    # That of what a node writes: one for each loan of each part, the same if it is asked again.
    keys = [sealing.key_for(7, KEY, context) for context in (b"part 1", b"part 2", b"part 1")]
    assert keys[0] == keys[2] and keys[0].key != keys[1].key and keys[0].header != keys[1].header
    # Said anywhere (a log, an error), it says nothing.
    assert repr(one) == str(one) == f"{one}" == "ObjectKey(…)"
    for wrong in ("", "x", one.as_text()[:-8], None, 7):
        with pytest.raises(ValueError):
            sealing.ObjectKey.from_text(wrong)


@pytest.mark.parametrize("size", EXACT)
def test_what_was_not_written_whole_with_its_key_is_refused(bucket, size):
    key = sealing.key_for(7, KEY, b"part 1")
    with sealing.Sealer.with_key(bucket.writer("o"), key) as out:
        out.write(content_of(size))
    mine, sealed = sealing.SealedBucket(bucket, {7: KEY}.__getitem__), bucket.get("o")
    assert mine.check("o", key) == size
    changed = bytearray(sealed)
    changed[-1] ^= 1
    header = sealing.key_for(7, KEY, b"another").header        # what is read with the key of the data starts there
    wrong = {"clear": content_of(size), "with another header": header + sealed[sealing.HEADER:], "empty": b"", "only its header": sealed[:sealing.HEADER], "cut": sealed[:-1],
             "changed": bytes(changed), "a piece less": sealed[:-sealing.SEALED_PIECE] if size > sealing.PIECE else b"x"}
    for name, data in wrong.items():
        bucket.put("w", data)
        with pytest.raises(sealing.Unreadable):
            mine.check("w", key)
            pytest.fail(name)
    with pytest.raises(sealing.Unreadable):        # that of another loan of the part
        mine.check("o", sealing.key_for(7, KEY, b"part 1, again"))
    with pytest.raises(objects.NotFound):
        mine.check("nothing", key)


def test_an_object_cut_to_nothing_is_not_an_empty_one(tmp_path, bucket):
    """One of no content has a piece too, with its tag: without looking at it, any object cut there would be read as empty."""
    key = sealing.key_for(7, KEY, b"part 1")
    with sealing.Sealer.with_key(bucket.writer("o"), key) as out:
        out.write(b"something")
    bucket.put("cut", bucket.get("o")[:sealing.HEADER + sealing.TAG])
    with pytest.raises(sealing.Unreadable):
        sealing.SealedBucket(bucket, {7: KEY}.__getitem__).get("cut")
    with sealing.open_file(tmp_path / "b" / "cut", key) as f, pytest.raises(sealing.Unreadable):
        f.read(10)
    bucket.put("less", bucket.get("o")[:sealing.HEADER + 2])
    with pytest.raises(sealing.Unreadable):
        sealing.SealedBucket(bucket, {7: KEY}.__getitem__).get("less")


def test_the_content_of_an_object_with_only_its_key(tmp_path):
    """What a client of the API does with the key that queve gives it (queve_service.downloads)."""
    bucket = objects.connect(str(tmp_path)).bucket("b")
    for size in (0, 1, sealing.PIECE, sealing.PIECE + 1, 200_000):
        data, key = os.urandom(size), sealing.key_for(1, b"k" * 32, str(size).encode())
        with sealing.Sealer.with_key(bucket.writer(f"o{size}"), key) as out:
            out.write(data)
        there = bucket.size(f"o{size}")
        assert sealing.sealed_size(size) == there
        assert sealing.open_object(bucket, f"o{size}", key, there).read() == data
        if size > 100:
            assert sealing.open_object(bucket, f"o{size}", key, there, 50, 60).read() == data[50:61]
        with pytest.raises(sealing.Unreadable):
            sealing.open_object(bucket, f"o{size}", sealing.key_for(1, b"k" * 32, b"other"), there)
