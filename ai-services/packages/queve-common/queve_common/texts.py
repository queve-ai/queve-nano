"""The texts that a person reads, in their language. The code has them in English, and `locale/<language>.json`, next to the
module that says them, has each one in another language: {"text in English": "the same text there"}.

    from queve_common.texts import texts_of
    t = texts_of(__file__)
    raise QueveError(404, t("The project «{0}» does not exist.", name))

`{0}` is the first value. A text without translation is said in English. The language is that of the request (queve_service.languages
puts it); out of one, as in a job or a command, that of the installation (QUEVE_LANGUAGE, English by default).

What the models are told is not here: it is in Spanish, as it was measured."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from pathlib import Path

LANGUAGES = ("en", "es")
_asked: ContextVar[str] = ContextVar("queve_language", default="")
_PLACE = re.compile(r"\{(\d+)\}")


def default() -> str:
    given = os.environ.get("QUEVE_LANGUAGE", "")[:2].lower()
    return given if given in LANGUAGES else LANGUAGES[0]


def language() -> str:
    return _asked.get() or default()


@contextmanager
def speaking(name: str):
    """What is said inside, in this language. One that is not known, in that of the installation."""
    token = _asked.set(name if name in LANGUAGES else "")
    try:
        yield
    finally:
        _asked.reset(token)


@cache
def _catalogue(folder: Path, name: str) -> Mapping[str, str]:
    file = folder / "locale" / f"{name}.json"
    return json.loads(file.read_text("utf-8")) if file.is_file() else {}


class Texts:
    def __init__(self, folder: Path):
        self.folder = folder

    def __call__(self, text: str, *values: object) -> str:
        said = _catalogue(self.folder, language()).get(text, text)
        return _PLACE.sub(lambda place: str(values[int(place[1])]), said) if values else said


def texts_of(file: str) -> Texts:
    """Those of the package of a module, by its __file__."""
    return Texts(Path(file).resolve().parent)


def constants(t: Texts, found: Mapping[str, str]):
    """For a module that only has texts with a name: `__getattr__ = constants(t, {"NOT_YOURS": "…"})`. Each one is said when it is
    asked (texts.NOT_YOURS), and not when the module is loaded, which is before any request."""
    def __getattr__(name: str) -> str:
        if name in found:
            return t(found[name])
        raise AttributeError(name)

    return __getattr__
