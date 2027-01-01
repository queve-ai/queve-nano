"""The reach of a process of services that runs in another machine than queve (docs/design/software-architecture.md, 2.19;
docs/service-development-guide.md, 13.10): which repositories of files it gets to by itself, and how, as its environment says
(OBJECTS_REACH, in its order of preference; queve_common.repositories, the same as a machine that runs parts).

    nfs=mount:/repositories/nfs                    a folder that it has mounted
    cpd=credential:https://<server>/<bucket>       an S3, with a credential of its own (OBJECTS_REPOSITORY_KEYS)
    queve=signed, cpd=signed                       the signed URLs that queve gives it for each file

QueveFile.open asks queve where the file is, saying the reach (GET /internal/v1/files/{file}/location), and reads it from there,
decrypted here with the key of that file and no other. **queve decides which files,** the same that it gives by itself (/content);
the reach is only how the bytes come. A process without a reach (those of the machine of queve) asks nothing: by /content.

**A way that fails is not the end of the reading:** it goes on where it was by the next one and, at the end, by queve; and one that
does not work rests for a while. What was read is right in any case: each piece is checked before it is given.

**What opens a file is in no log nor error of here:** neither its signed URL nor its key; of a failure, its class."""

from __future__ import annotations

import base64
import logging
import threading
import time

from queve_common import objects, repositories, sealing

log = logging.getLogger("queve_service.reach")
FORMAT = "queve-sealed-1"
# How long a way that did not work is not tried.
REST_SECONDS = 60


class Reach:
    def __init__(self, ways: list[repositories.Way], *, verify: bool | str = True, clock=time.monotonic):
        """`verify`: whether the certificate of the published store of queve is checked, or the file of its CA."""
        self.ways = {str(way): way for way in ways}
        self.verify, self.clock = verify, clock
        self.resting: dict[str, float] = {}
        self.stores: dict[str, objects.Store] = {}
        self.lock = threading.Lock()

    @classmethod
    def from_text(cls, text: str, keys: str = "", *, ca_file: str = "") -> Reach | None:
        """That of the environment, or None if it says none; repositories.Invalid if it is not one, without its keys."""
        ways = repositories.parse_reach(text or "", keys or "")
        return cls(ways, verify=ca_file or True) if ways else None

    def said(self) -> list[str]:
        """What it says to queve: its ways that are not resting."""
        with self.lock:
            return [name for name in self.ways if self.resting.get(name, 0) <= self.clock()]

    def rest(self, name: str) -> None:
        with self.lock:
            self.resting[name] = self.clock() + REST_SECONDS

    def bucket(self, name: str, way: dict, location: dict, sealed: int) -> tuple[objects.Bucket, str]:
        """Where a way of a file leads: a bucket to read, and its key there."""
        if way["how"] == repositories.SIGNED:
            from .downloads import signed

            # Only the store of queve may have a certificate of the CA of queve.
            found, key = signed(way["url"], sealed, self.verify if way["repository"] == repositories.QUEVE else True), ""
        else:
            repository = self.ways[name].repository
            with self.lock:
                if name not in self.stores:
                    self.stores[name] = repository.store()
                store = self.stores[name]
            of, _, key = way["key"].partition("/")
            found = repositories.Guarded(repository, store, of)
        return (objects.Checked(found, base64.b64decode(location["digests"])) if location.get("digests") else found), key


def opened(file, start: int | None, end: int | None, by_queve):
    """The content of `file` (files.QueveFile), or a range of it (both ends included), by the reach of its connection;
    `by_queve(start, end)`, by queve, for what no way gives. NotFound if queve does not have it for this service."""
    from .connection import INTERNAL
    from .errors import Unavailable

    reach = file.connection.reach
    said = reach.said()
    if not said:
        return by_queve(start, end)
    try:
        answer = file.connection.send("internal", "GET", f"{file.connection.internal}{INTERNAL}/files/{file.id}/location",
                                      headers=file.connection.process_headers(), params={"reach": ",".join(said)})
    except Unavailable:
        return by_queve(start, end)         # which says it, if it goes on
    if answer.status_code == 404:
        raise objects.NotFound(file.id)
    if answer.status_code != 200:
        return by_queve(start, end)
    try:
        found = answer.json()
        size, key = int(found["bytes"]), sealing.ObjectKey.from_text(found["key"])
        ways = [(f"{way['repository']}={way['how']}", way) for way in found["ways"]]
        known = found["format"] == FORMAT
    except (ValueError, KeyError, TypeError):
        known = False
    first, last = start or 0, size - 1 if known and end is None else end
    if not known or first > last or first >= size > 0:
        return by_queve(start, end)         # a range that is not in the file: queve says it
    return Stream(reach, [w for w in ways if w[0] in said], found, key, first, min(last, size - 1), by_queve)


class Stream:
    """The content as it is read, by the first way that gives it: read, close, a with block."""

    def __init__(self, reach: Reach, ways: list[tuple[str, dict]], location: dict, key: sealing.ObjectKey, start: int, end: int,
                 by_queve):
        self.reach, self.ways, self.location, self.key = reach, ways, location, key
        self.at, self.end, self.by_queve = start, end, by_queve
        self.sealed = sealing.sealed_size(int(location["bytes"]))
        self.name, self.stream = "", None
        self._open()

    def _open(self) -> None:
        while self.ways:
            self.name, way = self.ways.pop(0)
            try:
                where, key = self.reach.bucket(self.name, way, self.location, self.sealed)
                self.stream = sealing.open_object(where, key, self.key, self.sealed, self.at, self.end)
                return
            except Exception as e:  # noqa: BLE001 - whatever it is, there is another way
                self._failed(e)
        self.name = ""
        # Nothing to ask for in an empty file.
        self.stream = self.by_queve(self.at or None, None if self.end + 1 >= int(self.location["bytes"]) else self.end)

    def _failed(self, error: Exception) -> None:
        # Its text may have the address, or the name of the object.
        log.warning("a file does not come by %s (%s): another way", self.name, type(error).__name__)
        if not isinstance(error, objects.NotFound):         # nor what is not that file: the way works
            self.reach.rest(self.name)
        self._leave()

    def _leave(self) -> None:
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception as e:  # noqa: BLE001 - it had failed
                log.debug("a way does not close: %s", type(e).__name__)
            self.stream = None

    def _some(self, n: int) -> bytes:
        while True:
            try:
                data = self.stream.read(n)
                if not data and self.at <= self.end and self.name:
                    raise objects.Unavailable("cut")
            except Exception as e:  # noqa: BLE001
                if not self.name:               # queve: what it says
                    raise
                self._failed(e)
                self._open()
                continue
            self.at += len(data)
            return data

    def read(self, n: int = -1) -> bytes:
        """`n` bytes, or fewer only at the end."""
        found = bytearray()
        while n is None or n < 0 or len(found) < n:
            data = self._some(objects.COPY_CHUNK if n is None or n < 0 else n - len(found))
            if not data:
                break
            found += data
        return bytes(found)

    def close(self) -> None:
        self._leave()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
