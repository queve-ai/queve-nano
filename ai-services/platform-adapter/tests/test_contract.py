"""What the adapter answers against the contract of the services (config/api/queve-internal-v1.yaml), and against the
doubles of queve with which the services are tested: a field that a service sees in its tests and does not find here fails
only when it is deployed."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import yaml
from jsonschema import Draft202012Validator
from queve_common import model_doubles
from queve_service import model_contract
from queve_service.double import Double

from running import MODES, PERSON_KEY, SERVICE, UPSTREAM_KEY, context

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = yaml.safe_load((ROOT / "config/api/queve-internal-v1.yaml").read_text(encoding="utf-8"))
OWNERS = [{"project": "0000000001", "subject": ""}, {"project": "0000000001", "subject": "ana"}]


@pytest.fixture(scope="module")
def models():
    yield from model_doubles.running("vllm", key=UPSTREAM_KEY, token_seconds=0)


@pytest.fixture(params=MODES)
def platform(request, models, tmp_path):
    """The adapter as a service apart, and in the process of the services: the same answers."""
    with MODES[request.param](tmp_path, ADAPTER_OPENAI_URL=f"{models[0]}/v1") as running:
        yield running


@pytest.fixture
def conn(platform):
    return platform.connection()


def wrong(path: str, method: str, body) -> list[str]:
    """What of a good answer is out of the contract."""
    answer = DOCUMENT["paths"][path][method]["responses"]["200"]
    while "$ref" in answer:
        answer = DOCUMENT["components"]["responses"][answer["$ref"].rsplit("/", 1)[1]]
    schema = {**answer["content"]["application/json"]["schema"], "components": DOCUMENT["components"]}
    return [f"{e.json_path}: {e.message}" for e in Draft202012Validator(schema).iter_errors(body)]


def asked(key: str = "", **more) -> dict:
    headers = {"authorization": f"Bearer {key}"} if key else {}
    return {"request": {"method": "POST", "path": "/", "query": {}, "headers": headers}, "keys": True, "delegate": True, **more}


@pytest.mark.parametrize("path, method, bodies", [
    ("/context", "post", (asked(PERSON_KEY), asked(PERSON_KEY, project="0000000009"), asked(), asked("sk-of-nobody"),
                          asked(scope="projects:act"))),
    ("/default-models", "get", (None,)),
    ("/data-keys", "post", ({"owners": OWNERS}, {"ids": ["1", "77"]})),
])
def test_the_answers_hold_with_the_contract_and_have_what_the_double_of_queve_has(conn, path, method, bodies):
    context(conn)
    double = Double(SERVICE, person="ana", key=PERSON_KEY)
    with httpx.Client(transport=double.transport, base_url="http://queve") as queve:
        for body in bodies:
            found = conn.call(method.upper(), path.strip("/"), json=body).json()
            assert wrong(path, method, found) == [], body
            theirs = queve.request(method, f"/internal/v1{path}", json=body, headers={
                "X-Queve-Service": SERVICE, "X-Queve-Service-Token": double.credential})
            assert theirs.status_code == 200, theirs.text
            missing = model_contract.fields(theirs.json()) - model_contract.fields(found)
            # Each platform has its models, and those that reason with it: their names are not fields.
            missing = {name for name in missing if not name.startswith((".models.", ".reasoning."))}
            assert not missing, (body, missing)


def test_the_models_as_in_the_layer_contract(platform, conn):
    """The checks of tests/e2e/contract/test_doubles.py that are not of what queve adds to an answer (Queve-Model)."""
    route = model_contract.CHAT
    request = model_contract.example(route, "llm")["json"]
    with platform.http as c:
        c.headers["Authorization"] = f"Bearer {context(conn).token}"
        url = f"{conn.openai}/chat/completions"
        whole = c.post(url, json=request)
        stream = c.post(url, json={**request, "stream": True, "stream_options": {"include_usage": True}})
        listed = c.get(f"{conn.openai}/models")
        refused = c.post(url, json={**request, "model": "another"})
        nobody = c.post(url, json=request, headers={"Authorization": "Bearer x"})
    assert whole.status_code == 200 and model_contract.errors(route.response, whole.json()) == []
    assert stream.headers["content-type"].startswith(model_contract.STREAM_TYPE)
    pieces = model_contract.chunks(stream.text)
    assert pieces and not [e for p in pieces for e in model_contract.errors(model_contract.CHAT_CHUNK, p)]
    assert any(p.get("usage") for p in pieces)
    assert model_contract.errors(model_contract.MODELS.response, listed.json()) == []
    for answer, status in ((refused, 404), (nobody, 401)):
        assert answer.status_code == status and model_contract.errors(route.refusal, answer.json()) == [], answer.text
