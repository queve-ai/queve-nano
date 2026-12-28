#!/usr/bin/env python3
"""Fail if a user could take the documentation in development for the released one.

The README links to the product documentation through the tag of the latest release,
and every page of docs/product has a notice for whoever reads it in `main`.
"""

import json
import re
import sys
from pathlib import Path

NOTICE = """\
> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README]({}README.md) links to the documentation of the latest release."""
TAGGED = "https://github.com/queve-ai/queve-nano/tree/v{}/docs/product"
LINK = re.compile(r"[^\s()<>\[\]]*docs/product[^\s()<>\[\]]*")


def problems(root: Path) -> list[str]:
    version = json.loads((root / ".release-please-manifest.json").read_text())["."]
    expected = TAGGED.format(version)
    links = LINK.findall((root / "README.md").read_text())
    found = [
        f"README.md: {link} is not {expected}"
        for link in links
        if not f"{link}/".startswith(f"{expected}/")
    ]
    if not links:
        found.append(f"README.md: the link to {expected} is missing")
    for page in sorted((root / "docs/product").rglob("*.md")):
        up = "../" * (len(page.relative_to(root).parts) - 1)
        if NOTICE.format(up) not in page.read_text():
            found.append(f"{page.relative_to(root)}: the notice is missing")
    return found


def main() -> int:
    found = problems(Path.cwd())
    print("\n".join(found))
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
