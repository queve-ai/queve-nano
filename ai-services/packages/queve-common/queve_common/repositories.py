"""The repositories of files (docs/design/software-architecture.md, 2.19): the stores, each
with its name, where queve keeps files and takes them from, besides its own (`queve`, that of OBJECTS_URL). And the reach of a
client: which of them it sees, and how.

    OBJECTS_REPOSITORIES     cpd=https://s3.cpd.example/queve?region=cpd, nfs=/repositories/nfs
    OBJECTS_REPOSITORY_KEYS  cpd:<access key>:<secret key>                       (a secret: never in a log nor in an error)
    OBJECTS_REACH            nfs=mount:/repositories/nfs, cpd=credential:https://s3.cpd.example/queve?region=cpd, queve=signed

The first two, of queve; the reach, of each client, in its order of preference, with its own keys in OBJECTS_REPOSITORY_KEYS. The
address of an S3 names its bucket (one for everything: a credential is of a bucket) and, if it has one, the address with which
its URLs are signed for those outside (`&signing=https://…`). The key of an object in a repository is `<bucket of queve>/<key>`,
in an S3 as in a folder.

**A folder says whose it is** (MARKER, which `manage.py repositories init` writes): one that is not mounted is an empty folder of
that machine, and what is written there nobody else sees. Without its marker, a folder does not answer."""

from __future__ import annotations

import functools
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit, urlunsplit

from . import objects

QUEVE = "queve"             # its own store, which every client reaches through queve
SIGNED, CREDENTIAL, MOUNT = "signed", "credential", "mount"
NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
MARKER = ".queve-repository"


class Invalid(ValueError):
    """The configuration does not say a repository or a reach. Never with its keys."""


@dataclass(frozen=True)
class Repository:
    name: str
    url: str = ""                                   # of an S3, without its bucket
    bucket: str = ""
    region: str = ""
    signing_url: str = ""                           # for who is outside the network of queve, if it is another
    folder: str = ""                                # or a folder
    access_key: str = field(default="", repr=False)
    secret_key: str = field(default="", repr=False)

    @property
    def kind(self) -> str:
        return "folder" if self.folder else "s3"

    @property
    def where(self) -> str:
        """For people, without its keys."""
        return self.folder or f"{self.url}/{self.bucket}"

    def store(self, timeout: int = 10) -> objects.Store:
        if self.folder:
            return objects.FolderStore(self.folder, shared=True)
        return objects.S3Store(self.url, self.access_key, self.secret_key, self.region, self.signing_url, attempts=2,
                               connect_timeout=timeout, read_timeout=120)


@dataclass(frozen=True)
class Way:
    """How a client reaches a repository. `repository`, as the client sees it (with its credential, or its mount)."""
    name: str
    how: str
    repository: Repository | None = None

    def __str__(self) -> str:
        return f"{self.name}={self.how}"


def entries(text: str) -> list[tuple[str, str]]:
    found = []
    for entry in re.split(r"[,\s]+", text.strip()):
        if entry:
            name, equal, value = entry.partition("=")
            if not equal or not value or not NAME.fullmatch(name):
                raise Invalid(f"a name and what it is, with =: «{name[:40]}»")
            found.append((name, value))
    return found


def _keys(text: str) -> dict[str, tuple[str, str]]:
    found = {}
    for n, entry in enumerate(re.split(r"[,\s]+", text.strip()) if text.strip() else [], 1):
        parts = entry.split(":")
        if len(parts) != 3 or not all(parts):
            raise Invalid(f"the keys number {n} of the repositories are not <name>:<access key>:<secret key>")
        found[parts[0]] = (parts[1], parts[2])
    return found


def _one(name: str, address: str, keys: dict[str, tuple[str, str]]) -> Repository:
    if address.startswith("/"):
        return Repository(name, folder=address.rstrip("/") or "/")
    parsed = urlsplit(address)
    bucket = parsed.path.strip("/")
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise Invalid(f"the repository {name}: a folder (/…) or the address of an S3 (https://…), without its keys")
    if not bucket or "/" in bucket:
        raise Invalid(f"the address of the repository {name} names its bucket: https://<server>/<bucket>")
    if name not in keys:
        raise Invalid(f"the repository {name} has no keys (OBJECTS_REPOSITORY_KEYS)")
    said = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
    if unknown := set(said) - {"region", "signing"}:
        raise Invalid(f"the repository {name}: it is not known what {', '.join(sorted(unknown))} is")
    return Repository(name, urlunsplit((parsed.scheme, parsed.netloc, "", "", "")), bucket, said.get("region", "us-east-1"),
                      said.get("signing", "").rstrip("/"), "", *keys[name])


@functools.lru_cache(maxsize=16)
def parse(text: str, keys: str = "") -> dict[str, Repository]:
    """The repositories of queve by their names; Invalid if it is not that."""
    found, known = {}, _keys(keys)
    for name, address in entries(text):
        if name == QUEVE or name in found:
            raise Invalid(f"the repository {name} is already there")
        found[name] = _one(name, address, known)
    return found


