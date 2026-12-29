import json
import subprocess
import sys
from pathlib import Path

import pytest

GITHUB = "https://github.com/queve-ai/queve-nano/tree/main"
SCRIPT = Path(__file__).parents[2] / "scripts" / "check_own_code.py"


@pytest.fixture
def root(tmp_path):
    for place in ("editions/web-admin", "scripts", "docs/development"):
        (tmp_path / place).mkdir(parents=True)
    (tmp_path / "editions/web-admin/web.py").write_text("# A comment\n\n" + "x = 1\n" * 100)
    (tmp_path / "docs/development/code-overview.md").write_text(
        f"| Web | 110 | 0 | Nothing |\n\n[`editions/web-admin`]({GITHUB}/editions/web-admin)\n"
    )
    files = {"Web": {"code": ["editions/web-admin/web.py"], "tests": []}}
    (tmp_path / "docs/development/own-code.json").write_text(json.dumps(files))
    return tmp_path


def check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True, check=False
    )


def test_accepts_code_with_its_reason(root):
    assert check(root).returncode == 0


def test_rejects_a_directory_without_its_reason(root):
    (root / "editions/hook").mkdir()
    (root / "editions/hook/hook.sh").write_text("true\n")
    result = check(root)
    assert result.returncode == 1
    assert "editions/hook/hook.sh: the reason of its directory is missing" in result.stdout


def test_rejects_the_reason_of_code_that_no_longer_exists(root):
    (root / "editions/web-admin/web.py").unlink()
    (root / "editions/web-admin").rmdir()
    assert "editions/web-admin does not exist" in check(root).stdout


def test_rejects_an_old_number_of_lines(root):
    (root / "editions/web-admin/web.py").write_text("x = 1\n" * 200)
    result = check(root)
    assert result.returncode == 1
    assert "110 lines of code, and there are 200" in result.stdout


def test_rejects_code_in_no_feature(root):
    (root / "editions/web-admin/hook.sh").write_text("true\n")
    assert "editions/web-admin/hook.sh: it is in no feature" in check(root).stdout


SUMMARY = """\
**[Web edition](#the-web-edition)**
Some {said} lines more

## The web edition

| Web | 100 | 0 | Nothing |
| **Total** | **{total}** | **0** | |

[`editions/web-admin`]({github}/editions/web-admin)
"""


def test_accepts_the_right_sums(root):
    page = SUMMARY.format(said=100, total=100, github=GITHUB)
    (root / "docs/development/code-overview.md").write_text(page)
    assert check(root).stdout.strip() == ""


def test_rejects_a_total_that_is_not_the_sum(root):
    page = SUMMARY.format(said=100, total=90, github=GITHUB)
    (root / "docs/development/code-overview.md").write_text(page)
    assert "The web edition: the total says 90 and 0, and it is 100 and 0" in check(root).stdout


def test_rejects_an_old_summary(root):
    page = SUMMARY.format(said=60, total=100, github=GITHUB)
    (root / "docs/development/code-overview.md").write_text(page)
    assert "#the-web-edition: the summary says 60 lines, and there are 100" in check(root).stdout
