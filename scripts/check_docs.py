#!/usr/bin/env python3
"""Fail if a user could take the documentation in development for the released one.

The README links to the product documentation through the tag of the latest release. A page
of the product that has changed after it has a notice, and the others do not. While a release is
prepared its tag does not exist yet, so no page has it. With --fix, it writes and removes them.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

NOTICE = """\
> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](https://github.com/queve-ai/queve-nano#documentation) links to the documentation of the
> latest release.

"""
WRITTEN = re.compile(r"> \[!NOTE\]\n> In the `main` branch, this page .*\n(?:>.*\n)*\n?")
TAGGED = "https://github.com/queve-ai/queve-nano/tree/v{}/docs/product"
LINK = re.compile(r"[^\s()<>\[\]]*docs/product[^\s()<>\[\]]*")


def git(root: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(["git", *args], cwd=root, stdout=subprocess.PIPE, text=True, check=check)
    return done.stdout


def is_released(root: Path, tag: str) -> bool:
    """Whether the tag exists. A clone may not have it yet."""
    if not git(root, "tag", "--list", tag) and git(root, "ls-remote", "origin", f"refs/tags/{tag}"):
        git(root, "fetch", "--quiet", "--no-tags", "origin", f"refs/tags/{tag}:refs/tags/{tag}")
    return bool(git(root, "tag", "--list", tag))


def right(root: Path, page: Path, tag: str | None) -> str:
    """The page, with the notice only if it has changed after the tag."""
    text = WRITTEN.sub("", page.read_text(encoding="utf-8"))
    name = page.relative_to(root).as_posix()
    if tag is None or (
        git(root, "ls-tree", "--name-only", tag, name)
        and WRITTEN.sub("", git(root, "show", f"{tag}:{name}")) == text
    ):
        return text
    title, _, rest = text.partition("\n\n")
    return f"{title}\n\n{NOTICE}{rest}"


def main() -> int:
    root = Path.cwd()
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
    tag = f"v{version}" if is_released(root, f"v{version}") else None
    for page in sorted([root / "docs/README.md", *(root / "docs/product").rglob("*.md")]):
        text = right(root, page, tag)
        if text == page.read_text(encoding="utf-8"):
            continue
        if "--fix" in sys.argv:
            page.write_text(text, encoding="utf-8")
        else:
            found.append(
                f"{page.relative_to(root)}: the notice is missing, or is not needed."
                " Run: python3 scripts/check_docs.py --fix"
            )
    print("\n".join(found))
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
