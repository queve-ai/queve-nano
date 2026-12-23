"""The private terms used here are invented; the real list never enters the repository."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_content.py"
TERMS = "Acme Widgets\n\u00c1lamo\nxyz\n10.9.8.\n"


@pytest.fixture
def run(tmp_path):
    def _run(*args, blocklist=TERMS, env=None, name="notes.md", content=None):
        full_env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), **(env or {})}
        if blocklist is not None:
            full_env["CONTENT_BLOCKLIST"] = blocklist
        if content is not None:
            (tmp_path / name).write_text(content, encoding="utf-8")
            args = (*args, name)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=tmp_path,
            env=full_env,
            capture_output=True,
            text=True,
            check=False,
        )

    return _run


def test_clean_file_passes(run):
    assert run(content="Nothing to see here\n").returncode == 0


@pytest.mark.parametrize(
    "text",
    [
        "by ACME widgets",
        "by Acme\nWidgets",
        "in alamo",
        "in \u00c1lamo",
        "an XYZ b",
        "http://10.9.8.7/",
    ],
)
def test_blocked_terms_fail(run, text):
    assert run(content=f"first line\n{text}\n").returncode == 1


def test_short_terms_only_match_whole_words(run):
    assert run(content="wxyzw\n").returncode == 0


def test_reports_file_and_line_but_never_the_term(run):
    result = run(content="one\ntwo\nby Acme Widgets\n")
    assert "notes.md:3" in result.stdout
    assert "acme" not in (result.stdout + result.stderr).lower()


def test_blocked_file_name_is_not_printed(run):
    result = run(name="alamo.md", content="by Acme Widgets\n")
    assert result.returncode == 1
    assert "alamo" not in (result.stdout + result.stderr).lower()


def test_text_from_environment(run):
    result = run("--env", "PR_TITLE", env={"PR_TITLE": "feat: acme widgets"})
    assert result.returncode == 1
    assert "PR_TITLE:1" in result.stdout


def test_reads_the_list_from_the_user_configuration(run, tmp_path):
    config = tmp_path / ".config" / "queve-nano"
    config.mkdir(parents=True)
    (config / "blocklist").write_text(TERMS, encoding="utf-8")
    assert run(blocklist=None, content="alamo\n").returncode == 1


def test_missing_list_is_a_warning_unless_required(run):
    assert run(blocklist=None, content="alamo\n").returncode == 0
    assert run("--require", blocklist=None, content="alamo\n").returncode == 2
    assert run("--require", blocklist=" \n", content="alamo\n").returncode == 2
