"""What each model is, as queve-nano says it (GET /api/v1/models), for a service of the SDK: in the same shape as in queve."""

from __future__ import annotations

import httpx
import pytest
from queve_service import Refused, Unavailable
from queve_service.model_details import Model, Price

import adapter
import catalogue
import sources
from behind import KEY, Platform, model
from running import SERVICE, context, here, settings

# As its guide shows it (docs/product/users/api.md of queve-nano).
CHAT = {"id": "llm-chat", "model": "qwen3.6-35b", "type": "chat", "description": "Fast, for everyday questions", "context_length": 131072,
        "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]}, "reasoning": True, "tools": True,
        "pricing": [{"for": "input", "credits": 0.2, "per": 1000000, "unit": "token"},
                    {"for": "output", "credits": 0.6, "per": 1000000, "unit": "token"}],
        "service_classes": {"flex": 0.5, "batch": 0.25}}


@pytest.fixture
def nano(tmp_path):
    """queve-nano, and the models of a person as a service asks for them."""
    behind = Platform()
    environ = settings(tmp_path, "http://litellm/v1", ADAPTER_SOURCE="nano")
    config, client = adapter.load(environ), httpx.Client(transport=httpx.MockTransport(behind))
    platform = adapter.Adapter(config, sources.Nano(client, "http://litellm/api/v1"), client)
    yield behind, lambda: context(here(platform).connection(SERVICE), KEY).models
    platform.close()


def test_a_model_of_queve_nano(nano):
    behind, models = nano
    behind.models = [CHAT]
    assert models().details() == [Model("llm-chat", "chat", "Fast, for everyday questions", "qwen3.6-35b", 131072, True, True, True, True, True,
                                        0.25, (Price("input", 0.2, 1000000, "token"), Price("output", 0.6, 1000000, "token")))]
    assert behind.asked[-1] == ("/api/v1/models", KEY)          # with the key of who calls: only theirs


def test_what_nobody_has_declared_is_not_known(nano):
    behind, models = nano
    free = [{"for": "input", "credits": 0, "per": 1000000, "unit": "token"}]
    behind.models = [model("bare", None), model("blind", architecture={"input_modalities": ["text"]}, tools=False), model("free", pricing=free),
                     model("picture", "image", service_classes={"flex": None, "batch": 0.25})]
    bare, blind, costs_nothing, picture = models().details()
    assert bare == Model("bare", interactive=True, deferred=True, deferred_factor=0.25)
    assert (blind.vision, blind.tools, blind.reasoning) == (False, False, None)
    assert bare.prices is None and costs_nothing.prices == (Price("input", 0, 1000000, "token"),)
    assert (picture.type, picture.interactive, picture.deferred) == ("image", False, True)      # only for batches


def test_a_model_says_if_it_is_only_for_batches_whatever_its_classes(nano):
    behind, models = nano
    behind.models = [model("now", "image", only_batches=False, service_classes={"flex": 1, "batch": 0.25}),
                     model("later", "image", only_batches=True, service_classes={"flex": None, "batch": 0.25})]
    assert [m.interactive for m in models().details()] == [True, False]


def test_what_a_later_version_says_is_ignored(nano):
    behind, models = nano
    behind.models = [model("robot", "robot", pricing=[{"for": "thinking", "credits": 1, "per": 1, "unit": "token"},
                                                      {"for": "input", "credits": 1, "per": 1, "unit": "joule"}, *CHAT["pricing"][:1]]),
                     {"id": "minimal", "smell": "good", "service_classes": None, "architecture": None}]
    robot, minimal = models().details()
    assert robot.type is None and robot.prices == (Price("input", 0.2, 1000000, "token"),)
    assert minimal == Model("minimal")


def test_the_person_chooses_from_the_catalogue_and_the_names_stay_as_they_were(nano):
    """/v1/models names one that no machine of the project serves; the catalogue does not have it."""
    behind, models = nano
    behind.models = [model("vectors", "embedding"), model("another"), model("llm")]
    assert [o.name for o in models().options("chat")] == ["llm", "another"]
    assert models().list() == ["llm", "without-a-machine"]


@pytest.mark.parametrize("before", ["404", "page"])
def test_a_platform_without_a_catalogue_says_only_the_names(nano, monkeypatch, before):
    behind, models = nano
    behind.models = None
    if before == "page":            # an address that a site answers with its page
        monkeypatch.setattr(catalogue, "entries", lambda body: None)
        behind.models = []
    assert models().details() == [Model("llm"), Model("without-a-machine")]


def test_what_fails_is_not_taken_for_a_platform_without_a_catalogue(nano):
    behind, models = nano
    asked = models()
    behind.down = {"litellm"}
    with pytest.raises(Unavailable):
        asked.details()
    behind.down, behind.keys = set(), {}
    with pytest.raises(Refused):
        asked.details()


@pytest.mark.parametrize("body", [[], {}, {"data": {}}, {"data": ["llm"]}, {"data": [{"name": "llm"}]}, "x", None])
def test_an_answer_that_is_not_a_catalogue(body):
    assert catalogue.entries(body) is None


def test_where_the_person_chooses_a_model_that_the_project_does_not_allow_refuses_nothing(tmp_path):
    """Of a service that offers several things, only those that need the model and give no other are refused."""
    offers = {"albums": {"notes": {"uses": ["chat"]}, "talks": {"uses": ["chat"], "model_needs": {"chat": {}}},
                         "finds": {"uses": ["chat", "embedding"], "model_needs": {"chat": {}}}}}
    config = adapter.load(settings(tmp_path, "http://litellm/v1", ADAPTER_MODELS="chat=llm,embedding=vectors"), here=offers)
    client = httpx.Client(transport=httpx.MockTransport(Platform()))
    platform = adapter.Adapter(config, sources.Nano(client, "http://litellm/api/v1"), client)

    def who(models: list[str] | None) -> sources.Who:
        return sources.Who("eva", "0000000001", project_name="Humanidades", models=None if models is None else frozenset(models))

    try:
        refused = platform.refusals("albums", who(["another"]))
        assert set(refused) == {"notes", "finds"} and "«llm»" in refused["notes"] and "«llm»" not in refused["finds"]
        assert set(platform.refusals("albums", who(["another", "vectors"]))) == {"notes"}
        assert set(platform.refusals("albums", who([]))) == {"notes", "talks", "finds"}         # no model at all to choose
        assert platform.refusals("albums", who(None)) == {}
    finally:
        platform.close()
