"""The whole path without queve: a program asks summary_now, in its process as it is deployed (service.Dockerfile), which
asks the adapter, which asks the double of a model."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from queve_common import model_doubles

from running import CREDENTIAL, PERSON_KEY, SERVICE, UPSTREAM_KEY, apart, gunicorn

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def models():
    yield from model_doubles.running("vllm", key=UPSTREAM_KEY, token_seconds=0)


@pytest.fixture(scope="module")
def service(models, tmp_path_factory):
    folder = tmp_path_factory.mktemp("service")
    with apart(folder / "adapter", ADAPTER_OPENAI_URL=f"{models[0]}/v1") as platform:
        # Nothing of the environment of the tests: only what the image gives.
        environ = {"PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT / "services"), "PYTHONDONTWRITEBYTECODE": "1", "QUEVE_LANGUAGE": "es",
                   "DJANGO_SETTINGS_MODULE": "queve_service.deployed.settings", "QUEVE_SERVICE": SERVICE,
                   "PLATFORM_URL": platform.url, "PLATFORM_TOKEN": CREDENTIAL, "SERVICE_SECRET_KEY": "of-the-tests",
                   "SERVICE_DB": str(folder / "service.sqlite3")}
        subprocess.run([sys.executable, "-m", "django", "migrate", "--no-input"], env=environ, cwd=folder, check=True,
                       capture_output=True)
        with gunicorn("django.core.wsgi:get_wsgi_application()", folder, environ, folder / "log") as url:
            yield url, folder


def summarize(url: str, body: dict, key: str = PERSON_KEY, **headers) -> httpx.Response:
    return httpx.post(f"{url}/api/queve/v1/summary_now", json=body, timeout=30,
                      headers={**({"Authorization": f"Bearer {key}"} if key else {}), **headers})


def test_a_text_is_summarised(service):
    url, _ = service
    assert httpx.get(f"{url}/health").status_code == 200
    answer = summarize(url, {"text": "Un texto largo."})
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"summary": "Respuesta simulada: Un texto largo.", "characters": 15}


def test_what_is_wrong_is_refused_as_in_queve(service):
    url, folder = service
    for given, status, code in (
            (summarize(url, {"text": "Hola"}, "sk-of-nobody"), 401, "invalid_api_key"),
            (summarize(url, {"text": "Hola"}, ""), 401, "missing_token"),
            (summarize(url, {"text": "Hola"}, "", **{"X-Forwarded-User": "ana", "X-Queve-Person": "ana"}), 401, "missing_token"),
            (summarize(url, {"text": " "}), 400, "missing_text")):
        assert (given.status_code, given.json()["error"]["code"]) == (status, code), given.text
    assert not [s for s in (PERSON_KEY, UPSTREAM_KEY, CREDENTIAL) if s in (folder / "log").read_text()]


def test_the_calls_back_need_a_credential(service):
    url, _ = service
    assert httpx.post(f"{url}/internal/summary_now/v1/hooks/events", json={}).status_code in (401, 403)
