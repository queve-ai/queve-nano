"""«Resumir» registered on demand in a queve that is running (docs/service-tutorial/3-page.md, 3.8): its page in the
shell, whose script its process on this machine serves through its tunnel, its button, and the summary as the model writes it,
by the proxy. Only so: scripts/test.sh against-queve --registered summary_page, or scripts/service-dev.sh test --registered."""

import json

import pytest

pytestmark = pytest.mark.registered

API = "/api/queve/v1/summary_page"


def test_its_page_is_in_the_shell_of_its_project_with_the_script_that_its_process_serves(registered_queve):
    pages = registered_queve.owner.get("/api/queve/v1/shell").json()["pages"]
    [page] = [p for p in pages if p["service"] == "summary_page"]
    assert page["element"] == "queve-summary-page" and page["development"] is True, page
    script = registered_queve.client.get(page["script"])
    assert script.status_code == 200 and "javascript" in script.headers["content-type"], script.text[:300]
    assert "queve-summary-page" in script.text
    assert registered_queve.nobody.get(page["script"]).status_code == 404


def test_the_summary_comes_as_events_through_the_proxy_and_the_tunnel(registered_queve):
    pieces = []
    with registered_queve.client.stream("POST", API, json={"text": "Un texto que hay que resumir.", "stream": True}) as answer:
        assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/event-stream")
        for line in answer.iter_lines():
            if line.startswith("data: "):
                pieces.append(json.loads(line.removeprefix("data: ")))
    assert pieces[-1] == {"done": True} and any(p.get("delta") for p in pieces), pieces


def test_the_person_chooses_between_the_models_that_the_project_gives_to_the_service(registered_queve):
    answer = registered_queve.client.get(f"{API}/models")
    assert answer.status_code == 200, answer.text
    models = answer.json()["data"]
    assert models and all(m["type"] == "chat" and m["context"] >= 4096 and m["prices"] and not m["unknown"] for m in models), models
    summary = registered_queve.client.post(API, json={"text": "Un texto que hay que resumir.", "model": models[-1]["name"]})
    assert summary.status_code == 200, summary.text
    assert registered_queve.client.post(API, json={"text": "Un texto.", "model": "embedding"}).json()["error"]["code"] == "model_not_offered"
