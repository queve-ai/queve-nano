import json
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

import httpx2
import openai
import pytest

from .conftest import MODEL, Stack, chat

TRIAL = {"llm-chat": MODEL}
PRICE = 0.01  # for each token; every answer has 20


def add_model(admin: httpx2.Client, name: str, provider: str = "hosted_vllm") -> str:
    parameters = {
        "model": f"{provider}/{name}",
        "api_base": "http://fake-engine:9000/v1",
        "api_key": "none",
        "input_cost_per_token": PRICE,
        "output_cost_per_token": PRICE,
    }
    model = {"model_name": name, "litellm_params": parameters, "model_info": {}}
    identifier: str = admin.post("/model/new", json=model).raise_for_status().json()["model_id"]
    return identifier


def add_model_as_the_page(admin: httpx2.Client, name: str, provider: str) -> str:
    """The form of LiteLLM writes the provider apart, and not before the name."""
    parameters = {
        "model": name,
        "custom_llm_provider": provider,
        "api_base": "http://fake-engine:9000/v1",
        "api_key": "none",
        "input_cost_per_token": PRICE,
        "output_cost_per_token": PRICE,
    }
    model = {"model_name": name, "litellm_params": parameters, "model_info": {}}
    identifier: str = admin.post("/model/new", json=model).raise_for_status().json()["model_id"]
    return identifier


def set_alias(admin: httpx2.Client, model: str | None) -> None:
    settings = {"model_group_alias": {**TRIAL, **({"use": model} if model else {})}}
    admin.post("/config/update", json={"router_settings": settings}).raise_for_status()


def test_the_trial_has_an_alias(public: httpx2.Client, admin: httpx2.Client) -> None:
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    answer = chat(public, key, "Hello", model="llm-chat")
    assert answer.status_code == 200
    assert answer.headers["x-litellm-model-group"] == "llm-chat"


@pytest.fixture(scope="module")
def models(admin: httpx2.Client) -> Iterator[tuple[str, str, str]]:
    names = [f"model-{uuid.uuid4().hex[:8]}" for _ in range(3)]
    identifiers = [add_model(admin, names[0]), add_model(admin, names[1])]
    identifiers.append(add_model(admin, names[2], provider="openai"))
    set_alias(admin, names[0])
    yield names[0], names[1], names[2]
    set_alias(admin, None)
    for identifier in identifiers:
        admin.post("/model/delete", json={"id": identifier})


@pytest.fixture(scope="module")
def team(admin: httpx2.Client, models: tuple[str, str, str]) -> dict[str, str]:
    """A team that can use the alias and the external model, but not the other names."""
    granted = {"team_alias": uuid.uuid4().hex, "models": ["use", models[2]]}
    identifier = admin.post("/team/new", json=granted).raise_for_status().json()["team_id"]
    key = admin.post("/key/generate", json={"team_id": identifier}).raise_for_status()
    return {"id": identifier, "key": key.json()["key"]}


def ask(
    public: httpx2.Client, team: dict[str, str], model: str = "use", **fields: Any
) -> httpx2.Response:
    messages = [{"role": "user", "content": fields.pop("text", "Hello")}]
    body = {"model": model, "messages": messages, **fields}
    headers = {"Authorization": f"Bearer {team['key']}"}
    return public.post("/api/openai/v1/chat/completions", headers=headers, json=body)


def received(answer: httpx2.Response) -> dict[str, Any]:
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = json.loads(answer.json()["choices"][0]["message"]["content"])
    return body


def cost(answer: httpx2.Response) -> float:
    return float(answer.headers["x-litellm-response-cost"])


def test_flexible_requests_give_way_and_are_cheaper(
    public: httpx2.Client, team: dict[str, str]
) -> None:
    normal, flexible = ask(public, team), ask(public, team, service_tier="flex")
    assert "priority" not in received(normal)
    assert received(flexible)["priority"] == 10
    assert received(flexible)["model"] == received(normal)["model"]
    assert cost(normal) == pytest.approx(20 * PRICE)
    assert cost(flexible) == pytest.approx(cost(normal) / 2)


def test_rerank(public: httpx2.Client, team: dict[str, str]) -> None:
    body = {"model": "use", "query": "a", "documents": ["one", "three", "four"], "top_n": 2}
    headers = {"Authorization": f"Bearer {team['key']}"}

    def rerank(**fields: Any) -> httpx2.Response:
        return public.post("/api/queve/v1/rerank", headers=headers, json={**body, **fields})

    answer = rerank()
    assert answer.status_code == 200, answer.text
    assert [result["index"] for result in answer.json()["results"]] == [1, 2]
    assert cost(answer) == pytest.approx(20 * PRICE)
    # The engine does not receive any priority, so nobody gives way and it is not cheaper.
    assert cost(rerank(service_tier="flex")) == pytest.approx(20 * PRICE)
    assert rerank(service_tier="batch").status_code == 400
    assert rerank(model="unknown").status_code in {400, 401, 403}
    assert public.post("/api/queve/v1/rerank", json=body).status_code == 401
    for path in ("/rerank", "/v2/rerank"):  # they do not arrive at the gateway
        assert "results" not in public.post(path, headers=headers, json=body).text


