"""The client of the store of objects (docs/design/software-architecture.md, 2.4): one interface over a store compatible
with S3 (Garage in the deployment) and over a folder (the tests, and a service run on its own).

    store = objects.connect(url, access_key, secret_key, region, signing_url)
    bucket = store.bucket("jobs")
    bucket.put("jobs/1/input/a.mp3", data_or_file)      the size written
    bucket.get(key), bucket.open(key, start, end)       the whole object, or a stream (a range: both ends included)
    bucket.size(key)                                    the size of one object, None if it is not there
    bucket.copy(source, key)                            an object copied to another key of the same bucket, in the
                                                        store (CopyObject: its bytes do not come out); its size
    bucket.delete(key), bucket.delete_prefix(prefix)    nothing happens if it is not there
    bucket.list(prefix), bucket.total(prefix)           the objects under a prefix, and what they take
    bucket.local(key)                                   a path on disk with its content, while the block lasts
    bucket.writer(key, headers)                         what arrives by pieces, written as it comes: write(data),
                                                        close() (then, and only then, the object is there; its size)
                                                        and abort() (nothing is left); in memory, a part at a time.
                                                        `headers`, what S3 gives it with (ContentType,
                                                        ContentDisposition, CacheControl); a folder keeps none
    bucket.presign_get(key, seconds), presign_put(…)    signed URLs for the executors, to the store as they reach it;
                                                        with outside=True, for who is outside the network of queve
                                                        (signing_url); None in a folder. presign_put with size=…: only of
                                                        exactly so many bytes
    bucket.begin(key), presign_part(…), complete(…), cancel(…)   an upload by parts whose parts somebody else sends, each
                                                        one with a signed URL of its own (only S3)

**Several stores at once** are the repositories (queve_common.repositories), over these same adapters. What somebody else can write
in one of them is read with its digests (Digests, Checked): what queve finds there is what was written, or it is not there. A folder
where others leave files with the names that they want is read by Foreign, which follows no link out of it.

url: http(s)://host:port for S3, or a folder (file:///path or /path). The keys are paths with "/": a prefix "a/b"
covers a/b/… (never a/bc). Only the standard library here: the adapter of S3 imports boto3, which comes with each
piece that uses it (the extra "objects" of the package).
"""

from __future__ import annotations

import builtins
import contextlib
import hashlib
import io
import os
import re
import secrets
import shutil
import stat
import struct
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, NoReturn, Protocol, cast

COPY_CHUNK = 1024 * 1024
# The parameters of a signature in an address (S3, version 4), also when the address is inside another one; and that of the signed
# links of queve (identity/links.py).
_SIGNATURE = re.compile(r"((?:x-amz-[a-z0-9-]+|(?<=[?&])access|(?<=%3f|%26)access)(?:=|%3d))(?:(?!%26)[^&\s\"'<>])*", re.IGNORECASE)


def without_signature(text: str) -> str:
    """What is said of an address, without what opens it: a signed URL is a secret while it lasts. For what goes to a log, to the
    tracker of the errors or to queve."""
    return _SIGNATURE.sub(r"\1…", text)
# The parts of an upload to S3 (its least is 5 MiB, and it takes up to 10 000: 78 GB).
UPLOAD_PART = 8 * 1024 * 1024


class NotFound(Exception):
    """The object is not in the store."""


class Changed(NotFound):
    """The object is not the one that was written there (Checked). For its callers, it is not there."""


class Unavailable(Exception):
    """A repository does not answer, or refuses what it is asked: not that the object is not there."""


class NotWritten(Exception):
    """The store did not take what was being written (it is full, it does not answer): nothing is left of it."""


class Reads(Protocol):
    def read(self, n: int = -1, /) -> bytes: ...


class Readable(Reads, Protocol):
    """What is read of an object, by pieces: no more than this of a file (one of S3, or one that is decrypted, cannot be sought)."""

    def close(self) -> None: ...

    def __enter__(self) -> Any: ...

    def __exit__(self, kind, error, trace, /) -> Any: ...


