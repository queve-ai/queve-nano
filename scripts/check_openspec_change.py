#!/usr/bin/env python3
"""Fail if a pull request changes code without its archived OpenSpec change.

Reads the changed paths (NUL-separated) from the standard input and the title from
the PR_TITLE environment variable. The types in EXEMPT do not need a change.
"""

import os
import re
import sys

from classify_changes import is_documentation

EXEMPT = frozenset({"chore", "ci", "docs", "test"})
ARCHIVED = re.compile(r"openspec/changes/archive/[^/]+/")


def main() -> int:
    kind = re.match(r"[a-z]*", os.environ.get("PR_TITLE", ""))
    paths = [path for path in sys.stdin.read().split("\0") if path]
    if (
        (kind and kind.group() in EXEMPT)
        or all(map(is_documentation, paths))
        or any(map(ARCHIVED.match, paths))
    ):
        return 0
    print("This pull request changes code without an archived OpenSpec change.")
    print("Run 'openspec archive <change-id>' or use one of these types in the title:")
    print(", ".join(sorted(EXEMPT)))
    return 1


if __name__ == "__main__":
    sys.exit(main())
