"""The body of a request to the API of the jobs or of the files: a JSON, or a form whose files are read by pieces, never whole in memory
(queve_common.forms)."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Iterator
from pathlib import Path

import httpx
from queve_common import forms
from queve_common.spool import NoRoom, Spool
from queve_common.texts import Texts
from queve_service.errors import QueveError

from .store import blocks_of

t = Texts(Path(__file__).resolve().parents[1])

MEMORY = 1024 * 1024
JSON_MAX = 20 * 1024 * 1024


class Body:
    """`fields`, those of the JSON or of the form that are not files; `files`, the others, by the name of their field."""

    def __init__(self, request: httpx.Request, largest: int):
        self._spool = Spool(MEMORY, tempfile.gettempdir())
        self.files: list[forms.Field] = []
        try:
            size = 0
            for block in blocks(request):
                size += len(block)
                if size > largest:
                    raise QueveError(413, t("The request is over {0} MB.", largest // (1024 * 1024)), "request_too_large")
                self._spool.write(block)
            kind = request.headers.get("Content-Type", "")
            self.fields = self._form(kind) if kind.partition(";")[0].strip().lower() == "multipart/form-data" else self._json()
        except (ValueError, NoRoom) as e:
            self.close()
            if isinstance(e, NoRoom):
                raise QueveError(507, t("There is no room left on the disk of this place."), "no_room") from None
            raise QueveError(400, t("The parameters are not valid JSON, or the form is cut."), "invalid_params") from None
        except BaseException:
            self.close()
            raise

    def _json(self, raw: bytes | None = None) -> dict:
        if raw is None:
            if self._spool.size > JSON_MAX:
                raise ValueError("too large")
            raw = self._spool.read_at(0, self._spool.size)
        found = json.loads(raw or b"{}")
        if not isinstance(found, dict):
            raise ValueError("not an object")
        return found

    def _form(self, content_type: str) -> dict:
        """The loose fields; one that comes several times, as a list. Those that hold a JSON (`params`, `job`) are read as such by who
        knows them."""
        found: dict = {}
        for field in forms.fields(self._spool, content_type):
            if field.filename is not None:
                self.files.append(field)
                continue
            value = forms.value(self._spool, field).decode()
            found[field.name] = [*(found[field.name] if isinstance(found[field.name], list) else [found[field.name]]), value] \
                if field.name in found else value
        return found

    def own(self) -> dict:
        """What a service orders: the JSON, or that of the field `job`."""
        try:
            return self._json(self.fields["job"].encode()) if set(self.fields) == {"job"} else self.fields
        except (ValueError, AttributeError):
            raise QueveError(400, t("«job»: a JSON object."), "invalid_body") from None

    def params(self) -> dict:
        """What a program or a page orders: the fields, with those of `params`."""
        given = self.fields.get("params") or {}
        try:
            given = json.loads(given) if isinstance(given, str) else given
            return {**given, **{name: value for name, value in self.fields.items() if name != "params"}}
        except (ValueError, TypeError):
            raise QueveError(400, t("The parameters are not valid JSON."), "invalid_params") from None

    def file(self, name: str) -> forms.Field:
        found = next((f for f in self.files if f.name == name), None)
        if found is None:
            raise QueveError(400, t("The file «{0}» is missing.", name[:50]), "invalid_body")
        return found

    def content(self, field: forms.Field, start: int = 0, length: int | None = None) -> Iterator[bytes]:
        """A file of the form, or a piece of it."""
        end = field.end if length is None else min(field.start + start + length, field.end)
        return self._spool.blocks(min(field.start + start, field.end), end)

    def close(self) -> None:
        self._spool.close()


def blocks(request: httpx.Request) -> Iterator[bytes]:
    stream = request.stream
    if hasattr(stream, "read"):
        return blocks_of(stream)
    assert isinstance(stream, httpx.SyncByteStream)
    return iter(stream)
