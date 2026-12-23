#!/usr/bin/env python3
"""Read changed paths (NUL-separated) and print whether any of them is not documentation.

An empty list counts as code, so that a failure to compute it never skips the tests.
"""

import sys
from pathlib import PurePosixPath


def is_documentation(path: str) -> bool:
    return (
        path.startswith(("docs/", "openspec/"))
        or path == "LICENSE"
        or PurePosixPath(path).suffix == ".md"
    )


def main() -> None:
    paths = [path for path in sys.stdin.read().split("\0") if path]
    code = not paths or not all(map(is_documentation, paths))
    print(f"code={str(code).lower()}")


if __name__ == "__main__":
    main()
