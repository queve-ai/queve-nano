"""«Resumir por API» (service.py) with the double of queve of the SDK (the fixture queve): the same alone and installed
in queve, where the double takes the place of queve too (docs/service-tutorial/1-immediate.md)."""

import json
import types

import pytest
from django.urls import clear_url_caches, path

from summary_now import service as summary


@pytest.fixture(autouse=True)
def routes(settings, queve):
    """Its route and its calls back before those of the settings: the same addresses alone and installed in queve."""
    from importlib import import_module

    urls = types.ModuleType("summary_now_test_urls")
    urls.urlpatterns = [path("api/queve/v1/summary_now", summary.summary_view), *summary.service.hook_urls(),
                        *import_module(settings.ROOT_URLCONF).urlpatterns]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    yield
    clear_url_caches()


def summarize(client, queve, body: dict, token: str | None = None):
    """POST /api/queve/v1/summary_now, as a program does it: with the key of API of the person."""
    return client.post("/api/queve/v1/summary_now", json.dumps(body), content_type="application/json",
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


def test_its_code_registers_what_its_manifest_names():
    from queve_service.capabilities import manifest_of

    assert summary.service.receiver.problems(manifest_of("summary_now")) == []
