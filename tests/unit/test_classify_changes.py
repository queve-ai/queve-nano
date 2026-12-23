import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "classify_changes.py"


def classify(*paths):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input="".join(f"{p}\0" for p in paths),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.mark.parametrize(
    "paths",
    [["README.md"], ["docs/a/diagram.svg", "openspec/config.yaml"], ["LICENSE"]],
)
def test_documentation_only(paths):
    assert classify(*paths) == "code=false"


@pytest.mark.parametrize(
    "paths",
    [["src/nano/app.py"], ["README.md", "Dockerfile"], [".github/workflows/ci.yml"], []],
)
def test_code(paths):
    assert classify(*paths) == "code=true"
