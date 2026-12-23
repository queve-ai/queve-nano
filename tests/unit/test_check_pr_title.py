import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_pr_title.py"


def check(title):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], env={"PR_TITLE": title}, capture_output=True, check=False
    ).returncode


@pytest.mark.parametrize(
    "title",
    [
        "feat(keys): add a page",
        "fix!: drop a field",
        "docs: explain it",
        "chore(main): release 0.1.0",
    ],
)
def test_valid(title):
    assert check(title) == 0


@pytest.mark.parametrize(
    "title",
    ["", "Add a page", "feat:missing space", "feature: x", "feat(): x", "feat: x.", "feat: a\nb"],
)
def test_invalid(title):
    assert check(title) == 1
