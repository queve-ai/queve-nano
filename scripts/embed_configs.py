#!/usr/bin/env python3
"""Write the Compose file of each module in a release: with its version, and without other files.

scripts/embed_configs.py 0.8.0 directory
"""

import re
import shutil
import sys
from pathlib import Path

HEADER = """\
# `nano init` writes this file, and each upgrade writes it again. Your changes go in .env, or
# in a file compose.override.yaml next to that one.
"""
ROOT = Path(__file__).parents[1]
CONFIG = re.compile(r"^    file: (\S+)\n", re.MULTILINE)


def embed(match: re.Match[str]) -> str:
    # Compose replaces variables in the content.
    text = (ROOT / match[1]).read_text(encoding="utf-8").replace("$", "$$")
    lines = [f"      {line}".rstrip() for line in text.splitlines()]
    return "    content: |\n" + "\n".join(lines) + "\n"


def published(path: Path, version: str) -> str:
    text = path.read_text(encoding="utf-8")
    text = text.replace("image: queveai/queve-nano:edge", f"image: queveai/queve-nano:{version}")
    return HEADER + CONFIG.sub(embed, text)


def main(version: str, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for declared in ROOT.glob("editions/**/module.json"):
        name = "-".join(declared.parent.relative_to(ROOT / "editions").parts)
        text = published(declared.with_name("compose.yaml"), version)
        (target / f"{name}.yaml").write_text(text, encoding="utf-8")
        shutil.copyfile(declared, target / f"{name}.json")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
