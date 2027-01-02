"""The own files of a service of the SDK (docs/service-development-guide.md, 13.3; docs/design/software-architecture.md, 2.3):
the service owns them, in a bucket of its own in the store of objects (`service-<name>`), each one under the prefix of
its project (`projects/<project>/…`), sealed in its process with the key of the data of its owner (the project, or a
person in it), which queve gives it (datakeys.py), in the format of the Governance (queve_common.sealing): what one
seals, the other opens. It deletes them itself when it receives project.deleting (delete_project), and what a project
takes is what is under its prefix (total).

    files = service.files
    files.save(project, "uploads/a.jsonl", data, subject=…) -> the size of the content (bytes, str, a path, a file
                                                                or an upload of Django); Unavailable without a key
    files.read(project, path) -> bytes                       NotFound if it is not there or cannot be read (its key
    files.open(project, path, start, end) -> a stream          was destroyed: its project or its person were deleted)
    files.size(project, path), files.exists(project, path)
    files.delete(project, path), files.delete_project(project) -> how many
    files.total(project) -> the bytes kept of a project (sealed)
    files.response(project, path, content_type=…, filename=…) -> a FileResponse of Django, by pieces

**What queve has** (Remote, below) is another thing, which the service reads from queve by pieces, by its reference: a file of
queve (QueveFile, `file-…`), given to its `order` or of the person who calls (ctx.files: PersonFiles); a file of one of its jobs
(JobFile: `call.output`, `jobs.outputs`) and the result of a job (JobResult). **For a program out of queve,** with a key of API:
`download`, a file of queve on its disk, straight from the store if it may (downloads.py).

**The store:** that of queve in the services host (OBJECTS_URL, OBJECTS_REGION), with the key of the service, which opens
its bucket and no other (OBJECTS_SERVICE_KEYS: {service: (identifier, secret)}; queve makes both when it starts,
config/objects/service-keys.py). A process that runs elsewhere, with a store of its own, gives its key
(OBJECTS_ACCESS_KEY, OBJECTS_SECRET_KEY). Alone and in the tests, a folder (STANDALONE_OBJECTS, or one of the temporary
folder; the fixture queve gives each test its own).
"""

from __future__ import annotations

import functools
import os
import re
import tempfile

from queve_common import objects
from queve_common.objects import NotFound
from queve_common.texts import texts_of

from .downloads import download  # noqa: F401 - for who uses it from here

t = texts_of(__file__)

PREFIX = "projects"


def bucket_name(service: str) -> str:
    """The bucket of a service: names of S3 have no `_`."""
    return "service-" + re.sub(r"[^a-z0-9-]", "-", service.lower())


@functools.cache
def _connect(url: str, access_key: str, secret_key: str, region: str) -> objects.Store:
    return objects.connect(url, access_key, secret_key, region)


def default_store(service: str) -> objects.Store:
    """The store of a service in this process: that of queve where it runs in it (GOVERNANCE_URL), or a folder."""
    from django.conf import settings

    if getattr(settings, "GOVERNANCE_URL", "") and getattr(settings, "OBJECTS_URL", ""):
        access_key, secret_key = getattr(settings, "OBJECTS_SERVICE_KEYS", {}).get(service) or (
            getattr(settings, "OBJECTS_ACCESS_KEY", ""), getattr(settings, "OBJECTS_SECRET_KEY", ""))
        return _connect(settings.OBJECTS_URL, access_key, secret_key, getattr(settings, "OBJECTS_REGION", "garage"))
    folder = getattr(settings, "STANDALONE_OBJECTS", "") or os.path.join(tempfile.gettempdir(), "queve-objects")
    return _connect(folder, "", "", "")


def _check(project: str, path: str) -> str:
    if not project or "/" in project or not path or path.startswith("/") or ".." in path.split("/"):
        raise ValueError(f"a file of a project: its identifier and a relative path ({project!r}, {path!r})")
    return f"{PREFIX}/{project}/{path}"


