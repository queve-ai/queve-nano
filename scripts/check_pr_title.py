#!/usr/bin/env python3
"""Fail if the PR_TITLE environment variable is not a Conventional Commits title.

Pull requests are squash-merged, so the title becomes the commit subject.
"""

import os
import re
import sys

TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "test")
TITLE = re.compile(rf"(?:{'|'.join(TYPES)})(?:\([a-z0-9][a-z0-9._/-]*\))?!?: \S.*(?<![.\s])")


def main() -> int:
    if TITLE.fullmatch(os.environ.get("PR_TITLE", "")):
        return 0
    print("The title must look like 'type(scope): summary', without a final full stop.")
    print(f"Types: {', '.join(TYPES)}.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
