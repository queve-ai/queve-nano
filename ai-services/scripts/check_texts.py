#!/usr/bin/env python3
"""Every text that the code says to a person has its translation, and no translation is of a text that is gone.

    scripts/check_texts.py [folder…]     all of them by default: each folder with a locale/es.json is a catalogue"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRING = r'"(?:[^"\\]|\\.)*"'
# t("…"), also in several pieces that Python joins; and what a module, a manifest or a model gives to be said later.
CALL = re.compile(rf"\b(?:t|later)\(\s*((?:{STRING}\s*)+)")
MANIFEST = re.compile(rf"\b(?:name|note|title|label|group|noun|one|unit|help|description)\s*=\s*({STRING})")
CONSTANTS = re.compile(r"constants\(t, \{(.*?)\n\}\)", re.S)
NUMBERS = re.compile(r"\{(\d+)\}")
SKIPPED = {"node_modules", "tests", "test", "migrations", "ui-kit/node_modules"}


def joined(pieces: str) -> str:
    return "".join(json.loads(piece.replace("\n", "\\n")) for piece in re.findall(STRING, pieces))


def said(folder: Path) -> set[str]:
    """Those of this catalogue: of the files below, but not of those of another one below."""
    others = [file.parents[1] for file in folder.rglob("locale/es.json") if file.parents[1] != folder]
    found: set[str] = set()
    for path in folder.rglob("*"):
        if path.suffix not in {".py", ".ts", ".tsx", ".toml", ".html"} or SKIPPED & set(path.relative_to(folder).parts):
            continue
        if ".test." in path.name or any(other in path.parents for other in others):
            continue
        text = path.read_text("utf-8")
        found |= {joined(match[1]) for match in CALL.finditer(text)}
        for match in CONSTANTS.finditer(text):
            found |= {joined(value) for value in re.findall(rf':\s*\(?((?:\s*{STRING})+)', match[1])}
        if path.name == "queve-service.toml":
            found |= {json.loads(match[1]) for match in MANIFEST.finditer(text)}
    return found


def main(asked: list[str]) -> int:
    folders = [Path(name).resolve() for name in asked] or [ROOT]
    wrong = 0
    for file in sorted({file for folder in folders for file in folder.rglob("locale/es.json") if "node_modules" not in file.parts}):
        folder = file.parents[1]
        catalogue, code = json.loads(file.read_text("utf-8")), said(folder)
        manifest = (folder / "queve-service.toml").is_file()
        for text in sorted(code - catalogue.keys()):
            # Of a manifest also match identifiers, which nobody reads.
            if not (manifest and re.fullmatch(r"[\w./:-]*", text)):
                print(f"{file.relative_to(ROOT)}: without translation: {text!r}")
                wrong += 1
        for text in sorted(catalogue.keys() - code):
            print(f"{file.relative_to(ROOT)}: nobody says it: {text!r}")
            wrong += 1
        for text, there in catalogue.items():
            if set(NUMBERS.findall(text)) != set(NUMBERS.findall(there)):
                print(f"{file.relative_to(ROOT)}: other values: {text!r}")
                wrong += 1
    return int(wrong > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
