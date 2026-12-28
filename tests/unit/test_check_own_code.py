import json
import subprocess
import sys
from pathlib import Path

import pytest

GITHUB = "https://github.com/queve-ai/queve-nano/tree/main"
SCRIPT = Path(__file__).parents[2] / "scripts" / "check_own_code.py"


@pytest.fixture
def root(tmp_path):
    for place in ("layers/web", "scripts", "docs/development"):
        (tmp_path / place).mkdir(parents=True)
    (tmp_path / "layers/web/web.py").write_text("# A comment\n\n" + "x = 1\n" * 100)
    (tmp_path / "docs/development/code-overview.md").write_text(
        f"| Web | 110 | 0 | Nothing |\n\n[`layers/web`]({GITHUB}/layers/web)\n"
    )
    files = {"Web": {"code": ["layers/web/web.py"], "tests": []}}
    (tmp_path / "docs/development/own-code.json").write_text(json.dumps(files))
    return tmp_path


def check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True, check=False
    )


def test_accepts_code_with_its_reason(root):
    assert check(root).returncode == 0


def test_rejects_a_directory_without_its_reason(root):
    (root / "layers/hook").mkdir()
    (root / "layers/hook/hook.sh").write_text("true\n")
    result = check(root)
    assert result.returncode == 1
    assert "layers/hook/hook.sh: the reason of its directory is missing" in result.stdout


def test_rejects_the_reason_of_code_that_no_longer_exists(root):
    (root / "layers/web/web.py").unlink()
    (root / "layers/web").rmdir()
    assert "layers/web does not exist" in check(root).stdout


def test_rejects_an_old_number_of_lines(root):
    (root / "layers/web/web.py").write_text("x = 1\n" * 200)
    result = check(root)
    assert result.returncode == 1
    assert "110 lines of code, and there are 200" in result.stdout


def test_rejects_code_in_no_feature(root):
    (root / "layers/web/hook.sh").write_text("true\n")
    assert "layers/web/hook.sh: it is in no feature" in check(root).stdout
