from importlib.metadata import version
from pathlib import Path

import pytest
from nano import part
from nano.web import create_app
from starlette.testclient import TestClient


@pytest.mark.parametrize("name", part.names())
def test_health(name: str) -> None:
    response = TestClient(create_app(name)).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": version("nano")}


def test_every_part_is_found() -> None:
    root = Path(__file__).parents[2]
    packages = [path.name for path in root.glob("**/python/nano_*") if ".venv" not in path.parts]
    assert part.names() == sorted(name.removeprefix("nano_") for name in packages)
