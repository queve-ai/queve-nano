"""The local data of a donated GPU (docs/design/custom-services.md, 2.14): files that are only in
the machine of its owner, which a job names by a reference instead of uploading them.

    runner://<runner>/<folder>/<path>

`<folder>` is a name that whoever starts the runner declared (RUNNER_LOCAL_DATA), never a path of the machine; `<path>`, the file
inside it, as it is written (nothing is decoded). What the two sides have to do alike is here:

- **The portal** finds the references of a request (`in_body`, and the field of its file), keeps them with the part and gives the
  request with them in it. It never sees a file.
- **The agent of the runner** puts the files in their place (`compose`), opening each one where it is (`Folder`): no link is
  followed, in any folder of the way, and what is not a regular file with a single name is not there. It gives queve the SHA-256 of
  what it read, and nothing else: **no message of here says what a file has, nor a path of the machine.** An error is a code, and which
  of the references of the part it is about (`Problem`); the portal has its words.
- **What an engine says of a request that it refuses may repeat it,** so of a part with local data only its status goes on
  (`without_words`)."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .texts import texts_of
from . import objects

t = texts_of(__file__)

SCHEME = "runner://"
# The name of a folder, and that of a runner (portal/jobs/models/nodes.py, Worker.name).
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,39}")
RUNNER = re.compile(r"[\w.-]{1,60}")
PATH_MAX = 1024
MAX_FOLDERS = 20
# Of a request: more files than this are a batch.
MAX_REFERENCES = 50
BLOCK = 1024 * 1024
# The code of an answer that an engine refused, without its words.
REFUSED = "local_request_refused"


class Invalid(ValueError):
    """It is not a reference (its message, for who wrote it)."""


class Problem(Exception):
    """Why a file of a part cannot be read, or its result kept: a code (PROBLEMS) and which one of its references, from 1 (0: none
    in particular). Its text has nothing else, because it goes to queve."""

    def __init__(self, code: str, number: int = 0):
        super().__init__(f"{PREFIX}{code}/{number}")
        self.code, self.number = code, number


PREFIX = "local_data:"
# What a runner may say of a part with local data; the words, for the person, are those of the portal.
PROBLEMS = ("folder", "not_there", "changed", "too_large", "not_text", "not_image", "mismatch", "not_kept", "failed")


def problem_of(error: str) -> Problem | None:
    """The problem that an error says, or None: only one of those that there are."""
    found = re.fullmatch(rf"(?:\w+: )?{PREFIX}([a-z_]+)/(\d{{1,6}})", error or "")
    return Problem(found[1], int(found[2])) if found and found[1] in PROBLEMS else None


# -- The references --------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Reference:
    runner: str
    folder: str
    path: str = ""

    def __str__(self) -> str:
        return f"{SCHEME}{self.runner}/{self.folder}" + (f"/{self.path}" if self.path else "")


def is_reference(value) -> bool:
    return isinstance(value, str) and value.startswith(SCHEME)


def parse(value, *, folder: bool = False) -> Reference:
    """A reference to a file; with `folder`, to where a result is kept: a folder of the runner, or one below it."""
    if not is_reference(value) or len(value) > PATH_MAX + 200:
        raise Invalid(t("A reference to local data is {0}<node>/<folder>/<path>.", SCHEME))
    runner, _, rest = value[len(SCHEME):].partition("/")
    name, _, path = rest.partition("/")
    path = path.rstrip("/") if folder else path
    if not RUNNER.fullmatch(runner) or not NAME.fullmatch(name) or not (path or folder):
        raise Invalid(t("A reference to local data is {0}<node>/<folder>/<path>.", SCHEME))
    if path:
        check_path(path)
    return Reference(runner, name, path)


def check_path(path: str) -> str:
    """A path inside a folder, as it is written: relative, without «.», «..» nor empty names, bars the other way nor characters
    that are not seen."""
    if len(path) > PATH_MAX or re.search(r"[\x00-\x1f\x7f\\\ud800-\udfff]", path) or any(p in ("", ".", "..") for p in path.split("/")):
        raise Invalid(t("The path of local data is that of a file inside its folder, without «..»."))
    return path


def folders(text: str) -> dict[str, Path]:
    """RUNNER_LOCAL_DATA and RUNNER_LOCAL_OUTPUT: «<name>=<absolute path>», separated by commas. Invalid if it is not that."""
    found: dict[str, Path] = {}
    for piece in filter(None, (p.strip() for p in (text or "").split(","))):
        name, _, path = piece.partition("=")
        if not NAME.fullmatch(name) or not path.startswith("/") or ".." in path.split("/"):
            raise Invalid(f"«{name}»: a folder is <name>=<absolute path>, with a name in lower case, digits, «.», «_» and «-»")
        if name in found:
            raise Invalid(f"«{name}»: twice")
        found[name] = Path(path)
    if len(found) > MAX_FOLDERS:
        raise Invalid(f"at most {MAX_FOLDERS} folders")
    return found


# -- Where a request names them --------------------------------------------------------------------------------------------

TEXT, IMAGE, FILE = "text", "image", "file"


@dataclass
class Place:
    """Where the body of a request names a local file: `kind`, what it becomes there (TEXT, IMAGE)."""
    reference: str
    kind: str
    where: dict

    def put(self, value: str) -> None:
        part = self.where
        if self.kind == IMAGE:
            part["image_url"] = {**(part["image_url"] if isinstance(part["image_url"], dict) else {}), "url": value}
        else:
            part.pop("file")
            part.update(type="text", text=value)


def in_body(route: str, body) -> list[Place]:
    """The local files that a request to a model names, in its order: in the messages of a chat, an image
    ({"type": "image_url", "image_url": {"url": …}}) and a text ({"type": "file", "file": {"file_id": …}}). A text that looks like a
    reference is a text."""
    found: list[Place] = []
    messages = body.get("messages") if route == "chat/completions" and isinstance(body, dict) else None
    for message in messages if isinstance(messages, list) else []:
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "image_url":
                url = part.get("image_url")
                url = url.get("url") if isinstance(url, dict) else url
                if is_reference(url):
                    found.append(Place(url, IMAGE, part))
            elif part.get("type") == "file" and isinstance(part.get("file"), dict) and is_reference(part["file"].get("file_id")):
                found.append(Place(part["file"]["file_id"], TEXT, part))
    return found


# -- In the runner -----------------------------------------------------------------------------------------------------------

class Folder(objects.Foreign):
    """A folder of the owner, only to read (objects.Foreign: opened name by name, without following any link; a regular file with
    a single name)."""

    def whole(self, path: str, most: int, write: Callable[[bytes], object], number: int = 0) -> str:
        """A file, given by pieces to `write`: its SHA-256. Problem if it is not there, is larger than `most` or changes meanwhile."""
        try:
            source = self._open(check_path(path))
        except (objects.NotFound, OSError, ValueError):
            raise Problem("not_there", number) from None
        digest = hashlib.sha256()
        with source:
            before = os.fstat(source.fileno())
            if before.st_size > most:
                raise Problem("too_large", number)
            left = before.st_size
            while left > 0:
                try:
                    chunk = source.read(min(left, BLOCK))
                except OSError:
                    chunk = b""
                if not chunk:
                    raise Problem("changed", number)
                digest.update(chunk)
                write(chunk)
                left -= len(chunk)
            after = os.fstat(source.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise Problem("changed", number)
        return digest.hexdigest()

    def length(self, path: str, number: int = 0) -> int:
        size = self.size(check_path(path))
        if size is None:
            raise Problem("not_there", number)
        return size


class Reading:
    """The files of a part: those of its references, and no other (`given`), from the folders of the runner that it names. `sums`, the
    SHA-256 of what was read, by its reference."""

    def __init__(self, runner: str, data: dict[str, Path], given: list[str], most_file: int, most_inline: int):
        self.runner, self.data, self.given = runner, data, list(given)
        self.most_file, self.most_inline = most_file, most_inline
        self.sums: dict[str, str] = {}

    def _find(self, reference: str) -> tuple[Folder, str, int]:
        if reference not in self.given:
            raise Problem("mismatch")
        number = self.given.index(reference) + 1
        try:
            ref = parse(reference)
        except Invalid:
            raise Problem("not_there", number) from None
        if ref.runner != self.runner:
            raise Problem("mismatch", number)
        if ref.folder not in self.data:
            raise Problem("folder", number)
        return Folder(self.data[ref.folder]), ref.path, number

    def copy(self, reference: str, write: Callable[[bytes], object], most: int | None = None) -> None:
        folder, path, number = self._find(reference)
        found = folder.whole(path, self.most_file if most is None else most, write, number)
        if self.sums.setdefault(reference, found) != found:
            raise Problem("changed", number)            # named twice, and it is not the same any more

    def length(self, reference: str) -> int:
        folder, path, number = self._find(reference)
        return folder.length(path, number)

    def inline(self, place: Place, most: int) -> str:
        """A file as the body of a request has it: its text, or an image as a data URI."""
        content = bytearray()
        self.copy(place.reference, content.extend, most)
        number = self.given.index(place.reference) + 1
        if place.kind == TEXT:
            try:
                return bytes(content).decode("utf-8-sig")
            except UnicodeDecodeError:
                raise Problem("not_text", number) from None
        kind = image_type(content)
        if kind is None:
            raise Problem("not_image", number)
        return f"data:{kind};base64,{base64.b64encode(content).decode()}"

    def digests(self) -> list[str]:
        """The SHA-256 of each reference of the part, in its order. Problem if some was not read: what ran is not what was asked."""
        if missing := [n for n, ref in enumerate(self.given, start=1) if ref not in self.sums]:
            raise Problem("mismatch", missing[0])
        return [self.sums[ref] for ref in self.given]


def image_type(content) -> str | None:
    head = bytes(content[:12])
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return "image/gif" if head[:6] in (b"GIF87a", b"GIF89a") else None


def compose(source: BinaryIO | io.RawIOBase, out: BinaryIO, reading: Reading) -> None:
    """The input of a part of calls to a model (portal/jobs/calls/deferred.py and jobs/calls/batches: a line of JSON for each request, followed by
    the bytes of its files), with each reference changed for its file: as if it had been uploaded. In a request, its files in the body
    take together `most_inline` at most."""
    while raw := source.readline():
        if not raw.strip():
            continue
        line = json.loads(raw)
        url = str(line.get("path") or line.get("url") or "")
        files = line.get("files") or []
        for f in files:
            if "local" in f:
                f["size"] = reading.length(f["local"])
        left = reading.most_inline
        for place in in_body(url.removeprefix("/v1/"), line.get("json") or line.get("body")):
            value = reading.inline(place, left)
            left -= len(value.encode())
            if left < 0:
                raise Problem("too_large", reading.given.index(place.reference) + 1)
            place.put(value)
        kept = [f.pop("local", None) for f in files]
        out.write(json.dumps(line, ensure_ascii=False).encode() + b"\n")
        for f, reference in zip(files, kept, strict=True):
            size = int(f["size"])
            if reference is not None:
                at = out.tell()
                reading.copy(reference, out.write)
                if out.tell() - at != size:
                    raise Problem("changed", reading.given.index(reference) + 1)
                continue
            while size > 0 and (chunk := source.read(min(size, BLOCK))):
                out.write(chunk)
                size -= len(chunk)


# -- What an engine refused -------------------------------------------------------------------------------------------------

def refusal(status: int) -> dict:
    return {"error": {"message": t("The engine of the node does not accept the request (HTTP {0}). What it says does not leave the "
                                   "node, because it could repeat the local data.",
                                   status), "type": "invalid_request_error", "param": None, "code": REFUSED}}


# A line of an output longer than this is not read whole (executors/calls: an answer that large comes by pieces).
WHOLE = 12 * 1024 * 1024
# How a line that went well ends, and what it begins with (executors/calls, _record).
WELL = b', "error": null}'
CUSTOM_ID = b'"custom_id": '


def without_words(kind: str, status: int, output: Path, write: Callable[[bytes], object]) -> None:
    """The output of a part, by pieces, with what an engine said of a request that it refused changed for its status: of a call
    (`status`, that of its answer), or of each line of a batch."""
    if kind == "call.model" and status >= 400:
        write(json.dumps(refusal(status), ensure_ascii=False).encode())
        return
    with output.open("rb") as source:
        if kind != "batch.run":
            while chunk := source.read(BLOCK):
                write(chunk)
            return
        while head := source.readline(WHOLE):
            if head.endswith(b"\n") or len(head) < WHOLE:
                write(_line(head))
            else:
                _long_line(source, head, write)


def _line(raw: bytes) -> bytes:
    said = json.loads(raw) if raw.strip() else {}
    if not said.get("error"):
        return raw
    return _refused(said.get("id"), said.get("custom_id"), int((said.get("response") or {}).get("status_code") or 0), said["error"])


def _refused(ident, custom_id, status: int, error: dict) -> bytes:
    body = refusal(status or 400)
    # An answer that is too large is an error of queve, without anything of the engine.
    own = error if error.get("code") == "response_too_large" else {"code": REFUSED, "message": body["error"]["message"]}
    response = {"status_code": status, "request_id": None, "body": body} if status else None
    return json.dumps({"id": ident, "custom_id": custom_id, "response": response, "error": own}, ensure_ascii=False).encode() + b"\n"


def _long_line(source: BinaryIO | io.RawIOBase, head: bytes, write) -> None:
    """One that is not read whole, whose first WHOLE bytes are `head`: as it is only if it ends as one that went well."""
    start, end = source.tell() - len(head), source.tell()
    tail = b""
    while piece := source.readline(BLOCK):
        tail, end = (tail + piece)[-100:], source.tell()
        if piece.endswith(b"\n"):
            break
    if not tail.rstrip(b"\n").endswith(WELL):
        at = head.find(CUSTOM_ID)
        custom_id = json.JSONDecoder().raw_decode(head[at + len(CUSTOM_ID):].decode(errors="replace"))[0] if at >= 0 else None
        write(_refused(None, custom_id, 0, {}))
        return
    source.seek(start)
    while start < end and (chunk := source.read(min(BLOCK, end - start))):
        write(chunk)
        start += len(chunk)


# -- A result that stays ------------------------------------------------------------------------------------------------------

def keep(source: Path, root: Path, path: str) -> None:
    """A result, in a folder of the owner: below it, folder by folder without following any link (those that are missing are made), and
    whole or not at all. `path` ends with the name that queve gives it, which nobody else uses: that of a part that is repeated
    takes the place of its own. Problem if it cannot be."""
    *below, last = check_path(path).split("/")
    partial = f".{last}.partial"
    try:
        at = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for name in below:
                try:
                    os.mkdir(name, 0o770, dir_fd=at)
                except FileExistsError:
                    pass
                inside = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=at)
                os.close(at)
                at = inside
            try:
                os.unlink(partial, dir_fd=at)           # of a try that was cut
            except FileNotFoundError:
                pass
            made = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o640, dir_fd=at)
            try:
                with os.fdopen(made, "wb") as out, source.open("rb") as content:
                    while chunk := content.read(BLOCK):
                        out.write(chunk)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(partial, last, src_dir_fd=at, dst_dir_fd=at)
            except BaseException:
                os.unlink(partial, dir_fd=at)
                raise
        finally:
            os.close(at)
    except OSError:
        raise Problem("not_kept") from None
