"""What is over a bucket has the interface of Bucket: a wrapper that loses an argument fails, or signs something else, only on
the day that somebody passes it."""

from __future__ import annotations

import inspect
import io

import pytest

from queve_common import objects, repositories, sealing


def kinds(kind=objects.Bucket) -> list[type]:
    return [found for below in kind.__subclasses__() for found in (below, *kinds(below))]


# What a call says: the names of the arguments, how they are given and which can be left out.
def asked(method) -> list[tuple]:
    return [(p.name, p.kind, p.default) for p in inspect.signature(method).parameters.values()]


INTERFACE = {name: asked(method) for name, method in vars(objects.Bucket).items() if callable(method) and not name.startswith("_")}


@pytest.mark.parametrize("kind", [k for k in kinds() if k.__module__.startswith("queve_common")], ids=lambda k: k.__qualname__)
def test_every_bucket_takes_what_a_bucket_takes(kind):
    assert issubclass(sealing.SealedBucket, objects.Bucket)
    wrong = {name: asked(getattr(kind, name)) for name, said in INTERFACE.items() if asked(getattr(kind, name)) != said}
    assert not wrong


class Said(objects.Bucket):
    """What reaches the bucket that is inside."""

    name = "inside"

    def __init__(self):
        self.calls = []

    def writer(self, key, headers=None):
        self.calls.append(("writer", key, headers))
        return objects.Writer()

    def presign_put(self, key, seconds, outside=False, size=None):
        self.calls.append(("presign_put", key, seconds, outside, size))
        return "https://signed"


class OfOne(objects.Store):
    def __init__(self, bucket):
        self.one = bucket

    def bucket(self, name):
        return self.one


@pytest.mark.parametrize("wrap", [
    lambda inside: objects.Prefixed(inside, "jobs"),
    lambda inside: repositories.Guarded(repositories.parse("cpd=https://s3.example/b", "cpd:a:b")["cpd"], OfOne(inside), "jobs"),
], ids=["Prefixed", "Guarded"])
def test_a_wrapper_passes_everything_on(wrap):
    inside = Said()
    bucket = wrap(inside)
    assert bucket.presign_put("a", 60, outside=True, size=3) == "https://signed"
    bucket.writer("a", {"ContentType": "text/plain"})
    assert inside.calls == [("presign_put", "jobs/a", 60, True, 3), ("writer", "jobs/a", {"ContentType": "text/plain"})]


def test_what_is_only_read_says_what_it_takes_and_does_not_write(tmp_path):
    inside = objects.FolderStore(tmp_path).bucket("jobs")
    inside.put("a", b"content")
    checked = objects.Checked(inside, objects.digests_of(io.BytesIO(b"content")))
    assert checked.length == 7 and checked.size("a") == 7
    with pytest.raises(NotImplementedError):
        checked.put("a", b"other")
    sealed = sealing.SealedBucket(inside, lambda key_id: b"k" * 32)
    assert sealed.name == "jobs" and sealed.presign_get("a", 60) is None and sealed.presign_put("a", 60) is None
