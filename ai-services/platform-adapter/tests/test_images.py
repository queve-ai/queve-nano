"""What the images of this folder start, which no other test runs."""

import ast
import re
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
# How long Caddy keeps a connection without use to what it has behind, by default (docs/design/addresses.md, 10).
OF_THE_PROXY = 120


@pytest.mark.parametrize("name", ["Dockerfile", "service.Dockerfile", "container/Dockerfile"])
def test_the_proxy_closes_an_idle_connection_before_the_server(name):
    """The 2 s of gunicorn are fewer than those of the proxy: a request sent just when the server closed got no answer."""
    command = (HERE / name).read_text().split("\nCMD ")[1]
    found = re.search(r'--keep-alive"?,? "?(\d+)', command)
    assert found and int(found[1]) > OF_THE_PROXY


def test_the_image_of_the_adapter_has_every_module_that_its_own_import():
    """Its modules and its tests are copied one by one: one that is not there fails only when the image runs."""
    copied = [HERE / path for line in re.findall(r"^COPY (.+) \S+$", (HERE / "Dockerfile").read_text(), re.M)
              for path in line.split() if path.endswith(".py")]
    names = {path.stem for path in copied}
    ours = {path.stem for folder in (HERE, HERE / "tests") for path in folder.glob("*.py")}
    missing = {f"{path.name}: {name}" for path in copied for node in ast.walk(ast.parse(path.read_text()))
               for name in ([node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names] if isinstance(node, ast.Import) else [])
               if name in ours - names}
    assert names and not missing
