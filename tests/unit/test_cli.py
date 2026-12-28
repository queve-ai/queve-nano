from importlib.metadata import version

import pytest
from nano.__main__ import main


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"nano {version('nano')}"


def test_serve(monkeypatch):
    calls = []
    monkeypatch.setattr("uvicorn.run", lambda app, **options: calls.append((app, options)))
    main(["serve", "batches", "--port", "9000"])
    ((app, options),) = calls
    assert "/v1/batches" in {route.path for route in app.routes}
    assert options == {"host": "127.0.0.1", "port": 9000}
