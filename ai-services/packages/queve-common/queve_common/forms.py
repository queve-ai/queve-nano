"""The fields of a form (multipart/form-data) in a spool (spool.py), by where they are and without copying them: a form with an
audio of 2 GB is read by blocks, and its file is a section of it.

    fields(source, content_type) -> [Field]     in their order; Malformed if it is not a form, or it is cut
    value(source, field) -> bytes               of a field that is not a file: Malformed if it is over FIELD_MAX
    file_part(name, filename, content_type)     the headers of the part of a file, up to its content
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from email.policy import HTTP

from .spool import Section

# The headers of a part, and a field that is not a file: more is not a form that a client of the API sends.
HEADERS_MAX = 16 * 1024
FIELD_MAX = 20 * 1024 * 1024
FIELDS_MAX = 1000
_PLAIN = re.compile(rb'(?im)^content-disposition:[^\r\n]*;\s*name="?([^";\r\n]+)"?')


class Malformed(ValueError):
    pass


@dataclass(frozen=True)
class Field:
    name: str
    filename: str | None
    content_type: str
    head: int           # where its headers start
    start: int          # its content, from here…
    end: int            # …to here (not included)
    plain: str = ""     # its name as a reader that knows nothing of RFC 2231 finds it: not the same, two readers disagree

    @property
    def size(self) -> int:
        return self.end - self.start


def boundary_of(content_type: str) -> bytes | None:
    try:
        said = BytesHeaderParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n")
        found = said.get_param("boundary") if said.get_content_type() == "multipart/form-data" else None
        return str(found).encode("latin-1") if found else None
    except (ValueError, LookupError):       # a header that is not of HTTP
        return None


def _next(source, line: bytes, start: int) -> int:
    """The next line of the boundary from `start` on: the boundary may be the beginning of other text."""
    while True:
        at = source.find(line, start)
        if at < 0:
            raise Malformed("the form is not whole")
        if source.read_at(at + len(line), 2)[:1] in (b"-", b"\r", b" ", b"\t", b"\n"):
            return at
        start = at + 1


def fields(source, content_type: str) -> list[Field]:
    boundary = boundary_of(content_type)
    if boundary is None:
        raise Malformed("not a form")
    line = b"--" + boundary
    # The first one may be at the very beginning; the others, always in a line of their own.
    at = 0 if source.read_at(0, len(line)) == line else _next(source, b"\r\n" + line, 0) + 2
    found: list[Field] = []
    while True:
        after = at + len(line)
        rest = source.read_at(after, HEADERS_MAX)
        if rest.startswith(b"--"):
            return found
        feed = rest.find(b"\r\n")
        if feed < 0 or rest[:feed].strip(b" \t"):
            raise Malformed("a line of the boundary with something else")
        head = after + feed + 2
        rest = rest[feed + 2:]
        size = 0 if rest.startswith(b"\r\n") else rest.find(b"\r\n\r\n") + 2
        if size == 1:
            raise Malformed("a part without the end of its headers")
        said = rest[:size]
        start = head + size + 2
        # The empty line that ends the headers may be also the one before the boundary (a part without content).
        ends = _next(source, b"\r\n" + line, start - 2)
        end = max(ends, start)
        try:
            headers = BytesHeaderParser(policy=HTTP).parsebytes(said + b"\r\n")
            name = headers.get_param("name", header="content-disposition")
            filename = headers.get_filename() if "content-disposition" in headers else None
            kind = headers.get_content_type() if "content-type" in headers else ""
        except (ValueError, LookupError, AttributeError, IndexError) as e:
            raise Malformed("the headers of a part cannot be read") from e
        plain = _PLAIN.search(said)
        if name or plain:
            found.append(Field(str(name or ""), None if filename is None else str(filename), kind, head, start, end,
                               plain.group(1).decode("utf-8", "replace") if plain else ""))
        if len(found) > FIELDS_MAX:
            raise Malformed("too many fields")
        at = ends + 2


def value(source, field: Field) -> bytes:
    if field.size > FIELD_MAX:
        raise Malformed(f"the field {field.name[:50]} is too large")
    return source.read_at(field.start, field.size)


def content(source, field: Field) -> Section:
    return Section(source, field.start, field.end)


def file_part(name: str, filename: str, content_type: str) -> bytes:
    """As a browser writes them: what would end the name goes escaped (HTML, «multipart/form-data encoding»)."""
    said = re.sub(r"[\r\n\"]", lambda c: f"%{ord(c[0]):02X}", filename or name)
    kind = content_type if re.fullmatch(r"[\w.+-]+/[\w.+-]+(?:;[ -~]*)?", content_type or "", re.ASCII) \
        else "application/octet-stream"
    return (f'Content-Disposition: form-data; name="{name}"; filename="{said}"\r\nContent-Type: {kind}\r\n\r\n').encode()
