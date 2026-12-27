import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_openspec_change.py"
ARCHIVED = "openspec/changes/archive/2030-01-02-add-keys/proposal.md"


def check(title, *paths):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        env={"PR_TITLE": title},
        input="".join(f"{p}\0" for p in paths),
        capture_output=True,
        text=True,
        check=False,
    ).returncode


@pytest.mark.parametrize("title", ["feat: x", "fix(keys): x", "refactor!: x", "build: x"])
def test_code_needs_an_archived_change(title):
    assert check(title, "src/nano/app.py") == 1
    assert check(title, "src/nano/app.py", "openspec/changes/add-keys/proposal.md") == 1
    assert check(title, "src/nano/app.py", ARCHIVED) == 0


@pytest.mark.parametrize("title", ["chore(main): release 1.0.0", "ci: x", "docs: x", "test: x"])
def test_exempt_types(title):
    assert check(title, "src/nano/app.py") == 0


def test_new_versions_are_exempt():
    assert check("fix(deps): update litellm to v1.2.3", "compose.release.yaml") == 0
    assert check("fix(keys): deps", "compose.release.yaml") == 1


def test_documentation_only_is_exempt():
    assert check("feat: x", "docs/guide.md") == 0
