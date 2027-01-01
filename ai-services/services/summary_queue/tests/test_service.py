"""«Resumir por API, con cola» (service.py) with the double of queve of the SDK (the fixture queve): the same alone and installed
in queve, where the double takes the place of queve too (docs/service-tutorial/2-queue.md)."""

import json
import types

import pytest
from django.urls import clear_url_caches, path

from summary_queue import service as summary


@pytest.fixture(autouse=True)
def routes(settings, queve):
    """Its route and its calls back before those of the settings: the same addresses alone and installed in queve."""
    from importlib import import_module

    urls = types.ModuleType("summary_queue_test_urls")
    urls.urlpatterns = [path("api/queve/v1/summary_queue", summary.summary_view), *summary.service.hook_urls(),
                        *import_module(settings.ROOT_URLCONF).urlpatterns]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    yield
    clear_url_caches()


def summarize(client, queve, body: dict, token: str | None = None):
    """POST /api/queve/v1/summary_queue, as a program does it: with the key of API of the person."""
    return client.post("/api/queve/v1/summary_queue", json.dumps(body), content_type="application/json",
                       HTTP_AUTHORIZATION=f"Bearer {token or queve.key}")


def test_the_model_summarises_on_behalf_of_the_person(client, queve):
    queve.models.answer("chat", "Un resumen breve.")
    answer = summarize(client, queve, {"text": "Un texto largo que hay que resumir."})
    assert answer.status_code == 200
    assert answer.json() == {"summary": "Un resumen breve.", "characters": len("Un texto largo que hay que resumir.")}
    # What it asked the model: the instruction and the text, with the model of the chat of queve.
    [asked] = queve.models.calls
    assert asked.model == "llm-chat" and asked.body["max_tokens"] == summary.MAX_TOKENS
    assert asked.body["messages"] == summary.messages("Un texto largo que hay que resumir.")
    # What it asked queve: the context of the request and the model, with the delegated token of the person, which the
    # door charges. Nothing else: the service charges nothing of its own.
    assert [p for _, p in queve.requests] == ["/internal/v1/context", "/api/openai/v1/chat/completions"]
    assert queve.model_auth == [f"delegated-{queve.person}-{queve.project}"]


def test_what_is_wrong_is_said_before_asking_the_model(client, queve):
    assert summarize(client, queve, {"text": "  "}).json()["error"]["code"] == "missing_text"
    too_long = summarize(client, queve, {"text": "x" * (summary.MAX_TEXT + 1)})
    assert too_long.status_code == 400 and too_long.json()["error"]["code"] == "text_too_long"
    assert summarize(client, queve, {"text": "Hola", "language": "en"}).status_code == 400
    assert not queve.models.calls


def test_what_queve_refuses_is_said_as_queve_says_it(client, queve):
    refused = summarize(client, queve, {"text": "Hola"}, token="otra")
    assert refused.status_code == 401 and refused.json()["error"]["code"] == "invalid_token"
    queve.models.refuse("chat", 422, "Has alcanzado tu límite de esta semana.")
    answer = summarize(client, queve, {"text": "Hola"})
    assert answer.status_code == 422 and answer.json()["error"]["message"] == "Has alcanzado tu límite de esta semana."
    queve.models.allow()
    queve.models.unavailable()
    assert summarize(client, queve, {"text": "Hola"}).status_code == 503


def test_only_in_a_project_that_offers_it(client, queve):
    queve.open_project(queve.project, services=[], api=[])
    answer = summarize(client, queve, {"text": "Hola"})
    assert answer.status_code == 404 and answer.json()["error"]["code"] == "not_offered"


# -- Its type of job: a long text, in the queue --------------------------------------------------------------------

LONG = "a" * (summary.PIECE + 1)       # one character more than what its route takes


