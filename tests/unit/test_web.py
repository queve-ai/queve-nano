from importlib.metadata import version

from starlette.testclient import TestClient

from nano.web import app


def test_health():
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": version("nano")}
