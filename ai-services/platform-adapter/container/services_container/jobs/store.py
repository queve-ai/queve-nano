"""The content of the files: a folder where each one is sealed with the key of the data of its person in its project (vault.py), in the
format of queve (queve_common.sealing). Nobody but this process reads them.

    <project>/<person>/jobs/<job>/input/…, parts/…, result/…      those of a job, by their names
    <project>/<person>/jobs/<job>/lines/<part>/<n>                the answers of a part that is not whole yet (batch.py)
    <project>/<person>/files/<file>                               a file of the person

What arrives is written as it comes, never whole in memory; what is too large, or does not fit in the room of its person in the
project, is refused and nothing is left of it."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

import httpx
from queve_common import objects, sealing
from queve_common.texts import Texts
from queve_service.errors import QueveError

from vault import Vault

t = Texts(Path(__file__).resolve().parents[1])

BLOCK = 1024 * 1024
FOLDERS = ("input", "parts", "result")
MB = 1024 * 1024
RANGE = re.compile(r"bytes=([0-9]{0,18})-([0-9]{0,18})")


def check_name(name: str, *, folder: bool = False) -> str:
    """The name of a file of a job: under input/, parts/ or result/, without "." nor ".."; or, with `folder`, one of those or below."""
    parts = name.split("/")
    if (len(parts) < 2 and not folder) or parts[0] not in FOLDERS or any(p in ("", ".", "..") for p in parts) or "\\" in name or len(name) > 300:
        raise QueveError(400, t("The name of a file of a job is input/…, parts/… or result/…: «{0}».", name[:100]), "invalid_body")
    return name


def _folder(subject: str) -> str:
    return hashlib.sha256(subject.encode()).hexdigest()[:32]


class Store:
    def __init__(self, folder: Path, vault: Vault, file_mb: int, room_mb: int):
        self._vault, self._file, self._room = vault, file_mb * MB, room_mb * MB
        self._folder = folder / "files"
        self._raw = objects.FolderStore(folder).bucket("files")
        self._sealed = sealing.SealedBucket(self._raw, self._key)

    def _key(self, key_id: int) -> bytes:
        owner = self._vault.owner_of(key_id)
        if owner is None:
            raise objects.NotFound("the key of a file")
        return self._vault.key_of(*owner)[1]

    @staticmethod
    def of_person(owner) -> str:
        """The folder of the person of a job or of a file in its project."""
        return f"{owner.project}/{_folder(owner.subject)}"

    def projects(self) -> list[str]:
        return [folder.name for folder in self._folder.iterdir() if folder.is_dir()] if self._folder.is_dir() else []

    def forget(self, project: str = "", subject: str = "") -> None:
        """All that there is of a project, or of a person in every one."""
        for prefix in [project] if project else [f"{one}/{_folder(subject)}" for one in self.projects()]:
            self._raw.delete_prefix(prefix)

    def of_job(self, job) -> str:
        return f"{self.of_person(job)}/jobs/{job.id}"

    def of_file(self, file) -> str:
        return f"{self.of_person(file)}/files/{file.id}"

    def write(self, owner, key: str, blocks: Iterable[bytes], *, counted: bool = True) -> tuple[int, str]:
        """A file of `owner` (a job or a file: its person in its project), from its pieces: its size and its SHA-256. `counted`:
        whether it has to fit in the room; an answer of a part does when they are joined (counting takes looking at all)."""
        room = self._room - (self._taken(self.of_person(owner)) if counted else 0)
        found = hashlib.sha256()
        with sealing.Sealer(self._raw.writer(key), *self._vault.key_of(owner.project, owner.subject)) as out:
            for block in blocks:
                if out.size + len(block) > self._file:
                    raise QueveError(413, t("A file has {0} MB at most.", self._file // MB), "file_too_large")
                if out.size + len(block) > room:
                    raise QueveError(413, t("It does not fit: your files in this project fill the {0} MB that you have here. They are "
                                            "deleted by themselves when they expire.", self._room // MB), "no_room")
                found.update(block)
                out.write(block)
        return out.size, found.hexdigest()

    def _taken(self, prefix: str) -> int:
        while True:
            try:
                return self._raw.total(prefix)
            except FileNotFoundError:           # one was deleted while they were counted
                continue

    def copy(self, source: str, key: str) -> None:
        """Of the same person in the same project: sealed as it is."""
        self._raw.copy(source, key)

    def open(self, key: str, start: int | None = None, end: int | None = None):
        return self._sealed.open(key, start, end)

    def read(self, key: str) -> bytes:
        with self.open(key) as f:
            return b"".join(blocks_of(f))

    def size(self, key: str) -> int | None:
        return self._sealed.size(key)

    def names(self, prefix: str) -> list[str]:
        """The files under a folder, by their names in it."""
        return [entry.key[len(prefix) + 1:] for entry in self._raw.list(prefix)]

    def delete(self, prefix: str) -> None:
        self._raw.delete_prefix(prefix)

    def delete_file(self, key: str) -> None:
        self._raw.delete(key)

    def answer(self, key: str, asked: str = "", content_type: str = "application/octet-stream", name: str = "", *,
               part: bool = False) -> httpx.Response:
        """A file, whole or the range that is asked (the header Range), by pieces. 404 if it is not there. `part`: that range is a file of its
        own for who asks, and it is said so."""
        size = self.size(key)
        if size is None:
            raise QueveError(404, t("That file does not exist."), "not_found")
        # What somebody uploaded, or a model gave, never runs as a page of here, whatever type it says.
        headers = {"Content-Type": content_type, "Accept-Ranges": "bytes", "X-Content-Type-Options": "nosniff",
                   "Content-Security-Policy": "default-src 'none'; sandbox", "Cache-Control": "private, no-store"}
        if name:
            headers["Content-Disposition"] = disposition(name)
        start, end, status = 0, size - 1, 200
        if asked and (found := range_of(asked, size)) is not None:
            if not found:
                raise QueveError(416, t("The file has {0} bytes: that range is outside it.", size), "invalid_range",
                                 headers={"Content-Range": f"bytes */{size}"})
            start, end = found
            if not part:
                status, headers["Content-Range"] = 206, f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(end - start + 1)
        return httpx.Response(status, headers=headers, stream=Pieces(self.open(key, start, end) if size else None))


class Pieces(httpx.SyncByteStream):
    def __init__(self, source):
        self._source = source

    def __iter__(self) -> Iterator[bytes]:
        return blocks_of(self._source) if self._source else iter(())

    def close(self) -> None:
        if self._source:
            self._source.close()


def blocks_of(source) -> Iterator[bytes]:
    while block := source.read(BLOCK):
        yield block


def range_of(header: str, size: int) -> tuple[int, int] | tuple[()] | None:
    """The first and the last byte that a header Range asks; () if it is out of the file, None if it is not one that is served."""
    found = RANGE.fullmatch(header.strip())
    if not found or found.groups() == ("", ""):
        return None
    first, last = found.groups()
    if not first:
        start, end = max(size - int(last), 0), size - 1
        return (start, end) if int(last) and size else ()
    start, end = int(first), min(int(last), size - 1) if last else size - 1
    if last and int(last) < start:
        return None
    return (start, end) if start < size else ()


def disposition(name: str) -> str:
    from django.utils.http import content_disposition_header

    return content_disposition_header(True, name) or "attachment"
