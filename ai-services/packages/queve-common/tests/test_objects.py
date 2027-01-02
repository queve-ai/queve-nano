"""The client of the store of objects: the same behaviour over a folder and over S3 (moto, a store of S3 in the process,
with its own server for the signed URLs)."""

from __future__ import annotations

import io
import os
import urllib.request

import pytest

from queve_common import objects


@pytest.fixture(scope="module")
def s3_url():
    moto_server = pytest.importorskip("moto.server")
    server = moto_server.ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    yield f"http://{host}:{port}"
    server.stop()


@pytest.fixture(params=["folder", "s3"])
def store(request, tmp_path):
    if request.param == "folder":
        store = objects.connect(str(tmp_path))
    else:
        store = objects.connect(request.getfixturevalue("s3_url"), "key", "secret", "us-east-1")
    store.ensure_bucket(f"b{tmp_path.name[-6:].replace('_', '')}")
    return store


@pytest.fixture
def bucket(store, tmp_path):
    return store.bucket(f"b{tmp_path.name[-6:].replace('_', '')}")


def test_what_is_put_is_read_whole_or_by_ranges(bucket, tmp_path):
    assert bucket.put("jobs/1/input/a.txt", b"hello world") == 11
    assert bucket.put("jobs/1/note", "texto") == 5
    source = tmp_path / "source.bin"
    source.write_bytes(b"x" * 3000)
    assert bucket.put("jobs/1/parts/1.in", source) == 3000
    assert bucket.put("jobs/1/parts/2.in", io.BytesIO(b"from a file")) == 11
    assert bucket.get("jobs/1/input/a.txt") == b"hello world"
    with bucket.open("jobs/1/input/a.txt", 2, 4) as f:
        assert f.read() == b"llo"
    with bucket.open("jobs/1/input/a.txt", 6) as f:
        assert f.read() == b"world"
    with bucket.open("jobs/1/input/a.txt") as f:
        assert f.read(5) == b"hello" and f.read() == b" world"
    assert bucket.size("jobs/1/parts/1.in") == 3000 and bucket.exists("jobs/1/note")


def test_what_is_not_there(bucket):
    assert bucket.size("nothing") is None and not bucket.exists("nothing")
    with pytest.raises(objects.NotFound):
        bucket.open("nothing")
    with pytest.raises(objects.NotFound):
        bucket.get("a/nothing")
    bucket.delete("nothing")
    assert bucket.delete_prefix("nothing") == 0 and list(bucket.list("nothing")) == []


def test_a_prefix_is_a_folder(bucket):
    for key in ("jobs/1/a", "jobs/1/b/c", "jobs/12/a", "files/1"):
        bucket.put(key, b"12")
    assert [e.key for e in bucket.list("jobs/1")] == ["jobs/1/a", "jobs/1/b/c"]
    assert [e.key for e in bucket.list("jobs/1/")] == ["jobs/1/a", "jobs/1/b/c"]
    assert bucket.total("jobs") == 6 and bucket.total() == 8
    assert bucket.delete_prefix("jobs/1") == 2
    assert [e.key for e in bucket.list()] == ["files/1", "jobs/12/a"]
    bucket.delete("files/1")
    assert [e.key for e in bucket.list()] == ["jobs/12/a"]


def test_put_replaces(bucket):
    bucket.put("a", b"first")
    bucket.put("a", b"2")
    assert bucket.get("a") == b"2" and bucket.size("a") == 1


def test_copy_gives_another_key_with_the_same_content(bucket):
    bucket.put("files/file-1", b"an audio")
    assert bucket.copy("files/file-1", "jobs/1/input/source") == 8
    assert bucket.get("jobs/1/input/source") == b"an audio" and bucket.get("files/file-1") == b"an audio"
    with pytest.raises(objects.NotFound):
        bucket.copy("files/none", "jobs/1/input/other")


def test_local_gives_a_path_with_the_content(bucket):
    bucket.put("c1/d1/v1/view.pdf", b"%PDF-1.4")
    with bucket.local("c1/d1/v1/view.pdf") as path:
        assert path.read_bytes() == b"%PDF-1.4" and path.suffix == ".pdf"
    with pytest.raises(objects.NotFound), bucket.local("c1/none.pdf"):
        pass


@pytest.mark.parametrize("key", ["", "/abs", "a/../b", "a//b", "./a", "a\\b"])
def test_a_key_is_a_relative_path(bucket, key):
    with pytest.raises(ValueError):
        bucket.put(key, b"x")


def test_a_folder_gives_no_signed_urls(tmp_path):
    store = objects.connect(f"file://{tmp_path}")
    assert isinstance(store, objects.FolderStore) and not store.signs
    assert store.bucket("jobs").presign_get("a", 60) is None and store.bucket("jobs").presign_put("a", 60) is None