class Files:
    """The files of a service, in its own bucket, sealed with the keys of the data of its connection."""

    def __init__(self, connection, store: objects.Store | None = None):
        self.connection = connection
        self.store = store
        self.name = bucket_name(connection.service)
        self._ensured = False

    @property
    def raw(self) -> objects.Bucket:
        """The bucket as it is: what it has is sealed."""
        store = self.store or getattr(self.connection, "objects", None) or default_store(self.connection.service)
        if not self._ensured:
            store.ensure_bucket(self.name)
            self._ensured = True
        return store.bucket(self.name)

    def _sealed(self):
        from queve_common import sealing

        from .datakeys import KeyGone

        return sealing.SealedBucket(self.raw, self.connection.keys.by_id, destroyed=(KeyGone,))

    def save(self, project: str, path: str, data, *, subject: str = "") -> int:
        from queve_common import sealing

        from .errors import Unavailable

        key = _check(project, path)
        found = self.connection.keys.for_owner(project, subject)
        if found is None:
            raise Unavailable(t("queve does not give the key of the data of that project now: nothing is saved without encryption."),
                              "data_key_unavailable")
        with sealing.sealed_file(data, *found) as (sealed, size):
            self.raw.put(key, sealed)
        return size

    def open(self, project: str, path: str, start: int | None = None, end: int | None = None):
        return self._sealed().open(_check(project, path), start, end)

    def read(self, project: str, path: str) -> bytes:
        return self._sealed().get(_check(project, path))

    def size(self, project: str, path: str) -> int | None:
        return self._sealed().size(_check(project, path))

    def exists(self, project: str, path: str) -> bool:
        return self.size(project, path) is not None

    def delete(self, project: str, path: str) -> None:
        self.raw.delete(_check(project, path))

    def delete_project(self, project: str) -> int:
        if not project or "/" in project:
            raise ValueError(f"a project: its identifier ({project!r})")
        return self.raw.delete_prefix(f"{PREFIX}/{project}/")

    def total(self, project: str) -> int:
        return self.raw.total(f"{PREFIX}/{project}/")

    def response(self, project: str, path: str, *, content_type: str = "application/octet-stream",
                 filename: str = ""):
        """A FileResponse of Django with its content, read by pieces (NotFound before it starts)."""
        from django.http import FileResponse

        stream = self.open(project, path)
        return FileResponse(stream, content_type=content_type, as_attachment=bool(filename),
                            filename=filename or os.path.basename(path))


# -- What queve has, by its reference ----------------------------------------------------------------------------------

class Remote:
    """Something that queve has and the service reads by pieces, never whole in memory unless it asks for it:

        file.open(start=None, end=None) -> a stream (read, close, a with block): all of it, or a range (ends included)
        with file.local() as path: …        a temporary file on disk with it (for ffprobe, PyAV, zipfile), removed after
        file.read() -> bytes                all of it, in memory: only for what is small
        file.response(request) -> the answer of a view with it, by pieces and with the Range of the request
    """

    connection, name, size, content_type = None, "", 0, ""

    def _asked(self) -> tuple[str, str, dict]:
        """The request that gives it: its kind (Connection.stream), its address and its headers."""
        raise NotImplementedError

    def open(self, start: int | None = None, end: int | None = None) -> Stream:
        """NotFound if queve does not have it for this service (expired, or not of it)."""
        return Stream(self, f"bytes={start or 0}-{'' if end is None else end}" if start is not None or end is not None else "")

    def read(self) -> bytes:
        with self.open() as f:
            return f.read()

    def local(self):
        """A temporary file on disk with its content, while the block lasts."""
        import contextlib
        import shutil
        from pathlib import Path

        @contextlib.contextmanager
        def made():
            fd, name = tempfile.mkstemp(prefix="queve-file-", suffix=os.path.splitext(self.name)[1][:16])
            try:
                with os.fdopen(fd, "wb") as out, self.open() as src:
                    shutil.copyfileobj(src, out, objects.COPY_CHUNK)
                yield Path(name)
            finally:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(name)

        return made()

    def response(self, request=None, *, content_type: str = "", filename: str = "", attachment: bool = True):
        """It as the answer of a view of Django, by pieces: whole, or the range that `request` asks (206), as queve gives it.
        NotFound before it starts; a range out of it, Refused 416. Whatever type it says, a browser that opens it does not run it as a
        page of queve, at whose address the service is."""
        from django.http import FileResponse

        stream = Stream(self, request.headers.get("Range", "") if request is not None else "")
        answer = FileResponse(stream, content_type=content_type or self.content_type or "application/octet-stream",
                              as_attachment=attachment, filename=filename or os.path.basename(self.name))
        answer.block_size, answer.status_code = 256 * 1024, stream.status
        answer["Content-Security-Policy"], answer["X-Content-Type-Options"] = "default-src 'none'; sandbox", "nosniff"
        for name in ("Content-Length", "Content-Range", "Accept-Ranges"):
            if name in stream.headers:
                answer[name] = stream.headers[name]
        return answer


