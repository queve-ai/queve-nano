"""The texts of the documents that a person reads (queve_common.texts; locale/es.json), for all the modules of the service but its
executor, which goes alone in the image of the worker and has its own. What the models are told is not here: it is in Spanish,
as it was measured."""

from __future__ import annotations

from queve_common.texts import constants, language, texts_of

__all__ = ["constants", "day", "decimals", "language", "later", "moment", "t"]

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is written when its module is loaded, in English, and said with t() in each request."""
    return text


def day(when) -> str:
    """A date, as it is written in the language."""
    return f"{when:%d/%m/%Y}" if language() == "es" else f"{when:%d %b %Y}"


def moment(when) -> str:
    return f"{day(when)} {when:%H:%M}"


def decimals(value) -> str:
    """A number with the decimal sign of the language."""
    return str(value).replace(".", ",") if language() == "es" else str(value)