def test_classify(public: httpx2.Client, team: dict[str, str]) -> None:
    question = {"type": "choice", "instructions": "What is it?", "criteria": {"a": None, "b": None}}
    body = {"model": "use", "state": "A text", "questions": {"kind": question}}
    headers = {"Authorization": f"Bearer {team['key']}"}
    answer = public.post("/api/queve/v1/systemone", headers=headers, json=body)
    assert answer.status_code == 200, answer.text
    assert answer.json()["answers"]["kind"]["choice"] == "a"
    assert cost(answer) == pytest.approx(20 * PRICE)
    assert public.post("/api/queve/v1/systemone", json=body).status_code == 401
    flexible = public.post(
        "/api/queve/v1/systemone", headers=headers, json={**body, "service_tier": "flex"}
    )
    assert cost(flexible) == pytest.approx(20 * PRICE)

    # The same engine, as OpenAI asks for it.
    url = str(public.base_url.join("/api/openai/v1"))
    client = openai.OpenAI(base_url=url, api_key=team["key"], http_client=public, max_retries=0)
    choices: Any = [{"value": "a"}, {"value": "b"}]
    decision = client.decisions.create(
        model="use",
        input="A text",
        questions=[{"type": "choice", "instructions": "What is it?", "choices": choices}],
    )
    first = decision.answers[0]
    assert first.type == "choice"
    assert first.choice == "a"
    assert first.confidence == pytest.approx(0.9)


def test_a_retry_does_not_change_the_price(public: httpx2.Client, team: dict[str, str]) -> None:
    text = f"fail once {uuid.uuid4().hex}"
    answer = ask(public, team, text=text, service_tier="flex", num_retries=2)
    assert received(answer)["priority"] == 10
    assert cost(answer) == pytest.approx(20 * PRICE / 2)


def test_nobody_chooses_their_priority(public: httpx2.Client, team: dict[str, str]) -> None:
    assert "priority" not in received(ask(public, team, priority=-9))
    assert "priority" not in received(ask(public, team, extra_body={"priority": -9}))
    flexible = ask(public, team, service_tier="flex", extra_body={"priority": -9})
    assert received(flexible)["priority"] == 10
    assert ask(public, team, input_cost_per_token=0).status_code >= 400


def test_the_batch_price_needs_a_batch(public: httpx2.Client, team: dict[str, str]) -> None:
    for fields in ({"service_tier": "batch"}, {"extra_body": {"service_tier": "batch"}}):
        answer = ask(public, team, **fields)
        assert answer.status_code == 400
        assert "/v1/batches" in answer.text


def test_an_external_provider_does_not_receive_the_priority(
    public: httpx2.Client, team: dict[str, str], models: tuple[str, str, str]
) -> None:
    answer = ask(public, team, model=models[2], service_tier="flex")
    body = received(answer)
    assert body["service_tier"] == "flex"
    assert "priority" not in body
    # Like llama.cpp, it answers in order of arrival: it does not give way, so it is not cheaper.
    assert cost(answer) == pytest.approx(20 * PRICE)


@pytest.mark.parametrize(
    ("provider", "priority", "part"), [("hosted_vllm", 10, 0.5), ("openai", None, 1)]
)
def test_a_model_added_in_the_page(
    public: httpx2.Client, admin: httpx2.Client, provider: str, priority: int | None, part: float
) -> None:
    name = f"model-{uuid.uuid4().hex[:8]}"
    identifier = add_model_as_the_page(admin, name, provider)
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    normal = ask(public, {"key": key}, name)
    flexible = ask(public, {"key": key}, name, service_tier="flex")
    admin.post("/model/delete", json={"id": identifier})
    assert received(flexible).get("priority") == priority
    assert cost(flexible) == pytest.approx(cost(normal) * part)


def test_flexible_requests_go_to_the_engines_with_priorities(
    public: httpx2.Client, admin: httpx2.Client
) -> None:
    name = f"model-{uuid.uuid4().hex[:8]}"
    identifiers = [add_model(admin, name), add_model(admin, name, provider="openai")]
    key = {"key": admin.post("/key/generate", json={}).raise_for_status().json()["key"]}
    try:
        for _ in range(10):
            answer = ask(public, key, model=name, service_tier="flex")
            assert received(answer)["priority"] == 10
            assert cost(answer) == pytest.approx(20 * PRICE / 2)
    finally:
        for identifier in identifiers:
            admin.post("/model/delete", json={"id": identifier})


def test_the_answer_does_not_reveal_the_engine(public: httpx2.Client, team: dict[str, str]) -> None:
    headers = ask(public, team).headers
    assert "fake-engine" not in str(headers)


def test_switch_an_alias_under_load(
    public: httpx2.Client,
    admin: httpx2.Client,
    team: dict[str, str],
    models: tuple[str, str, str],
    stack: Stack,
) -> None:
    answers: list[httpx2.Response] = []
    stop = threading.Event()

    def load() -> None:
        with stack.client() as client:
            while not stop.is_set():
                answers.append(ask(client, team))

    threads = [threading.Thread(target=load) for _ in range(4)]
    for thread in threads:
        thread.start()
    time.sleep(2)
    set_alias(admin, models[1])
    time.sleep(3)
    stop.set()
    for thread in threads:
        thread.join()
    try:
        assert {answer.status_code for answer in answers} == {200}
        assert {received(answer)["model"] for answer in answers} == set(models[:2])
        # The team keeps its access, without changing it.
        assert received(ask(public, team))["model"] == models[1]
    finally:
        set_alias(admin, models[0])
