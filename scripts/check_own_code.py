#!/usr/bin/env python3
"""Fail if a piece of own code does not say why an existing component is not used.

The reasons are in docs/development/code-overview.md, with the lines that each feature costs.
"""

import json
import re
import sys
from pathlib import Path

PAGE = "docs/development/code-overview.md"
PLACES = ("editions", "install", "scripts")
CODE = {".py", ".sh"}
FILES = "docs/development/own-code.json"
TOLERANCE, MARGIN = 0.2, 20
LINK = re.compile(r"/queve-ai/queve-nano/(?:tree|blob)/main/([\w./-]+)\)")
ROW = re.compile(r"^\| ([^|*]+) \| (\d+) \| (\d+) \|", re.MULTILINE)


def problems(root: Path) -> list[str]:
    """The page links to the directories, and not to each file."""
    linked = set(LINK.findall((root / PAGE).read_text(encoding="utf-8")))
    paths = [path for place in PLACES for path in (root / place).rglob("*")]
    paths += root.glob("*.sh")
    existing = {
        path.relative_to(root)
        for path in paths
        if path.suffix in CODE and path.stat().st_size and "tests" not in path.parts
    }
    return [
        *(
            f"{path}: the reason of its directory is missing in {PAGE}"
            for path in sorted(existing)
            if not linked & {path.as_posix(), path.parent.as_posix()}
        ),
        *(
            f"{PAGE}: {name} does not exist"
            for name in sorted(linked)
            if not (root / name).exists()
        ),
    ]


def lines(path: Path) -> int:
    text = path.read_text(encoding="utf-8").splitlines()
    return sum(1 for line in text if line.strip() and not line.lstrip().startswith(("#", "//")))


def costs(root: Path) -> list[str]:
    """The tables of what each feature costs: approximate, but not old."""
    page = (root / PAGE).read_text(encoding="utf-8")
    features = json.loads((root / FILES).read_text(encoding="utf-8"))
    said = {row[0]: [int(cell) for cell in row[1:]] for row in ROW.findall(page)}
    found = [f"{PAGE}: {name} is not in {FILES}" for name in sorted(said.keys() - features.keys())]
    counted: set[str] = set()
    for name, parts in features.items():
        for index, kind in enumerate(("code", "tests")):
            counted.update(parts[kind])
            real = sum(lines(root / file) for file in parts[kind] if (root / file).exists())
            written = said.get(name, [0, 0])[index]
            if abs(real - written) > max(MARGIN, TOLERANCE * real):
                found.append(f"{PAGE}: {name}: {written} lines of {kind}, and there are {real}")
    paths = (path for place in (*PLACES, "tests") for path in (root / place).rglob("*.*"))
    existing = {path.relative_to(root).as_posix() for path in paths if path.suffix in CODE}
    return [
        *found,
        *(
            f"{path}: it is in no feature of {FILES}"
            for path in sorted(existing - counted)
            if (root / path).stat().st_size
        ),
        *(
            f"{FILES}: {path} does not exist"
            for path in sorted(counted)
            if not (root / path).exists()
        ),
    ]


def main() -> int:
    found = problems(Path.cwd()) + costs(Path.cwd())
    print("\n".join(found))
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
