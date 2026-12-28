#!/usr/bin/env python3
"""Fail if the README links to documentation that is not the one of the latest release."""

import json
import re
import sys
from pathlib import Path

TAGGED = "https://github.com/queve-ai/queve-nano/tree/v{}/docs/product"
LINK = re.compile(r"[^\s()<>\[\]]*docs/product[^\s()<>\[\]]*")


def problems(root: Path) -> list[str]:
    version = json.loads((root / ".release-please-manifest.json").read_text())["."]
    expected = TAGGED.format(version)
    links = LINK.findall((root / "README.md").read_text())
    if not links:
        return [f"README.md: the link to {expected} is missing"]
    return [
        f"README.md: {link} is not {expected}"
        for link in links
        if not f"{link}/".startswith(f"{expected}/")
    ]


def main() -> int:
    found = problems(Path.cwd())
    print("\n".join(found))
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
