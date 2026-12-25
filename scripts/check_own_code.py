#!/usr/bin/env python3
"""Fail if a piece of own code does not say why an existing component is not used.

The reasons are in docs/development/own-code.md, with the lines that each feature costs.
"""

import re
import sys
from pathlib import Path

PAGE = "docs/development/own-code.md"
PLACES = ("src/nano", "config", "scripts")
CODE = {".py", ".sh"}
PRODUCT = ("src/nano/", "config/")
TOLERANCE = 0.2
FEATURE = re.compile(r"^\| [^|]+ \| (\d+) \| [^|]+ \| ([^|]+) \|$", re.MULTILINE)


def problems(root: Path) -> list[str]:
    listed = set(re.findall(r"`([\w./-]+\.(?:py|sh))`", (root / PAGE).read_text(encoding="utf-8")))
    paths = (path for place in PLACES for path in (root / place).rglob("*") if path.suffix in CODE)
    existing = {path.relative_to(root).as_posix() for path in paths}
    return [
        *(f"{path}: its reason is missing in {PAGE}" for path in sorted(existing - listed)),
        *(f"{PAGE}: {path} does not exist" for path in sorted(listed - existing)),
    ]


def lines(path: Path) -> int:
    text = path.read_text(encoding="utf-8").splitlines()
    return sum(1 for line in text if line.strip() and not line.lstrip().startswith(("#", "//")))


def costs(root: Path) -> list[str]:
    """The table of the features: approximate, but not old."""
    page = (root / PAGE).read_text(encoding="utf-8")
    counted: set[str] = set()
    found = []
    for said, where in FEATURE.findall(page):
        files = re.findall(r"`([^`]+)`", where)
        counted.update(files)
        real = sum(lines(root / file) for file in files if (root / file).exists())
        if abs(real - int(said)) > TOLERANCE * real:
            found.append(f"{PAGE}: it says {said} lines, and there are {real}: {files[0]}...")
    every = (path for place in PRODUCT for path in (root / place).rglob("*"))
    code = {path.relative_to(root).as_posix() for path in every if path.suffix in CODE}
    return found + [f"{path}: it is in no feature of {PAGE}" for path in sorted(code - counted)]


def main() -> int:
    found = problems(Path.cwd()) + costs(Path.cwd())
    print("\n".join(found))
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
