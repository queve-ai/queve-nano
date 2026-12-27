"""Each part can be used without the others, so it only imports the base and itself."""

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2]
BASE = ROOT / "layers/models/python/nano"
# These modules of the base join the parts.
JOIN = {"__main__", "metrics", "web"}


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
    modules = [path for top in ("layers", "install") for path in ROOT.glob(f"{top}/**/*.py")]
    parts = {path.parent.name for path in modules if path.parent.name.startswith("nano_")}
    assert parts == {"nano_batches", "nano_install", "nano_nodes", "nano_web"}
    wrong = [
        f"{path.relative_to(ROOT)} imports {name}"
        for path in modules
        if path.parent != BASE or path.stem not in JOIN
        for name in sorted(imported(path) - {"nano", path.parent.name})
    ]
    assert not wrong, wrong
