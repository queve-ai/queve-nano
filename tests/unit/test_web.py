from importlib.metadata import version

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
    assert part.names() == ["batches", "install", "nodes", "web"]