@dataclass(frozen=True)
class Entry:
    key: str
    size: int


def check_key(key: str) -> str:
    if not key or key.startswith("/") or "\\" in key or any(p in ("", ".", "..") for p in key.split("/")):
        raise ValueError("a key is a relative path without . or ..")
    return key


def prefix_of(prefix: str) -> str:
    """A prefix covers what is under it as a folder: "a/b" -> "a/b/"."""
    prefix = prefix.strip("/")
    if prefix:
        check_key(prefix)
    return f"{prefix}/" if prefix else ""


class Writer:
    """An object that is written as its bytes arrive (Bucket.writer). In a with block, an exception inside it aborts it."""

    size = 0

    def write(self, data: bytes) -> None:
        raise NotImplementedError

    def close(self) -> int:
        raise NotImplementedError

    def abort(self) -> None:
        raise NotImplementedError

    def __enter__(self):
        return self

    def __exit__(self, kind, *exc):
        if kind is None:
            self.close()
        else:
            self.abort()


class Bucket:
    """A bucket of a store. put accepts bytes, str, a path or a binary file open for reading."""

    name: str

    def put(self, key: str, data) -> int:
        raise NotImplementedError

    def get(self, key: str) -> bytes:
        with self.open(key) as f:
            return f.read()

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        raise NotImplementedError

    def size(self, key: str) -> int | None:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        return self.size(key) is not None

    def copy(self, source: str, key: str) -> int:
        """An object copied to another key of the bucket: its size (NotFound if it is not there)."""
        with self.open(source) as f:
            return self.put(key, f)

    def writer(self, key: str, headers: dict[str, str] | None = None) -> Writer:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError

    def delete_prefix(self, prefix: str) -> int:
        raise NotImplementedError

    def list(self, prefix: str = "") -> Iterator[Entry]:
        raise NotImplementedError

    def total(self, prefix: str = "") -> int:
        return sum(e.size for e in self.list(prefix))

    @contextlib.contextmanager
    def local(self, key: str) -> Iterator[Path]:
        """A file on disk with the object, for what needs a path (PyAV, pdfium, zipfile): a temporary copy, removed
        at the end of the block."""
        fd, name = tempfile.mkstemp(prefix="queve-object-", suffix=Path(key).suffix)
        try:
            with os.fdopen(fd, "wb") as out, self.open(key) as src:
                shutil.copyfileobj(src, out, COPY_CHUNK)
            yield Path(name)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(name)

    def presign_get(self, key: str, seconds: int, outside: bool = False) -> str | None:
        return None

    def presign_put(self, key: str, seconds: int, outside: bool = False, size: int | None = None) -> str | None:
        return None


class Wrapped(Bucket):
    """A bucket over another one: the same interface, with all its arguments (packages/queve-common/tests/test_interface.py). Who
    inherits from it says only what it changes: the key that an object has inside (there), or how each thing is asked (_ask)."""

    inner: Bucket

    def there(self, key: str) -> str:
        return key

    def _ask(self, method: str, *args) -> Any:
        return getattr(self.inner, method)(*args)

    def put(self, key: str, data) -> int:
        return self._ask("put", self.there(key), data)

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        return self._ask("open", self.there(key), start, end)

    def size(self, key: str) -> int | None:
        return self._ask("size", self.there(key))

    def copy(self, source: str, key: str) -> int:
        return self._ask("copy", self.there(source), self.there(key))

    def writer(self, key: str, headers: dict[str, str] | None = None) -> Writer:
        return self._ask("writer", self.there(key), headers)

    def delete(self, key: str) -> None:
        self._ask("delete", self.there(key))

    def delete_prefix(self, prefix: str) -> int:
        return self._ask("delete_prefix", self.there(prefix))

    def list(self, prefix: str = "") -> Iterator[Entry]:
        """By the names that they have inside."""
        return iter(self._ask("list", self.there(prefix.strip("/")) if prefix.strip("/") else ""))

    def presign_get(self, key: str, seconds: int, outside: bool = False) -> str | None:
        return self._ask("presign_get", self.there(key), seconds, outside)

    def presign_put(self, key: str, seconds: int, outside: bool = False, size: int | None = None) -> str | None:
        return self._ask("presign_put", self.there(key), seconds, outside, size)