class QueveFile(Remote):
    """A file of queve (`file-…`) that the service gets by its reference, never its bytes (docs/service-development-guide.md,
    13.4): in `files` of the `order` of a type (a file uploaded to POST /api/queve/v1/jobs, or named there by its
    file_id), with its name, its size, its type and its SHA-256, which it reads with the credential of its process (GET
    /internal/v1/files/{file}/content, or straight from its repository: open); or a file of the person who calls (ctx.files), which it reads on their behalf. It
    orders a job with it as it is: `jobs.create(inputs={"input/source": file})` gives its reference, which queve links into the
    job without the bytes going through the service again."""

    def __init__(self, connection, id: str, name: str = "", size: int = 0, content_type: str = "", sha256: str = "",
                 api=None):
        self.connection, self.id, self.name, self.size = connection, id, name, int(size or 0)
        self.content_type, self.sha256 = content_type, sha256
        self.api = api          # that of the person whose file it is (ctx.files); None: one given to the service

    @classmethod
    def from_json(cls, connection, given: dict) -> QueveFile:
        return cls(connection, str(given["id"]), str(given.get("name") or ""), int(given.get("size") or 0),
                   str(given.get("content_type") or ""), str(given.get("sha256") or ""))

    def as_json(self) -> dict:
        return {"id": self.id, "name": self.name, "size": self.size, "content_type": self.content_type,
                "sha256": self.sha256}

    def open(self, start: int | None = None, end: int | None = None):
        """In a process that runs in another machine and says its reach (OBJECTS_REACH), one given to the service comes straight from
        its repository, if it gets there (reach.py); by queve if not."""
        if self.api is None and self.connection.reach is not None:
            from . import reach

            return reach.opened(self, start, end, super().open)
        return super().open(start, end)

    def __repr__(self) -> str:
        return f"QueveFile({self.id!r}, {self.name!r}, {self.size})"

    def _asked(self) -> tuple[str, str, dict]:
        from .connection import INTERNAL

        if self.api is not None:
            return "files", f"{self.connection.internal}{FILES}/{self.id}/content", self.api.headers()
        return "internal", f"{self.connection.internal}{INTERNAL}/files/{self.id}/content", self.connection.process_headers()


class LocalFile:
    """A file that is only in a donated GPU, by its reference (`runner://<runner>/<folder>/<path>`; docs/design/custom-services.md, 2.14),
    as the person wrote it: `jobs.create(inputs={"input/source": LocalFile(ref)})`. Neither the service nor queve ever has it: only the
    part whose `input_path` is that one reads it, in that runner. queve says if the person may name it (404 local_data_not_found)."""

    def __init__(self, ref: str):
        from queve_common import local_data

        self.ref = str(local_data.parse(ref))       # ValueError if it is not a reference

    def __repr__(self) -> str:
        return "LocalFile(…)"


class JobFile(Remote):
    """A file of a job of the service (GET /jobs/{id}/files/{name}): the output of a part (`call.output`, `jobs.outputs`), an
    input or a result, read with the credential of its process."""

    def __init__(self, api, job_id: str, name: str):
        self.api, self.job_id, self.name = api, job_id, name
        self.connection = api.connection

    def __repr__(self) -> str:
        return f"JobFile({self.job_id!r}, {self.name!r})"

    def _asked(self) -> tuple[str, str, dict]:
        from .connection import QUEVE

        return "queve", f"{self.connection.internal}{QUEVE}/jobs/{self.job_id}/files/{self.name}", self.api.headers(True)


class JobResult(Remote):
    """The result of a job, in a format (GET /jobs/{id}/result), as who asks may read it."""

    def __init__(self, api, job_id: str, format: str = ""):
        self.api, self.job_id, self.format = api, job_id, format
        self.connection, self.name = api.connection, f"{job_id}.{format}" if format else job_id

    def _asked(self) -> tuple[str, str, dict]:
        from urllib.parse import quote

        from .connection import QUEVE

        query = f"?format={quote(self.format)}" if self.format else ""
        return "queve", f"{self.connection.internal}{QUEVE}/jobs/{self.job_id}/result{query}", self.api.headers()


class Stream:
    """The answer of queve with the bytes of something, read as a file as they come (read, close, a with block)."""

    def __init__(self, file: Remote, range: str = ""):
        import contextlib

        from .connection import refused_of

        kind, url, headers = file._asked()
        if range:
            headers = {**headers, "Range": range}
        self._stack = contextlib.ExitStack()
        response = self._stack.enter_context(file.connection.stream(kind, "GET", url, headers=headers))
        if response.status_code >= 400:
            response.read()
            self._stack.close()
            if response.status_code == 404:
                raise NotFound(getattr(file, "id", file.name))
            raise refused_of(response)
        self.status, self.headers = response.status_code, response.headers
        self._chunks = response.iter_bytes(objects.COPY_CHUNK)
        self._left = b""

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            found = self._left + b"".join(self._chunks)
            self._left = b""
            return found
        while len(self._left) < n:
            chunk = next(self._chunks, None)
            if chunk is None:
                break
            self._left += chunk
        found, self._left = self._left[:n], self._left[n:]
        return found

    def close(self) -> None:
        self._stack.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# The files of the API of OpenAI in queve (/v1/files), which the internal network serves too.