def parse_reach(text: str, keys: str = "") -> list[Way]:
    """The reach of a client, in its order; Invalid if it is not that."""
    found, known = [], _keys(keys)
    for name, value in entries(text):
        how, _, where = value.partition(":")
        if how == SIGNED and not where:
            way = Way(name, how)
        elif name != QUEVE and (how == MOUNT and where.startswith("/") or how == CREDENTIAL and where.startswith("http")):
            way = Way(name, how, _one(name, where, known))
        else:
            raise Invalid(f"the reach of {name}: signed, mount:/<folder> or credential:https://<server>/<bucket>")
        if str(way) in map(str, found):
            raise Invalid(f"the reach says {way} twice")
        found.append(way)
    return found


def said_reach(value) -> list[tuple[str, str]]:
    """What a client announces of its reach (a list of «<repository>=<how>»): each repository with how; Invalid if it is not that."""
    if not isinstance(value, list) or len(value) > 20 or not all(isinstance(v, str) for v in value):
        raise Invalid("the reach: a list of «<repository>=<how>»")
    found = []
    for entry in value:
        name, _, how = entry.partition("=")
        if not NAME.fullmatch(name) or how not in (SIGNED, CREDENTIAL, MOUNT):
            raise Invalid("the reach: a list of «<repository>=<how>»")
        found.append((name, how))
    return list(dict.fromkeys(found))


# -- Its marker, and what is not there --------------------------------------------------------------------------------

def is_folder_of(folder: str | Path, name: str) -> bool:
    """Whether that folder is the repository of that name, and not what is there when it is not mounted."""
    try:
        return (Path(folder) / MARKER).read_text(encoding="utf-8").strip() == name
    except (OSError, ValueError):
        return False


def mark_folder(folder: str | Path, name: str) -> None:
    path = Path(folder) / MARKER
    path.write_text(f"{name}\n", encoding="utf-8")
    path.chmod(0o644)


def said_of(error: BaseException) -> str:
    """What is said of a failure: its class and the code of S3, never its text (it may name the object or the address)."""
    response = getattr(error, "response", None)
    code = (response.get("Error") or {}).get("Code") if isinstance(response, dict) else ""
    return f"{type(error).__name__}{f' ({code})' if code else ''}"[:200]


class Guarded(objects.Wrapped):
    """A bucket of a repository, whose failures are Unavailable whatever its client raises (NotFound, and ValueError of a key that
    is not valid, stay); `failed` is told of each one."""

    def __init__(self, repository: Repository, store: objects.Store, name: str, failed: Callable[[str], None] = lambda e: None):
        self.repository, self.failed, self.name = repository, failed, name
        self.inner: objects.Bucket = store.bucket(name) if repository.folder else objects.Prefixed(store.bucket(repository.bucket), name)

    @classmethod
    def of_others(cls, repository: Repository, store: objects.Store) -> "Guarded":
        """What others leave in it, by the keys that they gave, only to read (objects.Foreign, in a folder). Its failures are not
        told: they may be of a file that somebody made unreadable on purpose, and queve would stop using the repository."""
        self = cls(repository, store, "")
        if repository.folder:
            self.inner = objects.Foreign(repository.folder)
        return self

    def unavailable(self, error: BaseException) -> objects.Unavailable:
        why = said_of(error)
        self.failed(why)
        return objects.Unavailable(f"the repository {self.repository.name}: {why}")

    def _asked(self) -> None:
        if self.repository.folder and not is_folder_of(self.repository.folder, self.repository.name):
            self.failed("NotMounted")
            raise objects.Unavailable(f"the repository {self.repository.name}: its folder has no {MARKER} with its name")

    def _ask(self, method: str, *args) -> Any:
        self._asked()
        try:
            found = super()._ask(method, *args)
            return list(found) if method == "list" else found
        except (objects.NotFound, ValueError):
            raise
        except Exception as e:  # noqa: BLE001 - any failure of the repository is that it does not answer
            raise self.unavailable(e) from None

    def open(self, key: str, start: int | None = None, end: int | None = None) -> objects.Readable:
        return _Stream(self, super().open(key, start, end))

    def writer(self, key: str, headers: dict[str, str] | None = None) -> objects.Writer:
        return _Writing(self, super().writer(key, headers))


class _Stream:
    """What is read of a repository: one that stops answering halfway is Unavailable too."""

    def __init__(self, bucket: Guarded, stream: objects.Readable):
        self.bucket, self.stream = bucket, stream

    def read(self, n: int = -1) -> bytes:
        try:
            return self.stream.read(n)
        except Exception as e:  # noqa: BLE001
            raise self.bucket.unavailable(e) from None

    def close(self) -> None:
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _Writing(objects.Writer):
    """What is written in a repository by pieces: NotWritten, as in any store, and it is told."""

    def __init__(self, bucket: Guarded, out: objects.Writer):
        self.bucket, self.out = bucket, out

    @property
    def size(self) -> int:
        return self.out.size

    def write(self, data: bytes) -> None:
        try:
            self.out.write(data)
        except objects.NotWritten as e:
            self.bucket.failed(str(e))
            raise

    def close(self) -> int:
        try:
            return self.out.close()
        except objects.NotWritten as e:
            self.bucket.failed(str(e))
            raise

    def abort(self) -> None:
        self.out.abort()


def probe(repository: Repository, store: objects.Store) -> str:
    """Whether it answers now: "", or what is said of its failure."""
    try:
        if repository.folder:
            return "" if is_folder_of(repository.folder, repository.name) else "NotMounted"
        store.probe(repository.bucket)
        return ""
    except Exception as e:  # noqa: BLE001
        return said_of(e)