class Prefixed(Wrapped):
    """The keys of a bucket under a folder of it."""

    def __init__(self, inner: Bucket, folder: str):
        self.inner, self.name = inner, inner.name
        self.folder = folder.strip("/")

    def there(self, key: str) -> str:
        check_key(key)
        return f"{self.folder}/{key}" if self.folder else key

    def _below(self, prefix: str) -> str:
        return self.there(prefix.strip("/")) if prefix.strip("/") else self.folder

    def delete_prefix(self, prefix: str) -> int:
        return self.inner.delete_prefix(self._below(prefix))

    def list(self, prefix: str = "") -> Iterator[Entry]:
        """By their names under its folder."""
        start = len(self.folder) + 1 if self.folder else 0
        for e in self.inner.list(self._below(prefix)):
            yield Entry(e.key[start:], e.size)


# -- What was written, and nothing else ----------------------------------------------------------------------------------------

# Each digest is of this much of an object: what is read of it at least, so that nothing is given before it is checked.
BLOCK = 1024 * 1024


def read_full(f: Reads, n: int) -> bytes:
    """n bytes, or fewer only at the end (a stream of S3 may give less than it is asked)."""
    parts, left = [], n
    while left > 0:
        chunk = f.read(left)
        if not chunk:
            break
        parts.append(chunk)
        left -= len(chunk)
    return b"".join(parts)


class Digests:
    """The digests of what an object has, as it is kept (encrypted): its size (8 bytes) and the SHA-256 of each BLOCK. The tags of
    the encryption do not say it: who has the key of an object makes another one that opens the same. The same whatever the
    size of the pieces that come."""

    def __init__(self):
        self.size, self.found, self.block, self.room = 0, bytearray(), hashlib.sha256(), BLOCK

    def update(self, data) -> None:
        view = memoryview(data)
        self.size += len(view)
        while len(view):
            if not self.room:
                self.found += self.block.digest()
                self.block, self.room = hashlib.sha256(), BLOCK
            self.block.update(view[:self.room])
            taken = min(self.room, len(view))
            self.room -= taken
            view = view[taken:]

    def done(self) -> bytes:
        return struct.pack(">Q", self.size) + bytes(self.found) + self.block.digest()


def digests_of(source: Path | Readable) -> bytes:
    """Those of a file (or of what is read of one)."""
    found = Digests()
    with contextlib.ExitStack() as stack:
        f = stack.enter_context(source.open("rb")) if isinstance(source, Path) else source
        while chunk := f.read(COPY_CHUNK):
            found.update(chunk)
    return found.done()


