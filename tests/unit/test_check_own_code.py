import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_own_code.py"


@pytest.fixture
def root(tmp_path):
    for place in ("src/nano", "config", "scripts", "docs/development"):
        (tmp_path / place).mkdir(parents=True)
    (tmp_path / "src/nano/web.py").touch()
    (tmp_path / "docs/development/own-code.md").write_text("| `src/nano/web.py` | Why |\n")
    return tmp_path


def check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True, check=False
    )


def test_accepts_code_with_its_reason(root):
    assert check(root).returncode == 0


def test_rejects_code_without_its_reason(root):
    (root / "config/hook.sh").touch()
    result = check(root)
    assert result.returncode == 1
    assert "config/hook.sh" in result.stdout


def test_rejects_the_reason_of_code_that_no_longer_exists(root):
    (root / "src/nano/web.py").unlink()
    assert check(root).returncode == 1
