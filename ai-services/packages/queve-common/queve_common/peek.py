"""What a JSON of any size says at its first level, without having it whole in memory (docs/design/software-architecture.md,
2.3): the usage of an answer and its model, of an answer whose images or vectors take the rest.

    summary(source) -> Summary(data, model)

`data`: the object with every array of its first level changed for how many objects, arrays and texts it has
({"data": 3, "usage": {…}}), and a text of more than TEXT_MAX, for an empty one; {} if it is not a JSON object, or it is cut.
`model`: where the text of its field «model» is (with its quotes), to change it. `source`: a spool (spool.py), or anything with
`size` and read_at(start, n).

    texts(source, name) -> [{field: (start, end)}, …]

Where each text of each object of the array `name` of the first level is, with its quotes: the images of an answer
({"data": [{"b64_json": "…"}]}), to read each one by pieces. ValueError if it is not whole, or if a name comes twice where it is
looked for: two readers might not agree about which one counts."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .spool import BLOCK

TEXT_MAX = 1024 * 1024
# What is kept of the first level: more than that is not what an answer says of itself.
KEPT_MAX = 8 * 1024 * 1024
_FIRST, _DEEP = re.compile(rb'["{}\[\]:,]'), re.compile(rb'["{}\[\]]')


@dataclass
class Summary:
    data: dict = field(default_factory=dict)
    model: tuple[int, int] | None = None


class _Reader:
    """A window over the source that goes forward."""

    def __init__(self, source):
        self.source, self.at, self.piece = source, 0, b""

    def search(self, pattern: re.Pattern, start: int) -> tuple[int, bytes] | None:
        while True:
            if not self.at <= start < self.at + len(self.piece):
                self.at, self.piece = start, self.source.read_at(start, BLOCK)
                if not self.piece:
                    return None
            found = pattern.search(self.piece, start - self.at)
            if found is not None:
                return self.at + found.start(), found.group()
            start = self.at + len(self.piece)

    def end_of_text(self, start: int) -> int:
        """After the quote that ends the text that starts at `start` (its first quote): one with an even number of bars
        before it."""
        at = start + 1
        while True:
            if not self.at <= at < self.at + len(self.piece):
                self.at, self.piece = at, self.source.read_at(at, BLOCK)
                if not self.piece:
                    raise ValueError("a text that does not end")
            quote = self.piece.find(b'"', at - self.at)
            if quote < 0:
                at = self.at + len(self.piece)
                continue
            quote += self.at
            bars, before = 0, quote - 1
            while before > start and self.source.read_at(before, 1) == b"\\":
                bars, before = bars + 1, before - 1
            if bars % 2 == 0:
                return quote + 1
            at = quote + 1


def summary(source) -> Summary:
    try:
        kept, model = _first_level(source)
        data = json.loads(kept)
    except (ValueError, RecursionError):
        return Summary()
    return Summary(data, model) if isinstance(data, dict) else Summary()


def _first_level(source) -> tuple[bytes, tuple[int, int] | None]:
    reader, kept = _Reader(source), bytearray()
    depth, at, since, key, valued, model = 0, 0, 0, b"", False, None

    def keep(end: int) -> None:
        if len(kept) + end - since > KEPT_MAX:
            raise ValueError("too much at the first level")
        kept.extend(source.read_at(since, end - since))

    while (found := reader.search(_FIRST if depth == 1 else _DEEP, at)) is not None:
        where, token = found
        if token == b'"':
            end = reader.end_of_text(where)
            if depth == 1:
                if not valued:
                    key = source.read_at(where, min(end - where, 100))
                elif key == b'"model"':
                    model = (where, end)
            if end - where > TEXT_MAX:
                keep(where)
                kept.extend(b'""')
                since = end
            at = end
            continue
        at = where + 1
        if token == b":":
            valued = True
        elif token == b",":
            valued = False
        elif token == b"[" and depth == 1:
            keep(where)
            count, at = _array(reader, at)
            kept.extend(str(count).encode())
            since = at
        elif token in (b"{", b"["):
            depth += 1
        else:
            depth -= 1
            if depth <= 0:
                break
    keep(at if depth == 0 else source.size)
    return bytes(kept), model


def texts(source, name: str) -> list[dict[str, tuple[int, int]]]:
    reader, wanted, found, times = _Reader(source), json.dumps(name).encode(), [], 0
    # What is open now («{» or «[»), and of the innermost object, the name whose value comes, if it was read.
    opened: list[bytes] = []
    at, key, inside = 0, None, False
    names: set[bytes] = set()
    while (token := reader.search(_FIRST, at)) is not None:
        where, what = token
        at = where + 1
        depth = len(opened)
        # An object of that array, right in it; what is deeper is skipped.
        element = inside and depth == 3 and opened[-1] == b"{"
        looked = element or (depth == 1 and opened[0] == b"{")
        if what == b'"':
            at = reader.end_of_text(where)
            if looked and key is None:
                key = source.read_at(where, min(at - where, 100))
            elif element:
                if key in names:
                    raise ValueError("a name that comes twice")
                names.add(key)
                found[-1][json.loads(key)] = (where, at)
        elif what == b"," and looked:
            key = None
        elif what in (b"{", b"["):
            if depth == 1 and key == wanted:
                times += 1
                if what != b"[" or times > 1:
                    raise ValueError("not one array")
                inside = True
            opened.append(what)
            if inside and depth == 2 and what == b"{":
                found.append({})
                key, names = None, set()
        elif what in (b"}", b"]"):
            if not opened or (opened.pop() == b"{") != (what == b"}"):
                raise ValueError("not a JSON")
            if len(opened) == 1:
                inside = False
            if not opened:
                return found
    raise ValueError("a JSON that does not end")


def _array(reader: _Reader, at: int) -> tuple[int, int]:
    """How many objects, arrays and texts an array has, and where it ends."""
    depth, count = 1, 0
    while (found := reader.search(_DEEP, at)) is not None:
        where, token = found
        if token == b'"':
            count += depth == 1
            at = reader.end_of_text(where)
            continue
        at = where + 1
        if token in (b"{", b"["):
            count += depth == 1
            depth += 1
        else:
            depth -= 1
            if not depth:
                return count, at
    raise ValueError("an array that does not end")
