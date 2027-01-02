"""Languages of the own pages. Each file of `locale` is one, and nothing else is needed."""

import gettext
import io
from datetime import datetime
from functools import cache
from pathlib import Path

from babel import Locale, negotiate_locale
from babel.dates import format_skeleton
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from babel.numbers import format_decimal

FOLDER = Path(__file__).parent / "locale"
DEFAULT = "en"


@cache
def available() -> dict[str, str]:
    """The languages, with their names in themselves."""
    codes = [DEFAULT, *sorted(path.stem for path in FOLDER.glob("*.po"))]
    return {code: str(Locale.parse(code).display_name).capitalize() for code in codes}


@cache
def texts(language: str) -> gettext.NullTranslations:
    if language == DEFAULT:
        return gettext.NullTranslations()
    compiled = io.BytesIO()
    with (FOLDER / f"{language}.po").open("rb") as file:
        write_mo(compiled, read_po(file, locale=language))
    compiled.seek(0)
    return gettext.GNUTranslations(compiled)


def choose(chosen: str | None, header: str) -> str:
    """The one that the person chose, or the best one for their browser."""
    if chosen in available():
        return chosen
    wanted = []
    for part in header.split(","):
        code, _, quality = part.strip().partition(";q=")
        try:
            wanted.append((-float(quality or 1), code))
        except ValueError:
            continue
    codes = [code for _, code in sorted(wanted, key=lambda item: item[0])]
    return negotiate_locale(codes, available(), sep="-") or DEFAULT


def number(value: float, language: str, whole: float | None = None) -> str:
    """With one decimal, or two figures if it is so small that it would look like nothing.

    What is spent of a normal budget does not need them, and `whole` is that budget: then it only
    says that it is not zero.
    """
    small = 0 < abs(value if whole is None else whole) < 0.1  # noqa: PLR2004
    if small:
        value = float(f"{value:.1e}")
    elif 0 < value < 0.05:  # noqa: PLR2004
        return "<" + format_decimal(0.1, "0.0", locale=language)
    return format_decimal(value, "0.0#########" if small else "#,##0.0", locale=language)


def date(value: datetime, language: str) -> str:
    return format_skeleton("yMMMMd", value, locale=language)


def day(value: datetime, language: str) -> str:
    return format_skeleton("MMMMd", value, locale=language)