def test_a_bucket_that_another_process_creates_at_the_same_time_is_there(s3_url, monkeypatch):
    """Two processes (or threads) that use a new bucket at once: both see it missing, one creates it, and the other one,
    which the store answers BucketAlreadyOwnedByYou (Garage), finds it there instead of failing."""
    store = objects.connect(s3_url, "key", "secret", "us-east-1")
    store.client.create_bucket(Bucket="raced")
    head = store.client.head_bucket
    seen = []

    def missing_once(**kwargs):
        if not seen:
            seen.append(kwargs)
            raise store.errors.ClientError({"Error": {"Code": "404"}}, "HeadBucket")
        return head(**kwargs)

    def taken(**kwargs):
        raise store.errors.ClientError({"Error": {"Code": "BucketAlreadyOwnedByYou"}}, "CreateBucket")

    monkeypatch.setattr(store.client, "head_bucket", missing_once)
    monkeypatch.setattr(store.client, "create_bucket", taken)
    store.ensure_bucket("raced")
    monkeypatch.setattr(store.client, "head_bucket", lambda **kw: (_ for _ in ()).throw(
        store.errors.ClientError({"Error": {"Code": "404"}}, "HeadBucket")))
    with pytest.raises(store.errors.ClientError):         # still missing after it: the error of the store
        store.ensure_bucket("other")


def test_signed_urls_read_and_write_without_the_keys(s3_url):
    store = objects.connect(s3_url, "key", "secret", "us-east-1")
    assert store.signs
    store.ensure_bucket("signed")
    store.ensure_bucket("signed")   # once more: nothing changes
    bucket = store.bucket("signed")
    put = urllib.request.Request(bucket.presign_put("jobs/1/parts/1.out", 300), data=b"the result", method="PUT",
                                 headers={"Content-Type": "application/octet-stream"})
    with urllib.request.urlopen(put) as r:
        assert r.status == 200
    assert bucket.get("jobs/1/parts/1.out") == b"the result"
    with urllib.request.urlopen(bucket.presign_get("jobs/1/parts/1.out", 300)) as r:
        assert r.read() == b"the result"


def test_the_signed_urls_name_the_store_as_who_uses_them_reaches_it(s3_url):
    """Who is inside the network, by its address; who is outside, by the published one; without one, by the same."""
    bucket = objects.connect(s3_url, "key", "secret", "us-east-1", signing_url="https://objects.queve.example").bucket("signed")
    for sign in (bucket.presign_get, bucket.presign_put):
        assert sign("jobs/1/input", 60).startswith(f"{s3_url}/signed/jobs/1/input?")
        outside = sign("jobs/1/input", 60, outside=True)
        assert outside.startswith("https://objects.queve.example/signed/jobs/1/input?") and "X-Amz-Signature=" in outside
    same = objects.connect(s3_url, "key", "secret", "us-east-1").bucket("signed")
    assert same.presign_get("jobs/1/input", 60, outside=True).startswith(f"{s3_url}/")


def test_a_signature_never_stays_in_what_is_said_of_an_error():
    said = "PUT https://objects.queve.example/jobs/a?X-Amz-Credential=GK1%2Fs3&x-amz-signature=0a1b HTTP/1.1, then"
    assert objects.without_signature(said) == "PUT https://objects.queve.example/jobs/a?X-Amz-Credential=…&x-amz-signature=… HTTP/1.1, then"
    # Also inside another address, and cut.
    assert "0a1b" not in objects.without_signature("next=https%3A%2F%2Fo%2Fa%3FX-Amz-Signature%3D0a1b%26b")
    # And the signed links of queve (identity/links.py).
    assert objects.without_signature("GET /v1/files/file-a1/content?access=f.17.0a1b HTTP/1.1") == "GET /v1/files/file-a1/content?access=… HTTP/1.1"
    assert "0a1b" not in objects.without_signature("next=%2Fv1%2Ffiles%2Ffile-a1%2Fcontent%3Faccess%3Df.17.0a1b")
    assert objects.without_signature("direct access=yes") == "direct access=yes"
    assert objects.without_signature("nothing of that") == "nothing of that"


# -- What arrives by pieces (docs/design/software-architecture.md, 2.3) --------------------------------------------------------

def unfinished(bucket) -> list:
    """The uploads by parts that the store still has open (none in a folder: its files halfway)."""
    if isinstance(bucket, objects.FolderBucket):
        return [p for p in bucket.root.rglob("*.partial")]
    return bucket.client.list_multipart_uploads(Bucket=bucket.name).get("Uploads", [])


