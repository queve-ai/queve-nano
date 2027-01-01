"""The objects of the store encrypted with the key of the data of their owner (docs/design/software-architecture.md,
2.15): AES-256-GCM in pieces of 64 KiB, so that a part of an object (a range of a video, a page of a PDF) is read
without decrypting all of it.

    header   "QVO1", the identifier of the key of the data (8 bytes) and a salt (16 random bytes)
    pieces   each piece of 64 KiB (the last one, shorter or empty) encrypted with its tag of 16 bytes

The key of each object is derived from the key of the data and its salt (HKDF-SHA256): no two objects share one. The
nonce of each piece is its number (11 bytes) and whether it is the last (1 byte), and the header is the additional
data of every piece: a piece moved, cut or taken from another object does not open, and neither does an object cut
after a piece. The size of what is encrypted gives that of the content, without reading it (plain_size).

**The key of one object** (ObjectKey: its header and the key derived for it) reads or writes that object and no other, and
gives nothing of the key of the data. It is what queve gives to who runs a part (portal/jobs/queue/part_files.py): that of its
input, from the header that the object has (SealedBucket.object_key), and that of its output, whose salt queve derives of
the part and its loan (key_for), so that it knows which object to expect (check). **One key writes once:** its
nonces are the numbers of the pieces, and two contents with the same key would give both away.

Common to the Governance (portal/data/objects.py, with its catalog) and to the services of the SDK, which seal their
own files in their process with the keys of the data that queve gives them (queve_service.files): an object sealed
by one opens in the other. It needs `cryptography` (the extra "sealing" of the package)."""

from __future__ import annotations

import base64
import binascii
import contextlib
import io
import os
import struct
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, cast

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from queve_common import objects
from queve_common.objects import Bucket, NotFound, Readable, Reads, read_full

MAGIC = b"QVO1"
HEADER = len(MAGIC) + 8 + 16
PIECE = 64 * 1024
TAG = 16
SEALED_PIECE = PIECE + TAG


class Unreadable(NotFound):
    """An encrypted object that cannot be read: its key was destroyed (its project or its person were deleted), or
    it was changed. For its callers, it is not there."""


class KeyDestroyed(Unreadable):
    """Its key of the data was destroyed: its project or its person were deleted (also after the copy it comes
    from, in a restored copy)."""


