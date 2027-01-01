"""Files of the library in the bucket of the documents (service.files of the SDK: sealed with the key of the data of
their owner; docs/design/software-architecture.md, 2.4): originals, sources to index and the images of Markdown
uploads, one folder per version. The paths are those of always, relative to the collection; each one is kept under
the project of its collection (projects/<project>/c<collection>/…), with the key of its author when the collection is
personal (a personal expert, a notebook, «My documents»), or of the project.

  c<collection>/d<document>/v<n>/…   original, source, assets/, view.pdf, layout.json, elements.json
  c<collection>/materials/m<n>.mp3   the audio of the notebooks
"""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager

from queve_common.objects import NotFound
from queve_common.sealing import KeyDestroyed as Erased  # noqa: F401  (for the callers)
from queve_common.sealing import Unreadable  # noqa: F401

from .sdk import service


def _owner(relative: str) -> tuple[str, str]:
    """The project of the collection of a path, and the subject of its author if the collection is personal."""
    from .models import Collection

    first = relative.partition("/")[0]
    if not first.startswith("c") or not first[1:].isdigit():
        raise ValueError(f"a file of the library is under its collection: {relative!r}")
    found = Collection.objects.filter(pk=int(first[1:])).values_list("project_id", "created_by", "scope").first()
    if found is None:
        raise NotFound(relative)
    project, author, scope = found
    return project, author if scope == "personal" else ""


def version_dir(version) -> str:
    return f"c{version.document.collection_id}/d{version.document_id}/v{version.number}"


def save_upload(upload, relative: str) -> int:
    project, subject = _owner(relative)
    return service.files.save(project, relative, upload, subject=subject)


def write(relative: str, data: bytes | str) -> None:
    project, subject = _owner(relative)
    service.files.save(project, relative, data.encode() if isinstance(data, str) else data, subject=subject)


def read_bytes(relative: str) -> bytes:
    return service.files.read(_owner(relative)[0], relative)


def open_file(relative: str, start: int | None = None, end: int | None = None):
    """The file, read by pieces (from `start` to `end`, if given)."""
    return service.files.open(_owner(relative)[0], relative, start, end)


def response(relative: str, *, content_type: str | None = None, filename: str = "", attachment: bool = False):
    """A FileResponse with the file, read by pieces (NotFound before it starts): to download (`attachment`) or to see,
    with its name (and its type, from its name if not given)."""
    from django.http import FileResponse

    stream = open_file(relative)
    return FileResponse(stream, as_attachment=attachment, filename=filename or os.path.basename(relative),
                        **({"content_type": content_type} if content_type else {}))


def exists(relative: str) -> bool:
    """Whether the file is there (a key that is not a relative path is not)."""
    try:
        return service.files.exists(_owner(relative)[0], relative)
    except (ValueError, NotFound):
        return False


def size(relative: str) -> int | None:
    try:
        return service.files.size(_owner(relative)[0], relative)
    except NotFound:
        return None


@contextmanager
def local(relative: str):
    """A path on disk with the file, while the block lasts (pdfium, zipfile…)."""
    data = read_bytes(relative)
    handle, path = tempfile.mkstemp(suffix=os.path.splitext(relative)[1])
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(data)
        yield path
    finally:
        os.unlink(path)


def files_below(folder: str) -> list[str]:
    """The files under a folder, by their path inside it (the images of an upload)."""
    folder = folder.strip("/") + "/"
    project = _owner(folder)[0]
    prefix = f"projects/{project}/{folder}"
    return [entry.key[len(prefix):] for entry in service.files.raw.list(prefix)]


def remove(relative: str, project: str = "") -> None:
    """A file, or a folder with everything under it (that of a version, of a collection: `project`, that of a
    collection that is no longer in the base)."""
    relative = relative.strip("/")
    if not relative:
        return
    try:
        project = project or _owner(relative)[0]
    except (NotFound, ValueError):
        return
    key = f"projects/{project}/{relative}"
    try:
        service.files.raw.delete(key)
    except (NotFound, IsADirectoryError, OSError):
        pass
    service.files.raw.delete_prefix(key + "/")


def collection_bytes(collection) -> int:
    """What the files of a collection take."""
    return service.files.raw.total(f"projects/{collection.project_id}/c{collection.pk}/")


def project_bytes(project) -> int:
    """What the documents of all the assistants of a project take, personal ones included."""
    from . import governance

    return service.files.total(governance.project_id(project))
