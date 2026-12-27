"""Each part can be used without the others, so it only imports the base and itself."""

import ast
from pathlib import Path

SOURCE = Path(__file__).parents[2] / "src" / "nano"
PARTS = {
    "base": {"crypto", "database", "gateway", "hold", "release", "settings"},
    "batches": {"batch_file", "batches", "media", "worker"},
    "nodes": {"managed", "nodes", "owners"},
    "web": {"keys", "languages", "members", "pages", "people", "projects", "session"},
    # They join the parts.
    "platform": {"__init__", "__main__", "init", "metrics", "web"},
}


def imported(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module == "nano":
            found |= {name.name for name in node.names}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("nano."):
            found.add(str(node.module).split(".")[1])
        elif isinstance(node, ast.Import):
            found |= {n.name.split(".")[1] for n in node.names if n.name.startswith("nano.")}
    return found


def test_every_module_is_in_a_part() -> None:
    names = [name for part in PARTS.values() for name in part]
    assert sorted(names) == sorted(path.stem for path in SOURCE.glob("*.py"))


def test_no_part_needs_another_one() -> None:
    wrong = [
        f"{part}: {module} imports {name}"
        for part, modules in PARTS.items()
        if part != "platform"
        for module in sorted(modules)
        for name in sorted(imported(SOURCE / f"{module}.py") - modules - PARTS["base"])
    ]
    assert not wrong, wrong