def order(client, queve, fields: dict, *, estimate_only: bool = False) -> dict:
    """POST /api/queve/v1/jobs with its type, as queve passes it on: hooks/jobs/summary_queue/create, with the context
    of who orders it and its fields."""
    context = queve.connection.call("POST", "context", json={"request": {
        "method": "POST", "path": "/api/queve/v1/jobs", "headers": {"authorization": f"Bearer {queve.token}"}},
        "delegate": True}).json()
    meta = {"type": "summary_queue", "context": context, "fields": fields, "estimate_only": estimate_only}
    answer = client.post("/internal/summary_queue/v1/hooks/jobs/summary_queue/create", json.dumps(meta),
                         content_type="application/json", HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential,
                         HTTP_X_QUEVE_DELIVERY=f"create-{len(queve.requests)}")
    assert answer.status_code == 200
    return answer.json()


def output(*summaries: str) -> str:
    """What the part of batch.run gives back: a line for each request, with its answer, as the Batch API."""
    return "".join(json.dumps({"custom_id": str(i), "response": {"body": {"choices": [
        {"message": {"content": text}}]}}}) + "\n" for i, text in enumerate(summaries))


def test_a_long_text_is_ordered_runs_in_the_queue_and_is_followed(client, queve):
    text = "a" * summary.PIECE + "b" * 10
    job_id = order(client, queve, {"text": text})["job"]
    # Ordered: one part of batch.run, a request to the model for each piece, and its size, which queve prices.
    [part] = queve.parts[job_id]
    assert (part["kind"], part["resource"], part["units"]) == ("batch.run", "llm-chat",
                                                                summary.tokens(summary.pieces(text)))
    lines = [json.loads(line) for line in queve.files[job_id][part["input"]].decode().splitlines()]
    assert [line["body"]["messages"][-1]["content"] for line in lines] == ["a" * summary.PIECE, "b" * 10]
    # Who ordered it follows it by the public API of queve: queued, and its estimated cost.
    api = summary.service.api().jobs
    job = api.get(job_id)
    assert job["status"] == "queued" and job["params"] == {"characters": len(text), "pieces": 2}
    assert float(job["estimated_cost"]) > 0
    # queve runs its part and calls on_merge, which joins the summaries: completed, with its result.
    queve.run(job_id, [output("Resumen de las aes.", "Resumen de las bes.")])
    job = api.get(job_id)
    assert job["status"] == "completed" and job["params"]["summarized"] == 2
    assert job["results"] == ["txt"]
    assert api.result(job_id, "txt").decode() == "Resumen de las aes.\n\nResumen de las bes."


def test_what_is_wrong_is_refused_and_nothing_is_ordered(client, queve):
    refused = order(client, queve, {"text": " "})["refused"]
    assert refused["status"] == 400 and refused["error"]["code"] == "missing_text"
    refused = order(client, queve, {"text": "Un texto corto."})["refused"]
    assert refused["error"]["code"] == "text_too_short"      # its route does it, also in deferred
    refused = order(client, queve, {"text": "x" * (summary.MAX_LONG + 1)})["refused"]
    assert refused["error"]["code"] == "text_too_long"
    assert not queve.jobs


def test_an_estimate_is_the_part_that_it_would_order(client, queve):
    found = order(client, queve, {"text": LONG}, estimate_only=True)
    assert found == {"parts": [{"kind": "batch.run", "resource": "llm-chat",
                                "units": summary.tokens(summary.pieces(LONG))}]}
    assert not queve.jobs


def test_a_job_that_the_model_did_not_summarise_fails(client, queve):
    job_id = order(client, queve, {"text": LONG})["job"]
    failed = json.dumps({"custom_id": "0", "error": {"message": "El modelo no responde."}}) + "\n"
    job = queve.run(job_id, [failed])
    assert job["status"] == "failed" and "ninguna parte" in job["error"]


def test_a_text_too_long_for_now_says_where_to_order_it(client, queve):
    answer = summarize(client, queve, {"text": "x" * (summary.MAX_TEXT + 1)})
    assert answer.status_code == 400 and "/api/queve/v1/jobs" in answer.json()["error"]["message"]


def test_its_code_registers_what_its_manifest_names():
    from queve_service.capabilities import manifest_of

    assert summary.service.receiver.problems(manifest_of("summary_queue")) == []
