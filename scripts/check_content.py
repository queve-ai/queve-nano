#!/usr/bin/env python3
"""Fail if the repository contains terms from a private blocklist.

The list (one term per line) is read from the CONTENT_BLOCKLIST environment
variable or, if it is not set, from ~/.config/queve-nano/blocklist. It is never
stored in the repository, and a matching term is never printed: only where it is.

Matching ignores case, accents and line breaks. Terms of up to three characters
only match whole words.
"""

import argparse
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

SHORT_TERM = 3


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def term_pattern(term: str) -> str:
    pattern = r"\s+".join(re.escape(word) for word in normalize(term).split())
    if len(term) <= SHORT_TERM:
        pattern = rf"(?<![^\W_]){pattern}(?![^\W_])"
    return pattern


def load_blocklist() -> re.Pattern[str] | None:
    text = os.environ.get("CONTENT_BLOCKLIST", "")
    if not text.strip():
        config_home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
        path = Path(config_home) / "queve-nano" / "blocklist"
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
    terms = [line.strip() for line in text.splitlines() if line.strip()]
    return re.compile("|".join(map(term_pattern, terms))) if terms else None


def matching_lines(blocklist: re.Pattern[str], text: str) -> list[int]:
    text = normalize(text)
    return sorted({text.count("\n", 0, m.start()) + 1 for m in blocklist.finditer(text)})


def tracked_files() -> list[str]:
    output = subprocess.run(["git", "ls-files", "-z"], check=True, capture_output=True).stdout
    return [os.fsdecode(name) for name in output.split(b"\0") if name]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", help="files to check (default: all tracked files)")
    parser.add_argument("--env", action="append", metavar="NAME", help="check variables instead")
    parser.add_argument("--require", action="store_true", help="fail if there is no blocklist")
    args = parser.parse_args()

    blocklist = load_blocklist()
    if blocklist is None:
        print("No content blocklist configured: check skipped.", file=sys.stderr)
        return 2 if args.require else 0

    problems = []
    if args.env:
        for name in args.env:
            lines = matching_lines(blocklist, os.environ.get(name, ""))
            problems += [f"{name}:{line}: blocked content" for line in lines]
    else:
        for number, name in enumerate(args.files or tracked_files(), start=1):
            shown = name
            if blocklist.search(normalize(name)):
                shown = f"<file {number}, name withheld>"
                problems.append(f"{shown}: blocked content in the file name")
            path = Path(name)
            if path.is_file():
                text = path.read_bytes().decode("utf-8", errors="replace")
                lines = matching_lines(blocklist, text)
                problems += [f"{shown}:{line}: blocked content" for line in lines]

    print("\n".join(problems) or "No blocked content.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