def _derived(key: bytes, info: bytes, salt: bytes | None, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(key)


@dataclass(frozen=True, repr=False)
class ObjectKey:
    """What reads or writes one object: its header and its key. Never in a log: it does not say what it is."""
    header: bytes
    key: bytes

    @classmethod
    def of(cls, header: bytes, data_key: bytes) -> ObjectKey:
        """That of the object with this header, with the key of the data that its header names."""
        return cls(header, _derived(data_key, b"queve-object", header[12:], 32))

    @property
    def cipher(self) -> AESGCM:
        return AESGCM(self.key)

    def as_text(self) -> str:
        return base64.b64encode(self.header + self.key).decode()

    @classmethod
    def from_text(cls, text: str) -> ObjectKey:
        """ValueError if it is not one, without saying it."""
        try:
            raw = base64.b64decode(text, validate=True)
        except (TypeError, ValueError, binascii.Error):
            raw = b""
        if len(raw) != HEADER + 32 or not raw.startswith(MAGIC):
            raise ValueError("not the key of an object")
        return cls(raw[:HEADER], raw[HEADER:])

    def __repr__(self) -> str:
        return "ObjectKey(…)"


def _header(key_id: int, salt: bytes) -> bytes:
    return MAGIC + struct.pack(">Q", key_id) + salt


def key_for(key_id: int, key: bytes, context: bytes) -> ObjectKey:
    """The key of an object that somebody else writes, known of what it is (`context`, one for each writing): the same every
    time it is asked, so that nobody has to remember it."""
    return ObjectKey.of(_header(key_id, _derived(key, b"queve-object-salt:" + context, None, 16)), key)


def _nonce(n: int, last: bool) -> bytes:
    return n.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


def encrypt(source: Reads, out: BinaryIO, key_id: int, key: bytes) -> int:
    """What `source` has, encrypted into `out`. Returns the size of the content."""
    header = _header(key_id, os.urandom(16))
    cipher = ObjectKey.of(header, key).cipher
    out.write(header)
    size, n = 0, 0
    piece = read_full(source, PIECE)
    while True:
        following = read_full(source, PIECE) if len(piece) == PIECE else b""
        last = not following
        out.write(cipher.encrypt(_nonce(n, last), piece, header))
        size += len(piece)
        if last:
            return size
        piece, n = following, n + 1


class Sealer(objects.Writer):
    """What arrives by pieces, encrypted as it comes into the writer of an object (queve_common.objects.Bucket.writer):
    the same format as `encrypt`, without the content nor its encryption ever being whole in memory or on disk. Its
    `size`, that of the content."""

    def __init__(self, out: objects.Writer, key_id: int, key: bytes):
        self._start(out, ObjectKey.of(_header(key_id, os.urandom(16)), key))

    @classmethod
    def with_key(cls, out: objects.Writer, key: ObjectKey) -> Sealer:
        """With the key of that object, which writes it once: another content with it would give both away."""
        self = cls.__new__(cls)
        self._start(out, key)
        return self

    def _start(self, out: objects.Writer, key: ObjectKey) -> None:
        self.out, self.header, self.cipher = out, key.header, key.cipher
        self.buffer, self.n = bytearray(), 0
        out.write(self.header)

    def _piece(self, piece, last: bool) -> None:
        self.out.write(self.cipher.encrypt(_nonce(self.n, last), piece, self.header))
        self.n += 1

    def write(self, data: bytes) -> None:
        self.size += len(data)
        self.buffer += data
        # A whole piece waits for what follows: the last one is encrypted as such.
        whole = (len(self.buffer) - 1) // PIECE
        if whole > 0:
            with memoryview(self.buffer) as view:
                for i in range(whole):
                    self._piece(bytes(view[i * PIECE:(i + 1) * PIECE]), False)
            del self.buffer[:whole * PIECE]

    def close(self) -> int:
        self._piece(bytes(self.buffer), True)
        self.buffer = bytearray()
        self.out.close()
        return self.size

    def abort(self) -> None:
        self.buffer = bytearray()
        self.out.abort()


def _decrypt(cipher: AESGCM, n: int, last: bool, sealed: bytes, header: bytes, name: str) -> bytes:
    try:
        return cipher.decrypt(_nonce(n, last), sealed, header)
    except InvalidTag as e:
        raise Unreadable(name) from e


def plain_size(sealed: int) -> int:
    """The size of the content of an encrypted object of this size."""
    body = sealed - HEADER
    pieces = max(1, -(-body // SEALED_PIECE))
    return body - TAG * pieces


def key_of(header: bytes) -> int:
    if len(header) < HEADER or not header.startswith(MAGIC):
        raise Unreadable("not an encrypted object")
    return struct.unpack(">Q", header[4:12])[0]


@contextlib.contextmanager
def sealed_file(data, key_id: int, key: bytes) -> Iterator[tuple[Path, int]]:
    """What is written (bytes, str, a path, a file or an upload of Django), encrypted in a temporary file while the
    block lasts: its path and the size of the content."""
    with tempfile.TemporaryDirectory(prefix="queve-seal-") as folder:
        path = Path(folder) / "sealed"
        with contextlib.ExitStack() as stack:
            if isinstance(data, str):
                source = io.BytesIO(data.encode())
            elif isinstance(data, (bytes, bytearray, memoryview)):
                source = io.BytesIO(bytes(data))
            elif isinstance(data, Path):
                source = stack.enter_context(data.open("rb"))
            elif hasattr(data, "temporary_file_path"):
                source = stack.enter_context(open(data.temporary_file_path(), "rb"))
            elif hasattr(data, "chunks"):
                source = _Chunks(data.chunks())
            else:
                source = data
            with path.open("wb") as out:
                size = encrypt(source, out, key_id, key)
        yield path, size


class _Chunks:
    """The chunks of an upload of Django as a file."""

    def __init__(self, chunks):
        self.chunks, self.buffer = iter(chunks), b""

    def read(self, n: int = -1) -> bytes:
        while n < 0 or len(self.buffer) < n:
            chunk = next(self.chunks, None)
            if chunk is None:
                break
            self.buffer += chunk
        if n < 0:
            n = len(self.buffer)
        found, self.buffer = self.buffer[:n], self.buffer[n:]
        return found


def check(inner, name: str, key: ObjectKey) -> int:
    """That what somebody else wrote in a bucket (or in anything with its size and open) is that object, whole: the size of its
    content; Unreadable if it is in clear, cut or of another key. Only its end is opened: a piece changed in the middle is
    found when it is read."""
    sealed = inner.size(name)
    if sealed is None:
        raise NotFound(name)
    if sealed < HEADER + TAG:
        raise Unreadable(name)
    last = (sealed - HEADER - 1) // SEALED_PIECE
    with inner.open(name, 0, HEADER - 1) as f:
        if read_full(f, HEADER) != key.header:
            raise Unreadable(name)
    with inner.open(name, HEADER + last * SEALED_PIECE, sealed - 1) as f:
        _decrypt(key.cipher, last, True, read_full(f, SEALED_PIECE), key.header, name)
    return plain_size(sealed)


class SealedBucket(Bucket):
    """A bucket of the store (or of an external store) whose objects are read decrypted: get, open (also a range of
    the content), size, local and exists; only to read. It gives no signed URLs (they would give the encrypted bytes). `key_by_id` gives the key of the data by its identifier (datakeys.keys.by_id in the Governance);
    the errors of `destroyed`, that its key was destroyed (KeyDestroyed)."""

    def __init__(self, inner: Bucket, key_by_id: Callable[[int], bytes], destroyed: tuple[type[BaseException], ...] = ()):
        self.inner, self.name = inner, inner.name
        self.key_by_id, self.destroyed = key_by_id, destroyed

    def object_key(self, name: str) -> ObjectKey:
        """The key of that object, for who has to read it without that of the data."""
        with self.inner.open(name, 0, HEADER - 1) as f:
            header = read_full(f, HEADER)
        key_id = key_of(header)
        try:
            found = self.key_by_id(key_id)
        except self.destroyed as e:
            raise KeyDestroyed(name) from e
        return ObjectKey.of(header, found)

    def check(self, name: str, key: ObjectKey) -> int:
        """That what somebody else wrote there is the object of `key`, whole (check, below)."""
        return check(self.inner, name, key)

    def _opened(self, name: str) -> tuple[AESGCM, bytes, int]:
        sealed = self.inner.size(name)
        if sealed is None:
            raise NotFound(name)
        if sealed < HEADER + TAG:
            raise Unreadable(name)
        key = self.object_key(name)
        return key.cipher, key.header, sealed

    def size(self, key: str) -> int | None:
        sealed = self.inner.size(key)
        return None if sealed is None else plain_size(sealed)

    def open(self, key: str, start: int | None = None, end: int | None = None) -> Readable:
        cipher, header, sealed = self._opened(key)
        total = plain_size(sealed)
        start = start or 0
        end = total - 1 if end is None else min(end, total - 1)
        return _Reader(self.inner, key, cipher, header, sealed, start, end)

    @contextlib.contextmanager
    def local(self, key: str) -> Iterator[Path]:
        """With its own name, which some of what reads it looks at."""
        with tempfile.TemporaryDirectory(prefix="queve-open-") as folder:
            path = Path(folder) / Path(key).name
            with self.open(key) as f, path.open("wb") as out:
                while chunk := f.read(PIECE):
                    out.write(chunk)
            yield path


class _Reader(io.RawIOBase):
    """The content of an encrypted object from `start` to `end` (both included), decrypted piece by piece."""

    def __init__(self, inner, name, cipher: AESGCM, header: bytes, sealed: int, start: int, end: int):
        super().__init__()
        self.cipher, self.header, self.name = cipher, header, name
        self.pieces = max(1, -(-(sealed - HEADER) // SEALED_PIECE))
        self.left = max(0, end - start + 1)
        self.n = start // PIECE
        self.skip = start - self.n * PIECE
        self.buffer = bytearray()
        self.stream = None
        # One without content has a piece too: its tag says that it was not cut there.
        self.nothing = sealed == HEADER + TAG
        if self.left or self.nothing:
            last = min(self.pieces - 1, max(end, 0) // PIECE)
            self.stream = inner.open(name, HEADER + self.n * SEALED_PIECE,
                                     min(sealed, HEADER + (last + 1) * SEALED_PIECE) - 1)

    def readable(self) -> bool:
        return True

    def _next_piece(self) -> bytes:
        sealed = read_full(cast(Reads, self.stream), SEALED_PIECE)
        piece = _decrypt(self.cipher, self.n, self.n == self.pieces - 1, sealed, self.header, self.name)
        self.n += 1
        return piece

    def read(self, size: int = -1) -> bytes:
        if self.nothing:
            self._next_piece()
            self.nothing = False
        while self.left and (size < 0 or len(self.buffer) < size):
            piece = self._next_piece()
            if self.skip:
                piece, self.skip = piece[self.skip:], 0
            piece = piece[:self.left]
            self.left -= len(piece)
            self.buffer += piece
        if size < 0:
            size = len(self.buffer)
        with memoryview(self.buffer) as view:
            found = bytes(view[:size])
        del self.buffer[:size]
        return found

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)

    def close(self) -> None:
        if self.stream is not None:
            self.stream.close()
            self.stream = None
        super().close()


# -- A file on disk, with its key ---------------------------------------------------------------------------------------------

class _File:
    """A file as the bucket of a _Reader."""

    def __init__(self, path: Path):
        self.path = path

    def open(self, name: str, start: int, end: int) -> Readable:
        return objects.file_range(self.path, start, end)


def open_object(inner, name: str, key: ObjectKey, sealed: int, start: int = 0, end: int | None = None) -> Readable:
    """The content of an encrypted object of `sealed` bytes, or a range of it (both ends included), for who has only its key: read of
    `inner` (anything with open(name, start, end)) and decrypted by pieces. Unreadable if it is not the object of that key, or, while
    it is read, if it was changed or cut."""
    if sealed < HEADER + TAG:
        raise Unreadable(name)
    with inner.open(name, 0, HEADER - 1) as f:
        if read_full(f, HEADER) != key.header:
            raise Unreadable(name)
    last = plain_size(sealed) - 1
    return _Reader(inner, name, key.cipher, key.header, sealed, start, last if end is None else min(end, last))


def sealed_size(plain: int) -> int:
    """The size of the encryption of a content of this size."""
    return HEADER + plain + TAG * max(1, -(-plain // PIECE))


def file_size(path: Path) -> int:
    """The size of the content of an encrypted file."""
    return plain_size(path.stat().st_size)


def open_file(path: Path, key: ObjectKey) -> io.RawIOBase:
    """The content of an encrypted file, decrypted by pieces as it is read: Unreadable if it is not that of `key`, or, while
    it is read, if it was changed or cut."""
    sealed = path.stat().st_size
    with path.open("rb") as f:
        header = f.read(HEADER)
    if header != key.header or sealed < HEADER + TAG:
        raise Unreadable("not the object of this key")
    return _Reader(_File(path), path.name, key.cipher, header, sealed, 0, plain_size(sealed) - 1)