FILES = "/api/openai/v1/files"


class PersonFiles:
    """The files of queve of the person who calls, in the project (ctx.files; docs/service-development-guide.md, 7): those that
    they uploaded to /v1/files, and what the service keeps there for them. On their behalf: with their room and their period.

        ctx.files.get("file-…") -> QueveFile                 QueveError 404 file_not_found if it is not theirs
        ctx.files.keep(upload, name="", seconds=…)           an upload, bytes, a path or a file, kept as one of their files, by
                                                             pieces: what is large goes on by its reference, not again
        ctx.files.given(request, "file") -> list             what a form brings in a field, or names by `file_id` instead: each
                                                             one with name, size, open(), local() and read()
    """

    def __init__(self, api):
        self.api, self.connection = api, api.connection

    @property
    def _url(self) -> str:
        return f"{self.connection.internal}{FILES}"

    def _file(self, given: dict, content_type: str = "") -> QueveFile:
        return QueveFile(self.connection, given["id"], given.get("filename") or "", given.get("bytes") or 0, content_type,
                         api=self.api)

    def get(self, file_id: str) -> QueveFile:
        from urllib.parse import quote

        from .connection import refused_of
        from .errors import QueveError

        response = self.connection.send("files", "GET", f"{self._url}/{quote(str(file_id), safe='')}",
                                        headers=self.api.headers())
        if response.status_code == 404:
            raise QueveError(404, t("The file {0} does not exist.", str(file_id)[:100]), "file_not_found")
        if response.status_code >= 400:
            raise refused_of(response)
        return self._file(response.json())

    def keep(self, data, name: str = "", *, content_type: str = "", seconds: int | None = None) -> QueveFile:
        """`seconds`: how long, an hour at least, if it is less than what queve keeps a file (FILES_DAYS)."""
        from .connection import refused_of

        name = name or os.path.basename(str(getattr(data, "name", "") or "")) or t("file")
        kind = content_type or getattr(data, "content_type", "") or "application/octet-stream"
        fields = {"purpose": "user_data"}
        if seconds is not None:
            fields.update({"expires_after[anchor]": "created_at", "expires_after[seconds]": str(max(int(seconds), 3600))})
        with sized(data) as (content, _):
            response = self.connection.send("files", "POST", self._url, headers=self.api.headers(), data=fields,
                                            files={"file": (name, content, kind)})
        if response.status_code >= 400:
            raise refused_of(response)
        return self._file(response.json(), kind)

    def given(self, request, field: str = "file") -> list:
        from .errors import QueveError

        named = [f for f in request.POST.getlist("file_id") if f]
        brought = request.FILES.getlist(field)
        if named and brought:
            raise QueveError(400, t("The request has its files in {0} or names them in file_id, not both.", field),
                             "invalid_request")
        return [Uploaded(f) for f in brought] or [self.get(f) for f in named]


class Uploaded(Remote):
    """A file that a request brings, an upload of Django, read as one of queve (Remote)."""

    def __init__(self, upload):
        self.upload, self.name, self.size = upload, upload.name or "", upload.size
        self.content_type = upload.content_type or ""

    def open(self, start: int | None = None, end: int | None = None):
        from queve_common.spool import Section

        return Section(_At(self.upload), start or 0, self.size if end is None else min(end + 1, self.size))


class _At:
    def __init__(self, file):
        self.file = file

    def read_at(self, start: int, n: int) -> bytes:
        self.file.seek(start)
        return self.file.read(n)


def sized(data):
    """What is sent to queve, as httpx takes it, with its length, while the block lasts: bytes, a text, a path, or something to
    read (a file, an upload, what `open()` of a Remote gives, a file of a ZIP), by pieces. (content, its length)."""
    import contextlib
    import io
    import shutil
    from pathlib import Path

    @contextlib.contextmanager
    def made():
        if isinstance(data, (bytes, bytearray, str)):
            raw = data.encode() if isinstance(data, str) else bytes(data)
            yield raw, len(raw)
        elif isinstance(data, Path):
            with data.open("rb") as f:
                yield f, data.stat().st_size
        elif isinstance(data, Remote):
            with data.open() as f, sized(f) as found:
                yield found
        else:
            try:
                size = data.seek(0, io.SEEK_END)
                size = data.tell() if size is None else size        # an upload of Django says nothing
                data.seek(0)
            except (AttributeError, OSError):
                # It does not say how long it is: queve takes no body without its length.
                with tempfile.TemporaryFile(prefix="queve-send-") as f:
                    shutil.copyfileobj(data, f, objects.COPY_CHUNK)
                    size = f.tell()
                    f.seek(0)
                    yield f, size
                return
            yield data, size

    return made()
