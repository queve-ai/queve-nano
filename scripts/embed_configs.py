#!/usr/bin/env python3
"""Write the Compose file that is published: with one version, and without other files.

Docker Compose publishes a file with local `configs` without any error, but then it
does not start on another machine.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
CONFIG = re.compile(r"^    file: (\S+)\n", re.MULTILINE)


def embed(match: re.Match[str]) -> str:
    # Compose replaces variables in the content.
    text = (ROOT / match[1]).read_text(encoding="utf-8").replace("$", "$$")
    lines = [f"      {line}".rstrip() for line in text.splitlines()]
    return "    content: |\n" + "\n".join(lines) + "\n"


def published(version: str) -> str:
    text = (ROOT / "compose.release.yaml").read_text(encoding="utf-8")
    text = text.replace("image: queveai/queve-nano:edge", f"image: queveai/queve-nano:{version}")
    return CONFIG.sub(embed, text)


if __name__ == "__main__":
    sys.stdout.write(published(sys.argv[1]))
