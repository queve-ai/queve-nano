"""Each part can be used without the others, so it only imports the base and itself."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).parents[2]


def imported(path: Path) -> set[str]:
    """The packages of the project that a module uses."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            found.add(str(node.module).partition(".")[0])
        elif isinstance(node, ast.Import):
            found |= {name.name.partition(".")[0] for name in node.names}
    return {name for name in found if name == "nano" or name.startswith("nano_")}


def test_no_part_needs_another_one() -> None:
    modules = [
        path for top in ("editions", "install") for path in ROOT.glob(f"{top}/**/python/*/*.py")
    ]
    assert modules
    wrong = [
        f"{path.relative_to(ROOT)} imports {name}"
        for path in modules
        for name in sorted(imported(path) - {"nano", path.parent.name})
    ]
    assert not wrong, wrong


def test_an_edition_does_not_mention_the_larger_ones() -> None:
    """What a larger one needs, it adds itself."""
    services = r"librechat|ferretdb/ferretdb.*chat|editions/ai-services|CHAT_API|chat:3080"
    upper = {
        "models-api": rf"keycloak|editions/web-admin|web:8000|{services}",
        "web-admin": services,
    }
    files = {".caddy", ".json", ".py", ".sh", ".yaml", ""}
    wrong = [
        f"{path.relative_to(ROOT)}: {found[0]}"
        for edition, words in upper.items()
        for path in (ROOT / "editions" / edition).rglob("*")
        if path.is_file() and path.suffix in files
        if (found := re.search(words, path.read_text(encoding="utf-8"), re.IGNORECASE))
    ]
    assert not wrong, wrong