@pytest.mark.parametrize("size", [0, 5, objects.UPLOAD_PART, objects.UPLOAD_PART + 1, 2 * objects.UPLOAD_PART + 77])
def test_what_arrives_by_pieces_is_there_only_when_it_is_whole(bucket, size):
    data = bytes(i % 251 for i in range(1000)) * (size // 1000 + 1)
    data = data[:size]
    writer = bucket.writer("files/a")
    for i in range(0, size, 700_001):
        writer.write(data[i:i + 700_001])
    assert bucket.size("files/a") is None
    assert writer.close() == size and bucket.get("files/a") == data and not unfinished(bucket)


def test_what_is_cut_leaves_nothing(bucket):
    with pytest.raises(RuntimeError), bucket.writer("files/a") as writer:
        writer.write(b"x" * (objects.UPLOAD_PART + 10))
        assert unfinished(bucket)
        raise RuntimeError("the client left")
    assert not unfinished(bucket) and bucket.size("files/a") is None and list(bucket.list()) == []


@pytest.mark.parametrize("when", ["upload_part", "complete_multipart_upload"])
def test_a_store_that_does_not_take_it_leaves_nothing(bucket, monkeypatch, when):
    """A full store: the error is NotWritten, whatever the store, and the upload does not stay open in it."""
    if isinstance(bucket, objects.FolderBucket):
        writer = bucket.writer("files/a")

        def full(data):
            raise OSError(28, "No space left on device")

        writer.write(b"x")
        monkeypatch.setattr(writer, "out", type("Full", (), {"write": staticmethod(full), "close": lambda self: None})())
        with pytest.raises(objects.NotWritten):
            writer.write(b"x")
    else:
        def full(**args):
            raise bucket.store.errors.ClientError({"Error": {"Code": "InsufficientStorage"}}, when)

        monkeypatch.setattr(bucket.client, when, full)
        with pytest.raises(objects.NotWritten), bucket.writer("files/a") as writer:
            writer.write(b"x" * objects.UPLOAD_PART)
    assert not unfinished(bucket) and bucket.size("files/a") is None


def test_the_store_forgets_by_itself_what_nobody_finished(bucket, store):
    """A process that dies does not abort its upload: the store has a rule for it."""
    store.forget_unfinished(bucket.name)
    if isinstance(store, objects.S3Store):
        [rule] = store.client.get_bucket_lifecycle_configuration(Bucket=bucket.name)["Rules"]
        assert rule["Status"] == "Enabled" and rule["AbortIncompleteMultipartUpload"] == {"DaysAfterInitiation": 1}


# -- What somebody else uploads by parts, and what others leave in a folder ---------------------------------------------------------

def test_an_upload_by_parts_that_somebody_else_sends(s3_url):
    store = objects.connect(s3_url, "key", "secret", "us-east-1", signing_url=s3_url)
    store.ensure_bucket("parts")
    store.forget_unfinished("parts", objects_too=True)
    bucket, part = store.bucket("parts"), 5 * 1024 * 1024
    upload, etags = bucket.begin("a"), []
    for n, data in ((1, b"x" * part), (2, b"end")):
        url = bucket.presign_part("a", upload, n, len(data), 60, outside=True)
        assert "content-length" in url
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method="PUT", headers={"Content-Type": "a/b"})) as r:
            etags.append(r.headers["ETag"])
    assert not bucket.complete("a", upload, [etags[0], '"' + "0" * 32 + '"'])
    assert bucket.complete("a", upload, etags) and bucket.size("a") == part + 3
    bucket.cancel("a", upload)              # it is over: nothing happens
    other = bucket.begin("b")
    bucket.cancel("b", other)
    assert "Uploads" not in bucket.client.list_multipart_uploads(Bucket="parts")
    assert "content-length" in bucket.presign_put("a", 60, size=3) and "content-length" not in bucket.presign_put("a", 60)


def test_a_folder_of_others_is_read_without_following_a_link(tmp_path):
    (tmp_path / "secret").write_bytes(b"secret")
    root = tmp_path / "root"
    (root / "a" / "b").mkdir(parents=True)
    (root / "a" / "b" / "good").write_bytes(b"what is there")
    (root / "a" / "link").symlink_to(tmp_path / "secret")
    (root / "a" / "inside").symlink_to("b/good")
    (root / "a" / "folder").symlink_to(tmp_path, target_is_directory=True)
    (root / "a" / "around").symlink_to("b", target_is_directory=True)
    os.link(tmp_path / "secret", root / "a" / "again")
    os.mkfifo(root / "a" / "pipe")
    there = objects.Foreign(root)
    assert there.get("a/b/good") == b"what is there" and there.size("a/b/good") == 13
    with there.open("a/b/good", 5, 6) as f:
        assert f.read() == b"is"
    before = len(os.listdir("/proc/self/fd"))
    for key in ("a/link", "a/inside", "a/folder/secret", "a/around/good", "a/again", "a/pipe", "a/b", "a/nothing", "a/b/good/x", "a/" + "x" * 300):
        assert there.size(key) is None, key
        with pytest.raises(objects.NotFound):
            there.open(key)
    assert len(os.listdir("/proc/self/fd")) == before, "nothing is left open"
    for key in ("../secret", "a/../a/b/good", "/etc/passwd"):
        with pytest.raises(ValueError):
            there.open(key)
    with pytest.raises(NotImplementedError):
        there.put("a/x", b"x")
    with pytest.raises(OSError):
        objects.Foreign(tmp_path / "not-mounted").open("a")


def test_what_was_checked_first_is_not_given_twice(tmp_path):
    bucket = objects.connect(str(tmp_path)).bucket("b")
    data = os.urandom(objects.BLOCK + 10)
    bucket.put("a", data)
    checked = objects.Checked(bucket, objects.digests_of(io.BytesIO(data)))
    assert checked.open("a").ready().read() == data and checked.open("a", 5, 20).ready().read() == data[5:21]
    bucket.put("a", b"x" + data[1:])
    with pytest.raises(objects.Changed):
        checked.open("a").ready()
