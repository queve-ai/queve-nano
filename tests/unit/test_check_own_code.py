import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_own_code.py"


@pytest.fixture
def root(tmp_path):
    for place in ("src/nano", "config", "scripts", "docs/development"):
        (tmp_path / place).mkdir(parents=True)
    (tmp_path / "src/nano/web.py").write_text("# A comment\n\n" + "x = 1\n" * 100)
    (tmp_path / "docs/development/own-code.md").write_text(
        "| Web | 110 | 0 | Nothing |\n\n`src/nano/web.py`\n"
    )
    files = {"Web": {"code": ["src/nano/web.py"], "tests": []}}
    (tmp_path / "docs/development/own-code.json").write_text(json.dumps(files))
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


def test_rejects_an_old_number_of_lines(root):
    (root / "src/nano/web.py").write_text("x = 1\n" * 200)
    result = check(root)
    assert result.returncode == 1
    assert "110 lines of code, and there are 200" in result.stdout


def test_rejects_code_in_no_feature(root):
    (root / "config/hook.sh").write_text("true\n")
    with (root / "docs/development/own-code.md").open("a") as page:
        page.write("| `config/hook.sh` | Why |\n")
    assert "config/hook.sh: it is in no feature" in check(root).stdout
