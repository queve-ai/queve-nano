import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po
from nano_web import languages

TEMPLATES = Path(languages.__file__).parent / "templates"


def used():
    """The texts of the pages, with their plural if they have one."""
    found = extract_from_dir(TEMPLATES, [("**.html", "jinja2")])
    texts = {message if isinstance(message, str) else message[:2] for _, _, message, _, _ in found}
    assert texts
    return texts


@pytest.mark.parametrize("path", sorted(languages.FOLDER.glob("*.po")), ids=lambda path: path.stem)
def test_every_text_is_translated(path):
    with path.open("rb") as file:
        catalog = {item.id: item.string for item in read_po(file, locale=path.stem) if item.id}
    assert set(catalog) == used()
    for text, translation in catalog.items():
        originals = [text] if isinstance(text, str) else text
        translations = [translation] if isinstance(translation, str) else translation
        for string in translations:
            assert string, text
            marks = set(re.findall(r"%\(\w+\)s", string))
            assert marks == set(re.findall(r"%\(\w+\)s", originals[0])), text


@pytest.mark.parametrize(
    ("chosen", "header", "expected"),
    [
        (None, "es-MX,es;q=0.9,en;q=0.8", "es"),
        (None, "en-GB,es;q=0.5", "en"),
        (None, "es;q=0.2,en;q=0.9", "en"),
        (None, "ja", "en"),
        (None, "ja,es;q=0.3", "es"),
        (None, "", "en"),
        (None, ";;q=x,*", "en"),
        ("en", "es", "en"),
        ("../es", "es", "es"),
    ],
)
def test_choose(chosen, header, expected):
    assert languages.choose(chosen, header) == expected


def test_formats():
    monday = datetime(2026, 12, 28, tzinfo=UTC)
    assert languages.number(1234.56, "en") == "1,234.6"
    assert languages.number(12345.6, "es") == "12.345,6"
    assert languages.day(monday, "en") == "December 28"
    assert languages.day(monday, "es") == "28 de diciembre"
    assert languages.available() == {"en": "English", "es": "Espa\u00f1ol"}
