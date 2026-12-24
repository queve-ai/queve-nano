#!/usr/bin/env python3
"""Fail if a piece of own code does not say why an existing component is not used.

The reasons are in docs/development/own-code.md.
"""

import re
import sys
from pathlib import Path

PAGE = "docs/development/own-code.md"
PLACES = ("src/nano", "config", "scripts")
CODE = {".py", ".sh"}


def problems(root: Path) -> list[str]:
    listed = set(re.findall(r"`([\w./-]+\.(?:py|sh))`", (root / PAGE).read_text(encoding="utf-8")))
    paths = (path for place in PLACES for path in (root / place).rglob("*") if path.suffix in CODE)
    existing = {path.relative_to(root).as_posix() for path in paths}
    return [
        *(f"{path}: its reason is missing in {PAGE}" for path in sorted(existing - listed)),
        *(f"{PAGE}: {path} does not exist" for path in sorted(listed - existing)),
    ]


def main() -> int:
    found = problems(Path.cwd())
    print("\n".join(found))
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
