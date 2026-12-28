import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_docs.py"
URL = "https://github.com/queve-ai/queve-nano"


def check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True, check=False
    )


@pytest.fixture
def root(tmp_path):
    (tmp_path / ".release-please-manifest.json").write_text('{".": "0.2.0"}')
    (tmp_path / "README.md").write_text(f"[docs]: {URL}/tree/v0.2.0/docs/product\n")
    return tmp_path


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
