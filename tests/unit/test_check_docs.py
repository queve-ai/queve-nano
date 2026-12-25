import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_docs.py"
URL = "https://github.com/queve-ai/queve-nano"
NOTICE = """\
> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.
"""


@pytest.fixture
def root(tmp_path):
    (tmp_path / ".release-please-manifest.json").write_text('{".": "0.2.0"}')
    (tmp_path / "README.md").write_text(f"[docs]: {URL}/tree/v0.2.0/docs/product\n")
    (tmp_path / "docs/product").mkdir(parents=True)
    (tmp_path / "docs/product/README.md").write_text(f"# Docs\n\n{NOTICE}")
    return tmp_path


def check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True, check=False
    )


def test_accepts_a_link_to_the_latest_release(root):
    assert check(root).returncode == 0


@pytest.mark.parametrize(
    "link",
    [
        "docs/product/chat.md",
        f"{URL}/tree/main/docs/product",
        f"{URL}/tree/v0.1.0/docs/product",
    ],
)
def test_rejects_a_link_to_other_documentation(root, link):
    with (root / "README.md").open("a") as readme:
        readme.write(f"[Chat]({link})\n")
    result = check(root)
    assert result.returncode == 1
    assert link in result.stdout


def test_requires_the_link_to_the_documentation(root):
    (root / "README.md").write_text("Nothing\n")
    assert check(root).returncode == 1


def test_requires_the_notice_in_every_page(root):
    (root / "docs/product/chat.md").write_text("# Chat\n")
    result = check(root)
    assert result.returncode == 1
    assert "docs/product/chat.md" in result.stdout


def test_the_notice_links_to_the_readme_from_any_folder(root):
    page = root / "docs/product/users/chat.md"
    page.parent.mkdir()
    page.write_text(f"# Chat\n\n{NOTICE}")
    assert check(root).returncode == 1
    page.write_text(f"# Chat\n\n{NOTICE}".replace("../../README.md", "../../../README.md"))
    assert check(root).returncode == 0
