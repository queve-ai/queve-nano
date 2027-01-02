"""What each model is (queve_service.model_details; ctx.models.details, options and pick), in the same shape on every platform."""

from __future__ import annotations

import pytest
from queve_service.connection import Connection
from queve_service.double import INTERNAL, OPENAI, Double
from queve_service.errors import QueveError
from queve_service.model_details import Model, Price, options, problems, read

LONG = {"context": 100_000}


def manifest(**needs) -> dict:
    return {"service": [{"id": "hello", "name": "Saludos", "web": True, "api": True, "uses": ["chat"], "model_needs": needs}]}


@pytest.fixture
def double():
    return Double("hello", manifest=manifest(), credential="cred")


def models(double, **needs):
    return Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest(**needs),
                      events_key="events").api(double.token).models


def test_what_queve_says_of_a_model():
    said = read({"id": "llm-chat", "object": "model", "mode": "chat", "family": "llm", "kind": "alias", "target": "qwen3.6-35b-a3b",
                 "context": 32768, "vision": True, "reasoning": True, "tools": False, "interactive": True, "deferred": True,
                 "deferred_factor": 0.5, "description": "Uso general",
                 "pricing": [{"for": "input", "credits": 0.1, "per": 1000, "unit": "token"}]})
    assert said == Model("llm-chat", "chat", "Uso general", "qwen3.6-35b-a3b", 32768, True, True, False, True, True, 0.5,
                         (Price("input", 0.1, 1000, "token"),))


def test_what_nobody_says_is_not_known_nor_what_this_sdk_does_not_know():
    assert read({"id": "gpt"}) == Model("gpt")
    strange = read({"id": "x", "family": "smells", "context": "long", "vision": "yes", "deferred_factor": None, "pricing": [
        {"for": "thinking", "credits": 1, "per": 1, "unit": "token"}, {"for": "input", "credits": 1, "per": 1, "unit": "page"},
        {"for": "input", "credits": None, "per": 1, "unit": "token"}, "x", {"for": "output", "credits": 0, "per": 1, "unit": "image"}]})
    assert strange == Model("x", prices=(Price("output", 0, 1, "image"),))
    assert read({"id": "x", "pricing": []}).prices is None        # not declared: not the same as free


def test_only_what_fits_is_offered_and_what_is_not_known_is_said():
    found = options([Model("small", "chat", context=8000, vision=True), Model("vectors", "embedding", context=200_000),
                     Model("later", "chat", context=200_000, vision=True, interactive=False),
                     Model("blind", "chat", context=200_000, vision=False), Model("name-only"),
                     Model("half", "chat", context=200_000), Model("good", "chat", context=100_000, vision=True)],
                    "chat", {**LONG, "vision": True}, default="good")
    assert [(o.name, o.unknown) for o in found] == [("good", ()), ("name-only", ("type", "context", "vision")), ("half", ("vision",))]


def test_the_models_that_the_service_may_ask_with_what_they_are(double):
    found = {m.name: m for m in models(double).details()}
    assert set(found) == {"llm-chat", "llm-reasoning", "llm-agent"}
    assert found["llm-agent"].context == 131072 and found["llm-agent"].prices[0] == Price("input", 0.10, 1000, "token")
    assert all(isinstance(name, str) for name in models(double).list())       # the names, as always


def test_the_person_chooses_between_those_that_fit(double):
    assert [o.name for o in models(double).options("chat")] == ["llm-chat", "llm-agent", "llm-reasoning"]
    long = models(double, chat=LONG)
    assert [o.name for o in long.options("chat")] == ["llm-agent", "llm-reasoning"]
    assert long.pick("chat", "llm-agent") == "llm-agent" and long.pick("chat", "qwen4-35b-a3b") == "qwen4-35b-a3b"
    with pytest.raises(QueveError) as refused:
        long.pick("chat", "llm-chat")
    assert (refused.value.status, refused.value.code) == (400, "model_not_offered")
    # And that model answers: a use covers every model of its family, as in queve.
    assert long.chat([{"role": "user", "content": "Hola"}], model=long.pick("chat", "llm-agent"))


def test_without_a_choice_the_one_by_default_and_never_another_price_by_surprise(double):
    assert models(double).pick("chat") == "llm-chat"
    with pytest.raises(QueveError) as refused:
        models(double, chat=LONG).pick("chat")
    assert refused.value.code == "model_needed" and "llm-agent, llm-reasoning" in refused.value.message
    double.models.said = {"llm-chat": None, "llm-reasoning": None}      # only one is left: there is nothing to ask
    assert models(double).pick("chat") == "llm-agent"
    double.models.said["llm-agent"] = None                              # none: the one by default, whose refusal says why
    assert models(double).pick("chat") == "llm-chat" and models(double).options("chat") == []


def test_a_model_is_not_repeated_by_its_exact_name(double):
    double.models.said = {"llm-chat": {"target": "llm-agent"}}
    assert [o.name for o in models(double).options("chat")] == ["llm-chat", "llm-reasoning"]


@pytest.mark.parametrize("needs", [[], {"chat": 3}, {"drawing": {}}, {"chat": {"context": 0}}, {"chat": {"context": True}},
                                   {"chat": {"vision": False}}, {"chat": {"smell": True}}])
def test_needs_that_are_not_well_written(needs):
    assert problems(needs)


def test_needs_that_are_well_written():
    assert problems({"chat": {"context": 8000, "vision": True}, "image": {}}) == []