def digested_size(digests: bytes) -> int:
    """The size of the object; ValueError if they are not the digests of one."""
    if len(digests) >= 40:
        size = struct.unpack(">Q", digests[:8])[0]
        if len(digests) == 8 + 32 * max(1, -(-size // BLOCK)):
            return size
    raise ValueError("not the digests of an object")


class Digested(Writer):
    """A writer that takes the digests of what goes through it."""

    def __init__(self, out: Writer):
        self.out, self.digests = out, Digests()

    @property
    def size(self) -> int:
        return self.digests.size

    def write(self, data: bytes) -> None:
        self.out.write(data)
        self.digests.update(data)

    def close(self) -> int:
        return self.out.close()

    def abort(self) -> None:
        self.out.abort()


class Checked(Bucket):
    """An object of a bucket, read with its digests: a block that is not what was written there raises Changed before any of it is
    given. `length`, the size that it has to have; `changed`, told of one that is not it. Only to read."""

    def __init__(self, inner: Bucket, digests: bytes, changed: Callable[[str], None] = lambda key: None):
        self.inner, self.name = inner, inner.name
        self.length, self.digests, self.told = digested_size(digests), digests, changed

    def fail(self, key: str) -> NoReturn:
        self.told(key)
        raise Changed(key)

    def size(self, key: str) -> int | None:
        found = self.inner.size(key)
        if found is not None and found != self.length:
            self.fail(key)
        return found

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        start, end = start or 0, self.length - 1 if end is None else min(end, self.length - 1)
        if end < start:
            if self.size(key) is None:
                raise NotFound(key)
            return io.BytesIO()
        return CheckedReader(self, key, start, end)


class CheckedReader(io.RawIOBase):
    def __init__(self, where: Checked, key: str, start: int, end: int):
        super().__init__()
        self.where, self.key, self.n = where, key, start // BLOCK
        self.skip, self.left, self.buffer, self.stream = start - self.n * BLOCK, end - start + 1, bytearray(), None
        self.stream = where.inner.open(key, self.n * BLOCK, min(where.length, (end // BLOCK + 1) * BLOCK) - 1)

    def readable(self) -> bool:
        return True

    def _next_block(self) -> bytes:
        at = 8 + 32 * self.n
        data = read_full(cast(Reads, self.stream), min(BLOCK, self.where.length - self.n * BLOCK))
        if hashlib.sha256(data).digest() != self.where.digests[at:at + 32]:
            self.where.fail(self.key)
        self.n += 1
        return data

    def read(self, size: int = -1) -> bytes:
        size = -1 if size is None else size
        while self.left and (size < 0 or len(self.buffer) < size):
            block = self._next_block()
            block, self.skip = block[self.skip:self.skip + self.left], 0
            self.left -= len(block)
            self.buffer += block
        size = len(self.buffer) if size < 0 else size
        found = bytes(memoryview(self.buffer)[:size])
        del self.buffer[:size]
        return found

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)

    def ready(self) -> "CheckedReader":
        """With its first block read and checked, so that what is not the object is known before anything is answered."""
        if self.left and not self.buffer:
            self.buffer[:0] = self.read(1)
        return self

    def close(self) -> None:
        if self.stream is not None:
            self.stream.close()
        super().close()


class Store:
    def bucket(self, name: str) -> Bucket:
        raise NotImplementedError

    def probe(self, name: str) -> None:
        """That it answers for that bucket: the error of its client if it does not."""

    def ensure_bucket(self, name: str) -> None:
        raise NotImplementedError

    def forget_unfinished(self, name: str, days: int = 1, objects_too: bool = False) -> None:
        """The rule of the store that deletes by itself the uploads by parts of a bucket that nobody finished (its process
        died) `days` after they started; `objects_too`, also its objects, in a bucket where nothing stays. A folder has none."""

    @property
    def signs(self) -> bool:
        """It gives signed URLs (the executors can read and write without the portal)."""
        return False


# -- A folder -----------------------------------------------------------------------------------------------------

# In a folder that several machines share, what one writes the others of its group read, write over and delete.
SHARED_FOLDER, SHARED_FILE = 0o2770, 0o660


def make_folder(folder: Path, shared: bool = False) -> None:
    """The folder and those above it that are missing; shared, each new one for its group too."""
    if not shared:
        folder.mkdir(parents=True, exist_ok=True)
        return
    missing = []
    while not folder.is_dir():
        missing.append(folder)
        folder = folder.parent
    for new in reversed(missing):
        try:
            new.mkdir()
        except FileExistsError:
            continue                    # another one made it meanwhile
        os.chmod(new, SHARED_FOLDER)


class FileWriter(Writer):
    """A file on disk: beside its place, with another name, until it is whole. shared: for its group too."""

    def __init__(self, target: Path, shared: bool = False):
        self.target = target
        self.partial = target.with_name(f".{target.name}.{secrets.token_hex(4)}.partial")
        try:
            make_folder(target.parent, shared)
            self.out = self.partial.open("wb")
            if shared:
                os.chmod(self.partial, SHARED_FILE)
        except OSError as e:
            raise NotWritten(type(e).__name__) from e

    def write(self, data: bytes) -> None:
        try:
            self.out.write(data)
        except OSError as e:
            self.abort()
            raise NotWritten(type(e).__name__) from e
        self.size += len(data)

    def close(self) -> int:
        try:
            self.out.close()
            os.replace(self.partial, self.target)
        except OSError as e:
            self.abort()
            raise NotWritten(type(e).__name__) from e
        return self.size

    def abort(self) -> None:
        with contextlib.suppress(OSError):
            self.out.close()
        with contextlib.suppress(OSError):
            self.partial.unlink(missing_ok=True)


class FolderBucket(Bucket):
    def __init__(self, root: Path, name: str, shared: bool = False):
        self.name, self.root, self.shared = name, root / name, shared

    def _path(self, key: str) -> Path:
        return self.root / check_key(key)

    def put(self, key: str, data) -> int:
        target = self._path(key)
        make_folder(target.parent, self.shared)
        partial = target.with_name(f".{target.name}.{secrets.token_hex(4)}.partial")
        if isinstance(data, str):
            data = data.encode()
        try:
            if isinstance(data, (bytes, bytearray, memoryview)):
                partial.write_bytes(data)
            elif isinstance(data, Path):
                shutil.copyfile(data, partial)
            else:
                with partial.open("wb") as out:
                    shutil.copyfileobj(data, out, COPY_CHUNK)
            if self.shared:
                os.chmod(partial, SHARED_FILE)
            os.replace(partial, target)
        except BaseException:
            with contextlib.suppress(OSError):
                partial.unlink(missing_ok=True)
            raise
        return target.stat().st_size

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        path = self._path(key)
        if not path.is_file():
            raise NotFound(key)
        f = path.open("rb")
        if start is None and end is None:
            return f
        return _Range(f, start or 0, end)

    def size(self, key: str) -> int | None:
        path = self._path(key)
        return path.stat().st_size if path.is_file() else None

    def copy(self, source: str, key: str) -> int:
        path = self._path(source)
        if not path.is_file():
            raise NotFound(source)
        return self.put(key, path)

    def writer(self, key: str, headers: dict[str, str] | None = None) -> Writer:
        return FileWriter(self._path(key), self.shared)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> int:
        base = self.root / prefix_of(prefix) if prefix.strip("/") else self.root
        if not base.is_dir():
            return 0
        n = sum(1 for p in base.rglob("*") if p.is_file())
        shutil.rmtree(base, ignore_errors=True)
        if left := sum(1 for p in base.rglob("*") if p.is_file()):
            raise OSError(f"{left} files could not be deleted")
        return n

    def list(self, prefix: str = "") -> Iterator[Entry]:
        base = self.root / prefix_of(prefix) if prefix.strip("/") else self.root
        if not base.is_dir():
            return
        for p in sorted(base.rglob("*")):
            if p.is_file() and not p.name.endswith(".partial"):
                yield Entry(p.relative_to(self.root).as_posix(), p.stat().st_size)

    @contextlib.contextmanager
    def local(self, key: str) -> Iterator[Path]:
        path = self._path(key)
        if not path.is_file():
            raise NotFound(key)
        yield path


class _Range:
    """A range of an open file (both ends included), read as a file."""

    def __init__(self, f: BinaryIO, start: int, end: int | None):
        f.seek(start)
        self.f, self.left = f, (None if end is None else end - start + 1)

    def read(self, n: int = -1) -> bytes:
        if self.left is None:
            return self.f.read(n)
        if n < 0 or n > self.left:
            n = self.left
        data = self.f.read(n)
        self.left -= len(data)
        return data

    def close(self) -> None:
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def file_range(path: Path, start: int, end: int | None = None) -> Readable:
    """What a file has from `start` to `end` (both included), as a file."""
    return _Range(path.open("rb"), start, end)


class FolderStore(Store):
    def __init__(self, root: str | Path, shared: bool = False):
        self.root, self.shared = Path(root), shared

    def bucket(self, name: str) -> Bucket:
        return FolderBucket(self.root, name, self.shared)

    def ensure_bucket(self, name: str) -> None:
        (self.root / name).mkdir(parents=True, exist_ok=True)


class Foreign(Bucket):
    """A folder where others leave files with the names that they want, only to read. **No link is followed, in any folder of the
    way:** one would lead out of there, to a file of this machine or of somebody else that only this process may read. Each
    folder is opened inside the one above it (not by its path, which could change between the look and the opening), and the
    file has to be a regular one, with a single name: a second name (a hard link) is how somebody would give, as if it were
    theirs, a file that they cannot read. What cannot be opened so is not there (NotFound)."""

    def __init__(self, root: str | Path):
        self.root, self.name = Path(root), ""

    def _open(self, key: str) -> BinaryIO:
        *folders, last = check_key(key).split("/")
        at = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for name in folders:
                below = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=at)
                os.close(at)
                at = below
            # Without waiting: opening a pipe would wait for who writes in it.
            found = os.open(last, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=at)
        except (OSError, ValueError):
            raise NotFound(key) from None
        finally:
            os.close(at)
        said = os.fstat(found)
        if not stat.S_ISREG(said.st_mode) or said.st_nlink != 1:
            os.close(found)
            raise NotFound(key)
        return os.fdopen(found, "rb")

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        f = self._open(key)
        return f if start is None and end is None else _Range(f, start or 0, end)

    def size(self, key: str) -> int | None:
        try:
            with self._open(key) as f:
                return os.fstat(f.fileno()).st_size
        except NotFound:
            return None


# -- S3 -------------------------------------------------------------------------------------------------------------

class _S3Writer(Writer):
    """An upload by parts of UPLOAD_PART bytes, each one sent when it is full: in memory there is never more than one. What
    fits in one part goes in a single request. Not used by several threads."""

    def __init__(self, bucket: S3Bucket, key: str, headers: dict[str, str] | None = None):
        self.bucket, self.where, self.headers = bucket, {"Bucket": bucket.name, "Key": check_key(key)}, headers or {}
        self.buffer, self.upload, self.parts, self.ended = bytearray(), None, [], False

    def _ask(self, what: str, **args):
        errors = self.bucket.store.errors
        try:
            return getattr(self.bucket.client, what)(**self.where, **args)
        except (errors.ClientError, errors.BotoCoreError) as e:
            self.abort()
            # Only the class of the error: that of S3 names the object, not what is in it, but it is not needed either.
            raise NotWritten(type(e).__name__) from e

    def _send(self, data: bytes) -> None:
        if self.upload is None:
            self.upload = self._ask("create_multipart_upload", **self.headers)["UploadId"]
        n = len(self.parts) + 1
        found = self._ask("upload_part", UploadId=self.upload, PartNumber=n, Body=data)
        self.parts.append({"ETag": found["ETag"], "PartNumber": n})

    def write(self, data: bytes) -> None:
        self.size += len(data)
        self.buffer += data
        while len(self.buffer) >= UPLOAD_PART:
            part = bytes(memoryview(self.buffer)[:UPLOAD_PART])
            del self.buffer[:UPLOAD_PART]
            self._send(part)

    def close(self) -> int:
        if self.upload is None:
            self._ask("put_object", Body=bytes(self.buffer), **self.headers)
        else:
            if self.buffer:
                self._send(bytes(self.buffer))
            self._ask("complete_multipart_upload", UploadId=self.upload, MultipartUpload={"Parts": self.parts})
        self.ended = True
        self.buffer = bytearray()
        return self.size

    def abort(self) -> None:
        self.buffer = bytearray()
        if self.upload is None or self.ended:
            return
        self.ended = True
        errors = self.bucket.store.errors
        # A store that does not answer: its rule deletes it (Store.forget_unfinished).
        with contextlib.suppress(errors.ClientError, errors.BotoCoreError):
            self.bucket.client.abort_multipart_upload(**self.where, UploadId=self.upload)


class S3Bucket(Bucket):
    def __init__(self, store: S3Store, name: str):
        self.name, self.store, self.client = name, store, store.client

    def put(self, key: str, data) -> int:
        check_key(key)
        if isinstance(data, str):
            data = data.encode()
        if isinstance(data, (bytes, bytearray, memoryview)):
            self.client.put_object(Bucket=self.name, Key=key, Body=bytes(data))
            return len(data)
        if isinstance(data, Path):
            self.client.upload_file(str(data), self.name, key)
        else:
            self.client.upload_fileobj(data, self.name, key)
        return self.size(key) or 0

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        args = {"Bucket": self.name, "Key": check_key(key)}
        if start is not None or end is not None:
            args["Range"] = f"bytes={start or 0}-{'' if end is None else end}"
        try:
            return _Body(self.client.get_object(**args)["Body"])
        except self.store.errors.ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                raise NotFound(key) from None
            raise

    def size(self, key: str) -> int | None:
        try:
            return self.client.head_object(Bucket=self.name, Key=check_key(key))["ContentLength"]
        except self.store.errors.ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                return None
            raise

    def copy(self, source: str, key: str) -> int:
        """CopyObject, in the store (up to 5 GB, the most of one copy in S3: a file of queve is less)."""
        try:
            self.client.copy_object(Bucket=self.name, Key=check_key(key),
                                    CopySource={"Bucket": self.name, "Key": check_key(source)})
        except self.store.errors.ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                raise NotFound(source) from None
            raise
        return self.size(key) or 0

    def writer(self, key: str, headers: dict[str, str] | None = None) -> Writer:
        return _S3Writer(self, key, headers)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.name, Key=check_key(key))

    def delete_prefix(self, prefix: str) -> int:
        keys = [e.key for e in self.list(prefix)]
        for i in range(0, len(keys), 1000):
            self.client.delete_objects(Bucket=self.name, Delete={"Objects": [{"Key": k} for k in keys[i:i + 1000]],
                                                                 "Quiet": True})
        return len(keys)

    def list(self, prefix: str = "") -> Iterator[Entry]:
        pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.name, Prefix=prefix_of(prefix))
        for page in pages:
            for o in page.get("Contents", []):
                yield Entry(o["Key"], o["Size"])

    def presign_get(self, key: str, seconds: int, outside: bool = False) -> str | None:
        return self.store.signer(outside).generate_presigned_url(
            "get_object", Params={"Bucket": self.name, "Key": check_key(key)}, ExpiresIn=seconds)

    def presign_put(self, key: str, seconds: int, outside: bool = False, size: int | None = None) -> str | None:
        """`size`: the length of the body goes in the signature, so the store refuses any other."""
        return self.store.signer(outside).generate_presigned_url(
            "put_object", Params={"Bucket": self.name, "Key": check_key(key),
                                  **({} if size is None else {"ContentLength": size})}, ExpiresIn=seconds)

    # -- An upload by parts whose parts somebody else sends: who signs it begins it and ends it -----------------------------------

    def begin(self, key: str) -> str:
        """The identifier of a new upload by parts."""
        return self.client.create_multipart_upload(Bucket=self.name, Key=check_key(key))["UploadId"]

    def presign_part(self, key: str, upload: str, number: int, size: int, seconds: int, outside: bool = False) -> str:
        return self.store.signer(outside).generate_presigned_url("upload_part", Params={
            "Bucket": self.name, "Key": check_key(key), "UploadId": upload, "PartNumber": number, "ContentLength": size},
            ExpiresIn=seconds)

    def complete(self, key: str, upload: str, etags: builtins.list[str]) -> bool:
        """Its parts, by their ETags in their order, joined into the object; False if the store says that they are not those."""
        try:
            self.client.complete_multipart_upload(Bucket=self.name, Key=check_key(key), UploadId=upload, MultipartUpload={
                "Parts": [{"ETag": etag, "PartNumber": n} for n, etag in enumerate(etags, 1)]})
        except self.store.errors.ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("InvalidPart", "InvalidPartOrder", "EntityTooSmall"):
                return False
            raise
        return True

    def cancel(self, key: str, upload: str) -> None:
        """Nothing happens if it is not there (it was completed, or cancelled)."""
        try:
            self.client.abort_multipart_upload(Bucket=self.name, Key=check_key(key), UploadId=upload)
        except self.store.errors.ClientError as e:
            if e.response.get("Error", {}).get("Code") not in ("NoSuchUpload", "404", "NotFound"):
                raise


class _Body:
    """The body of an object of S3, read as a file (read, close and a with block)."""

    def __init__(self, body):
        self.body = body

    def read(self, n: int = -1) -> bytes:
        return self.body.read() if n is None or n < 0 else self.body.read(n)

    def close(self) -> None:
        self.body.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class S3Store(Store):
    def __init__(self, url: str, access_key: str, secret_key: str, region: str = "garage", signing_url: str = "",
                 attempts: int = 3, connect_timeout: int = 10, read_timeout: int = 300):
        import boto3
        import botocore.exceptions
        from botocore.config import Config

        config = Config(s3={"addressing_style": "path"}, signature_version="s3v4",
                        retries={"max_attempts": attempts, "mode": "standard"}, connect_timeout=connect_timeout,
                        read_timeout=read_timeout)

        def client(endpoint: str):
            return boto3.session.Session().client("s3", endpoint_url=endpoint, region_name=region, config=config,
                                                  aws_access_key_id=access_key, aws_secret_access_key=secret_key)

        self.errors = botocore.exceptions
        self.client = client(url)
        # The address of the store goes in the signature: that of who will use it. For who is outside the network of queve, the
        # one that is published (signing_url), if it is another.
        self.published = client(signing_url) if signing_url and signing_url != url else self.client

    def signer(self, outside: bool):
        return self.published if outside else self.client

    @property
    def signs(self) -> bool:
        return True

    def bucket(self, name: str) -> Bucket:
        return S3Bucket(self, name)

    def ensure_bucket(self, name: str) -> None:
        try:
            self.client.head_bucket(Bucket=name)
        except self.errors.ClientError:
            try:
                self.client.create_bucket(Bucket=name)
            except self.errors.ClientError:
                # Another process (or thread) created it meanwhile (BucketAlreadyOwnedByYou): there it is. If it is not,
                # the error of the store.
                self.client.head_bucket(Bucket=name)

    def probe(self, name: str) -> None:
        """That the store answers for that bucket with these keys: the error of its client if it does not."""
        self.client.list_objects_v2(Bucket=name, MaxKeys=1)

    def forget_unfinished(self, name: str, days: int = 1, objects_too: bool = False) -> None:
        self.client.put_bucket_lifecycle_configuration(Bucket=name, LifecycleConfiguration={"Rules": [{
            "ID": "unfinished-uploads", "Status": "Enabled", "Filter": {"Prefix": ""},
            "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": days},
            **({"Expiration": {"Days": days}} if objects_too else {})}]})


def connect(url: str, access_key: str = "", secret_key: str = "", region: str = "garage",
            signing_url: str = "") -> Store:
    """The store at that address: http(s)://… is S3; a folder (file:///… or a path), a folder."""
    if url.startswith(("http://", "https://")):
        return S3Store(url, access_key, secret_key, region, signing_url)
    return FolderStore(url.removeprefix("file://"))
