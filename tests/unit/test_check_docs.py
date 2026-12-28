import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_docs.py"
URL = "https://github.com/queve-ai/queve-nano"


def git(root, *args):
    subprocess.run(["/usr/bin/git", *args], cwd=root, check=True, capture_output=True)


def check(root, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=root, capture_output=True, text=True, check=False
    )


@pytest.fixture
def root(tmp_path):
    """A clone where 0.2.0 has been released, and nothing has changed after it."""
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    (origin / "docs/product/users").mkdir(parents=True)
    (origin / ".release-please-manifest.json").write_text('{".": "0.2.0"}')
    (origin / "README.md").write_text(f"[docs]: {URL}/tree/v0.2.0/docs/product\n")
    (origin / "docs/product/README.md").write_text("# Docs\n\nThe index.\n")
    (origin / "docs/product/users/chat.md").write_text("# Chat\n\nHow to talk.\n")
    git(origin, "init", "--quiet")
    git(origin, "add", ".")
    identity = ("-c", "user.name=test", "-c", "user.email=test@example.org")
    git(origin, *identity, "commit", "--quiet", "--message", "0.2.0")
    git(origin, "tag", "v0.2.0")
    git(tmp_path, "clone", "--quiet", "--no-tags", str(origin), str(clone))
    return clone


@pytest.mark.parametrize("page", ["", "/users/chat.md"])
def test_accepts_the_documentation_of_the_release(root, page):
    with (root / "README.md").open("a") as readme:
        readme.write(f"[Page]({URL}/tree/v0.2.0/docs/product{page})\n")
    assert check(root).returncode == 0


@pytest.mark.parametrize(
    "link",
    ["docs/product/README.md", f"{URL}/tree/main/docs/product", f"{URL}/tree/v0.1.0/docs/product"],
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


def test_only_a_page_that_has_changed_has_the_notice(root):
    pages = root / "docs/product"
    chat = pages / "users/chat.md"
    chat.write_text("# Chat\n\nHow to talk better.\n")
    (pages / "new.md").write_text("# New\n\nIt was not there.\n")
    result = check(root)
    assert result.returncode == 1
    assert "users/chat.md" in result.stdout
    assert "new.md" in result.stdout
    assert "docs/product/README.md" not in result.stdout

    assert check(root, "--fix").returncode == 0
    assert check(root).returncode == 0
    assert "[README](../../../README.md)" in chat.read_text()
    assert chat.read_text().startswith("# Chat\n\n> [!NOTE]\n")
    assert chat.read_text().endswith("release.\n\nHow to talk better.\n")
    assert "NOTE" not in (pages / "README.md").read_text()


def test_a_new_release_has_no_notice(root):
    chat = root / "docs/product/users/chat.md"
    changed = "# Chat\n\nHow to talk better.\n"
    chat.write_text(changed)
    check(root, "--fix")
    assert chat.read_text() != changed
    # The pull request of the release changes the version, and its tag does not exist yet.
    for name in (".release-please-manifest.json", "README.md"):
        (root / name).write_text((root / name).read_text().replace("0.2.0", "0.3.0"))
    assert check(root).returncode == 1
    assert check(root, "--fix").returncode == 0
    assert chat.read_text() == changed
