from importlib.metadata import version

from nano.web import app
from starlette.testclient import TestClient


def test_health():
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": version("nano")}
