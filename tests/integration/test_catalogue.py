"""What each model is for, and what it costs, for who has a key."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest

from .conftest import MODEL, Stack, chat

ENGINE = {"model": "hosted_vllm/fake", "api_base": "http://fake-engine:9000/v1", "api_key": "none"}
Json = dict[str, Any]
Add = Callable[..., str]


@pytest.fixture
def add(admin: httpx2.Client) -> Iterator[Add]:
    created: list[str] = []

    def create(name: str, info: Json, **prices: float) -> None:
        body = {"model_name": name, "litellm_params": ENGINE | prices, "model_info": info}
        created.append(admin.post("/model/new", json=body).raise_for_status().json()["model_id"])

    yield create
    for identifier in created:
        admin.post("/model/delete", json={"id": identifier}).raise_for_status()


def see(admin: httpx2.Client, public: httpx2.Client, **options: Any) -> dict[str, Json]:
    team = admin.post("/team/new", json=options).raise_for_status().json()["team_id"]
    key = admin.post("/key/generate", json={"team_id": team}).raise_for_status().json()["key"]
    answer = public.get("/api/queve/v1/models", headers={"Authorization": f"Bearer {key}"})
    assert "fake-engine" not in answer.text
    return {model["id"]: model for model in answer.raise_for_status().json()["data"]}


def test_what_is_declared(admin: httpx2.Client, public: httpx2.Client, name: str, add: Add) -> None:
    info = {"description": "For everyday questions", "supports_vision": True, "mode": "chat",
            "supports_function_calling": False, "max_input_tokens": 8000}  # fmt: skip
    add(name, info, input_cost_per_token=0.0000002, output_cost_per_token=0)
    found = see(admin, public, models=[name])
    assert found == {
        name: {
            "id": name, "model": None, "type": "chat", "description": "For everyday questions",
            "context_length": 8000,
            "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            "reasoning": None, "tools": False,
            "pricing": [
                {"for": "input", "credits": 0.2, "per": 1000000, "unit": "token"},
                {"for": "output", "credits": 0, "per": 1000000, "unit": "token"},
            ],
            "service_classes": {"flex": 0.5, "batch": 0.25}, "only_batches": False,
            "available": True,
        }
    }  # fmt: skip


def test_nothing_is_invented(
    admin: httpx2.Client, public: httpx2.Client, name: str, add: Add
) -> None:
    add(name, {})
    add(f"{name}-image", {}, output_cost_per_image=0.5)
    found = see(admin, public, models=[name, f"{name}-image"])
    model, image = found[name], found[f"{name}-image"]
    unknown = ("type", "description", "context_length", "reasoning", "tools")
    assert [model[field] for field in unknown] == [None] * 5
    assert model["architecture"] == {"input_modalities": None, "output_modalities": None}
    assert model["pricing"] == []
    assert image["type"] == "image"
    assert image["pricing"] == [{"for": "output", "credits": 0.5, "per": 1, "unit": "image"}]
    assert image["service_classes"] == {"flex": 1, "batch": 0.25}
    add(f"{name}-later", {"only_batches": True}, output_cost_per_image=0.5)
    later = see(admin, public, models=[f"{name}-later"])[f"{name}-later"]
    assert later["only_batches"]
    assert later["service_classes"] == {"flex": None, "batch": 0.25}


def test_what_all_the_machines_have(
    admin: httpx2.Client, public: httpx2.Client, name: str, add: Add
) -> None:
    good = {"supports_vision": True, "supports_reasoning": True, "max_input_tokens": 9000}
    add(name, good | {"supports_function_calling": True}, input_cost_per_token=0.000001)
    lent = {"node": "lent", "supports_vision": False, "supports_function_calling": True}
    add(name, lent | {"max_input_tokens": 4000}, input_cost_per_token=0.000002)
    model = see(admin, public, models=[name])[name]
    assert model["architecture"]["input_modalities"] is None  # nobody has said the type
    assert (model["reasoning"], model["tools"], model["context_length"]) == (None, True, 4000)
    assert model["pricing"][0]["credits"] == 2

    # A project with sensitive data never goes to the machine that is not of trust.
    careful = see(admin, public, models=[name], metadata={"trusted_nodes": True})[name]
    assert (careful["reasoning"], careful["context_length"]) == (True, 9000)
    assert careful["pricing"][0]["credits"] == 1
    assert careful["architecture"]["input_modalities"] == ["text", "image"]


def test_an_alias_and_a_wrong_key(admin: httpx2.Client, public: httpx2.Client) -> None:
    found = see(admin, public, models=["llm-chat"])
    assert found["llm-chat"]["model"] == MODEL
    answer = public.get("/api/queve/v1/models", headers={"Authorization": "Bearer sk-wrong"})
    assert (answer.status_code, answer.json()["error"]["type"]) == (401, "invalid_request_error")


def test_a_model_whose_machine_is_off(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, name: str, add: Add
) -> None:
    """Nobody else says how an engine is that the administrator has added with its address."""
    add(name, {"mode": "chat"})
    off = {"model": "hosted_vllm/fake", "api_base": "http://fake-engine:9", "api_key": "none"}
    body = {"model_name": f"{name}-off", "litellm_params": off, "model_info": {"mode": "chat"}}
    created = admin.post("/model/new", json=body).raise_for_status().json()["model_id"]
    service = {"x-nano-service": stack.secrets["NANO_SERVICE_TOKEN"]}
    inside = stack.url("litellm", 4000)

    def look() -> dict[str, Json]:
        answer = httpx2.get(f"{inside}/api/v1/availability", headers=service).raise_for_status()
        return {model["id"]: model for model in answer.json()["data"]}

    try:
        # From the first request, who asks reads what happens, and not where the engine is.
        team = admin.post("/team/new", json={}).raise_for_status().json()["team_id"]
        key = admin.post("/key/generate", json={"team_id": team}).raise_for_status().json()["key"]
        rejected = chat(public, key, "Hello", model=f"{name}-off")
        assert rejected.status_code == 503
        assert "Model is blocked" in rejected.text
        assert "fake-engine" not in rejected.text
        assert "litellm" not in rejected.text.lower()

        deadline = time.monotonic() + 60
        while look()[f"{name}-off"]["available"] and time.monotonic() < deadline:
            time.sleep(1)
        found = look()
        assert found[name] == {"id": name, "type": "chat", "available": True, "seconds": None}
        assert found[f"{name}-off"]["available"] is False
        assert found[f"{name}-off"]["seconds"] >= 0
        assert found["llm-chat"]["type"] == "chat"  # an alias
        rejected = chat(public, key, "Hello", model=f"{name}-off")
        assert (rejected.status_code, "off or paused" in rejected.text) == (503, True)
        models = see(admin, public, models=[name, f"{name}-off"])
        assert [models[each]["available"] for each in (name, f"{name}-off")] == [True, False]
    finally:
        admin.post("/model/delete", json={"id": created}).raise_for_status()


@pytest.mark.parametrize("headers", [{}, {"x-nano-service": "invented"}])
def test_only_the_platform_asks_for_all_of_them(
    stack: Stack, public: httpx2.Client, headers: dict[str, str]
) -> None:
    inside = f"{stack.url('litellm', 4000)}/api/v1/availability"
    assert httpx2.get(inside, headers=headers).status_code == 401
    service = {"x-nano-service": stack.secrets["NANO_SERVICE_TOKEN"]}
    assert public.get("/api/v1/availability", headers=service).status_code == 404


def test_a_key_with_some_types_only_finds_those(
    admin: httpx2.Client, public: httpx2.Client, name: str, add: Add
) -> None:
    """In both lists, and in the batches, which say it when they are created."""
    add(name, {"type": "chat"})
    add(f"{name}-image", {"type": "image"})
    team = admin.post("/team/new", json={"models": [name, f"{name}-image"]}).json()["team_id"]
    body = {"team_id": team, "metadata": {"types": ["chat"]}}
    key = admin.post("/key/generate", json=body).raise_for_status().json()["key"]
    headers = {"Authorization": f"Bearer {key}"}
    for path in ("/api/openai/v1/models", "/api/queve/v1/models"):
        listed = public.get(path, headers=headers).raise_for_status().json()["data"]
        assert [model["id"] for model in listed] == [name], path
    batch = {"endpoint": "/v1/images/generations", "completion_window": "24h", "input_file_id": "x"}
    answer = public.post("/api/openai/v1/batches", json=batch, headers=headers)
    assert answer.status_code == 403, answer.text
    assert "of the type image" in answer.json()["error"]["message"]
    batch["endpoint"] = "/v1/chat/completions"
    answer = public.post("/api/openai/v1/batches", json=batch, headers=headers)
    assert answer.status_code == 400  # only its file is missing
