"""What is large, read and written without having it whole in memory (docs/design/software-architecture.md, 2.3): what the door does
with the body of a request and with an answer, and the executors with the input of a part.

    spool = Spool(memory, folder, reserve)      what arrives: in memory up to `memory` bytes and, from there on, on disk
    spool.write(data)                           NoRoom if the disk does not take it
    spool.read_at(start, n), spool.section()    any piece of it; as a file that can be read and sought, on its own
    spool.close()                               nothing is left of it
    edited(spool, [(start, end, new)…])         it with some pieces changed (Joined): blocks(), size; nothing is copied

**On disk, in a file without a name** (TemporaryFile, O_TMPFILE): no other process can open it, and the kernel frees it when
it is closed or when its process dies, whatever the way: there is nothing to clean. What was written is the content of a
person: it never goes to a log.

Only the standard library. A spool is used by one request, in the thread of its loop and in those that it asks for the disk:
its lock keeps a write that was left half done (its request was cancelled) from touching the file of another one."""

from __future__ import annotations

import errno
import io
import os
import tempfile
import threading
from collections.abc import Iterator, Sequence

BLOCK = 1024 * 1024


class NoRoom(Exception):
    """The disk does not take what arrives (or would be left with less than the reserve): nothing is left of it."""


class Spool:
    def __init__(self, memory: int, folder: str | None = None, reserve: int = 0):
        """`reserve`: the bytes that have to stay free in the disk of `folder`, which others write too."""
        self.memory, self.folder, self.reserve = memory, folder, reserve
        self.size, self.kept, self.file, self.closed = 0, bytearray(), None, False
        self.lock = threading.Lock()

    @classmethod
    def of(cls, data: bytes) -> Spool:
        found = cls(len(data))
        found.kept, found.size = data, len(data)
        return found

    @property
    def on_disk(self) -> bool:
        return self.file is not None

    def holds(self, n: int) -> bool:
        """Whether `n` more bytes stay in memory: then write() does not touch the disk."""
        return self.file is None and self.size + n <= self.memory

    def write(self, data) -> None:
        with self.lock:
            if self.closed:
                raise ValueError("a spool that is closed")
            if self.holds(len(data)):
                self.kept += data
            else:
                self._to_disk(data)
            self.size += len(data)

    def _to_disk(self, data) -> None:
        try:
            if self.file is None:
                self.file = tempfile.TemporaryFile(dir=self.folder, buffering=0)
                kept, self.kept = self.kept, bytearray()
                self._put(kept)
            self._put(data)
        except OSError as e:
            if e.errno in (errno.ENOSPC, errno.EDQUOT, errno.EFBIG):
                raise NoRoom("the disk is full") from None
            raise

    def _put(self, data) -> None:
        if self.reserve:
            free = os.statvfs(self.file.fileno())
            if free.f_bavail * free.f_frsize < self.reserve + len(data):
                raise NoRoom("the disk is almost full")
        rest = memoryview(data)
        while rest:
            rest = rest[self.file.write(rest):]

    def read_at(self, start: int, n: int) -> bytes:
        with self.lock:
            if self.closed:
                raise ValueError("a spool that is closed")
            if self.file is None:
                return bytes(self.kept[start:start + n])
            found = b""
            while n > 0 and (piece := os.pread(self.file.fileno(), n, start)):
                found = found + piece if found else piece
                start, n = start + len(piece), n - len(piece)
            return found

    def section(self, start: int = 0, end: int | None = None) -> Section:
        return Section(self, start, self.size if end is None else end)

    def blocks(self, start: int = 0, end: int | None = None) -> Iterator[bytes]:
        end = self.size if end is None else end
        while start < end and (piece := self.read_at(start, min(BLOCK, end - start))):
            start += len(piece)
            yield piece

    def find(self, what: bytes, start: int = 0) -> int:
        """Where `what` is from `start` on, or -1: read by blocks."""
        if self.file is None and not self.closed:
            return self.kept.find(what, start)
        while start < self.size:
            piece = self.read_at(start, BLOCK + len(what) - 1)
            at = piece.find(what)
            if at >= 0:
                return start + at
            start += BLOCK
        return -1

    def close(self) -> None:
        with self.lock:
            self.closed, self.kept = True, bytearray()
            if self.file is not None:
                self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Section(io.RawIOBase):
    """The bytes from `start` to `end` (not included) of a spool, or of anything with read_at(start, n), as a file of its own:
    with its position, so that several are read at once."""

    def __init__(self, source, start: int, end: int):
        super().__init__()
        self.source, self.start, self.end, self.at = source, start, max(start, end), start

    @property
    def size(self) -> int:
        return self.end - self.start

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        found = self.source.read_at(self.at, min(len(buffer), self.end - self.at))
        buffer[:len(found)] = found
        self.at += len(found)
        return len(found)

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        base = {os.SEEK_SET: self.start, os.SEEK_CUR: self.at, os.SEEK_END: self.end}[whence]
        self.at = min(max(base + offset, self.start), self.end)
        return self.at - self.start

    def tell(self) -> int:
        return self.at - self.start

    def blocks(self) -> Iterator[bytes]:
        start = self.start
        while start < self.end and (piece := self.source.read_at(start, min(BLOCK, self.end - start))):
            start += len(piece)
            yield piece


class OnDisk:
    """A file with a path as the source of its sections (read_at): the input of a part, whose files follow its first line."""

    def __init__(self, path):
        self.file = open(path, "rb", buffering=0)
        self.size = os.fstat(self.file.fileno()).st_size

    def read_at(self, start: int, n: int) -> bytes:
        return os.pread(self.file.fileno(), n, start)

    def section(self, start: int = 0, end: int | None = None) -> Section:
        return Section(self, start, self.size if end is None else end)

    def close(self) -> None:
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Joined:
    """Some pieces one after another, bytes and sections, as a body: nothing is read until it is sent (blocks)."""

    def __init__(self, pieces: list):
        self.pieces = [p for p in pieces if (p.size if isinstance(p, Section) else len(p))]

    @property
    def size(self) -> int:
        return sum(p.size if isinstance(p, Section) else len(p) for p in self.pieces)

    @property
    def on_disk(self) -> bool:
        return any(isinstance(p, Section) and getattr(p.source, "on_disk", True) for p in self.pieces)

    def blocks(self) -> Iterator[bytes]:
        for piece in self.pieces:
            if isinstance(piece, Section):
                yield from piece.blocks()
            else:
                yield bytes(piece)

    def whole(self) -> bytes:
        return b"".join(self.blocks())


def edited(source, edits: Sequence[tuple[int, int, object]]) -> Joined:
    """`source` with each (start, end) changed for its new content: bytes, a Section, or a list of them."""
    found, at = [], 0
    for start, end, new in sorted(edits, key=lambda e: e[0]):
        found.append(source.section(at, start))
        found += new if isinstance(new, list) else [new]
        at = end
    return Joined([*found, source.section(at)])
