import subprocess
import sys
from pathlib import Path

import pytest

SPANISH = (Path(__file__).parent / "data" / "spanish.txt").read_text(encoding="utf-8")
SCRIPT = Path(__file__).parents[2] / "scripts" / "check_english.py"


def check(tmp_path, text, name="page.md"):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), name],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Members spend from the project budget times margin ÷ people — 80 %.\n",
        "Visit Los Angeles and La Paz\n",
        "del rows[0]  # para 1\n",
    ],
)
def test_english_passes(tmp_path, text):
    assert check(tmp_path, text).returncode == 0


@pytest.mark.parametrize(
    "text",
    [
        "the a\u00f1o field\n",
        "\u00bfok?\n",
        SPANISH,
    ],
)
def test_spanish_fails_with_its_line(tmp_path, text):
    result = check(tmp_path, f"First line\n{text}")
    assert result.returncode == 1
    assert "page.md:2" in result.stdout


def test_test_data_and_translations_are_excluded(tmp_path):
    assert (
        check(tmp_path, "a\u00f1o\n", "editions/web-admin/python/nano_web/locale/es.po").returncode
        == 0
    )
    assert check(tmp_path, "a\u00f1o\n", "tests/data/names.txt").returncode == 0
