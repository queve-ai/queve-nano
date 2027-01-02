import json
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import openai
import pytest
from openai.types import Batch

from .conftest import Stack
from .test_service_classes import PRICE, add_model

ENDPOINT = "/v1/chat/completions"
ENDED = {"completed", "failed", "expired", "cancelled"}


@pytest.fixture(scope="module")
def model(admin: httpx2.Client) -> Iterator[str]:
    name = f"batch-{uuid.uuid4().hex[:8]}"
    identifier = add_model(admin, name)
    yield name
    admin.post("/model/delete", json={"id": identifier})


@pytest.fixture
def new_client(admin: httpx2.Client, public: httpx2.Client) -> Callable[..., openai.OpenAI]:
    """A client of OpenAI, as the applications have."""

    def create(**options: Any) -> openai.OpenAI:
        key = admin.post("/key/generate", json=options).raise_for_status().json()["key"]
        url = str(public.base_url.join("/api/openai/v1"))
        return openai.OpenAI(base_url=url, api_key=key, http_client=public, max_retries=0)

    return create


def execute(stack: Stack, query: str) -> str:
    command = ["psql", "-U", "litellm", "-d", "nano", "-Atc", query]
    return stack.compose("exec", "-T", "postgres", *command).strip()


def lines(model: str, texts: list[str]) -> bytes:
    requests = [
        {
            "custom_id": f"request-{number}",
            "method": "POST",
            "url": ENDPOINT,
            "body": {"model": model, "messages": [{"role": "user", "content": text}]},
        }
        for number, text in enumerate(texts)
    ]
    return "\n".join(json.dumps(request) for request in requests).encode()


def start(client: openai.OpenAI, content: bytes, endpoint: Any = ENDPOINT) -> Batch:
    file = client.files.create(file=("requests.jsonl", content), purpose="batch")
    return client.batches.create(
        input_file_id=file.id, endpoint=endpoint, completion_window="24h", metadata={"name": "test"}
    )


def wait(
    client: openai.OpenAI, batch: Batch, check: Callable[[Batch], bool], seconds: int = 60
) -> Batch:
    deadline = time.monotonic() + seconds
    while not check(batch := client.batches.retrieve(batch.id)):
        assert time.monotonic() < deadline, batch
        time.sleep(0.3)
    return batch


def ended(batch: Batch) -> bool:
    return batch.status in ENDED


def results(client: openai.OpenAI, file: str | None) -> dict[str, Any]:
    if not file:
        return {}
    entries = [json.loads(line) for line in client.files.content(file).text.splitlines()]
    assert len({entry["custom_id"] for entry in entries}) == len(entries)
    return {entry["custom_id"]: entry for entry in entries}


def test_complete_batch(
    new_client: Callable[..., openai.OpenAI], admin: httpx2.Client, model: str, stack: Stack
) -> None:
    client = new_client()
    marker = uuid.uuid4().hex
    texts = [f"{marker} one", f"fail once {marker}", f"busy {marker}", f"wrong {marker}"]
    batch = wait(client, start(client, lines(model, texts)), ended)
    assert batch.status == "completed"
    assert batch.metadata == {"name": "test"}
    assert batch.request_counts
    assert batch.request_counts.to_dict() == {"total": 4, "completed": 3, "failed": 1}

    output, errors = results(client, batch.output_file_id), results(client, batch.error_file_id)
    assert set(output) == {"request-0", "request-1", "request-2"}
    assert output["request-0"]["response"]["status_code"] == 200
    body = output["request-0"]["response"]["body"]
    received = json.loads(body["choices"][0]["message"]["content"])
    # The lowest priority, without the class, which no engine knows.
    assert received["priority"] == 20
    assert "service_tier" not in received
    assert errors["request-3"]["response"]["status_code"] == 400

    # Three answers of 20 tokens, at a quarter of the price.
    deadline = time.monotonic() + 45
    spend = 0.0
    while spend < 3 * 5 * PRICE - 1e-6 and time.monotonic() < deadline:
        time.sleep(1)
        info = admin.get("/key/info", params={"key": client.api_key}).json()["info"]
        spend = info["spend"]
    assert spend == pytest.approx(3 * 20 * PRICE / 4)

    # The content is only in the database of the batches.
    assert marker not in stack.compose("logs")
    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "litellm", "litellm")
    assert marker not in dump


@pytest.mark.parametrize("endpoint", ["/v1/completions", "/v1/embeddings"])
def test_other_endpoints(
    new_client: Callable[..., openai.OpenAI], model: str, endpoint: str
) -> None:
    client = new_client()
    field = "prompt" if endpoint == "/v1/completions" else "input"
    request = {
        "custom_id": "one",
        "method": "POST",
        "url": endpoint,
        "body": {"model": model, field: "Hello"},
    }
    batch = wait(client, start(client, json.dumps(request).encode(), endpoint), ended)
    assert results(client, batch.output_file_id)["one"]["response"]["status_code"] == 200


@pytest.mark.parametrize(
    ("endpoint", "request_body", "expected"),
    [
        ("/v1/rerank", {"query": "a", "documents": ["one", "three"]}, "results"),
        ("/v1/decisions", {"input": "A text", "questions": [
            {"type": "choice", "instructions": "What is it?",
             "choices": [{"value": "a"}, {"value": "b"}]}]}, "answers"),
    ],
)  # fmt: skip
def test_models_that_do_not_write(  # noqa: PLR0913, PLR0917
    new_client: Callable[..., openai.OpenAI], admin: httpx2.Client, model: str,
    endpoint: str, request_body: dict[str, Any], expected: str,
) -> None:  # fmt: skip
    client = new_client()
    request = {"custom_id": "one", "method": "POST", "url": endpoint,
               "body": {"model": model, **request_body}}  # fmt: skip
    batch = wait(client, start(client, json.dumps(request).encode(), endpoint), ended)
    answer = results(client, batch.output_file_id)["one"]["response"]
    assert answer["status_code"] == 200
    assert answer["body"][expected]
    # The part of the batches, of the 20 tokens that it reads.
    deadline = time.monotonic() + 45
    spend = 0.0
    while not spend and time.monotonic() < deadline:
        time.sleep(1)
        info = admin.get("/key/info", params={"key": client.api_key}).json()["info"]
        spend = info["spend"]
    assert spend == pytest.approx(20 * PRICE / 4)


def test_wrong_file(new_client: Callable[..., openai.OpenAI], model: str) -> None:
    client = new_client()
    batch = wait(client, start(client, lines(model, ["Hello"]) + b"\nnot JSON"), ended)
    assert batch.status == "failed"
    assert batch.errors
    assert batch.errors.data
    assert batch.errors.data[0].line == 2


def test_nobody_else_sees_them(new_client: Callable[..., openai.OpenAI], model: str) -> None:
    person = f"person-{uuid.uuid4().hex[:8]}"
    owner, same, other = new_client(user_id=person), new_client(user_id=person), new_client()
    batch = wait(owner, start(owner, lines(model, ["Hello"])), ended)
    assert batch.output_file_id
    # Another key of the same person.
    assert same.batches.retrieve(batch.id).id == batch.id
    assert same.files.content(batch.output_file_id).text
    assert batch.id in [item.id for item in same.batches.list()]
    for attempt in (
        lambda: other.batches.retrieve(batch.id),
        lambda: other.batches.cancel(batch.id),
        lambda: other.files.retrieve(batch.input_file_id),
        lambda: other.files.content(batch.output_file_id or ""),
        lambda: other.files.delete(batch.input_file_id),
    ):
        with pytest.raises(openai.NotFoundError):
            attempt()
    assert [item.id for item in other.batches.list()] == []
    with pytest.raises(openai.BadRequestError):
        other.batches.create(
            input_file_id=batch.input_file_id, endpoint=ENDPOINT, completion_window="24h"
        )
    with pytest.raises(openai.AuthenticationError):
        owner.with_options(api_key="sk-wrong").batches.list()


def test_exhausted_budget(
    new_client: Callable[..., openai.OpenAI], admin: httpx2.Client, model: str, stack: Stack
) -> None:
    client = new_client(max_budget=PRICE)
    client.chat.completions.create(model=model, messages=[{"role": "user", "content": "Hello"}])
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        info = admin.get("/key/info", params={"key": client.api_key}).json()["info"]
        if info["spend"] > PRICE:
            break
        time.sleep(1)
    batch = start(client, lines(model, ["one", "two"]))

    def paused() -> bool:
        query = "SELECT count(*) FROM batches WHERE paused_until > now()"
        return execute(stack, query) == "1"

    wait(client, batch, lambda _: paused())
    waiting = client.batches.retrieve(batch.id)
    assert waiting.status == "in_progress"
    assert (waiting.to_dict()["paused"] or {})["reason"] == "budget_exceeded"  # type: ignore[index]
    admin.post("/key/update", json={"key": client.api_key, "max_budget": 10}).raise_for_status()
    batch = wait(client, batch, ended)
    assert batch.status == "completed"
    assert batch.to_dict()["paused"] is None
    assert set(results(client, batch.output_file_id)) == {"request-0", "request-1"}


def test_revoked_key(
    new_client: Callable[..., openai.OpenAI], admin: httpx2.Client, model: str
) -> None:
    person = f"person-{uuid.uuid4().hex[:8]}"
    client, same = new_client(user_id=person), new_client(user_id=person)
    batch = start(client, lines(model, [f"slow {number}" for number in range(12)]))
    wait(client, batch, lambda b: b.request_counts is not None and b.request_counts.completed > 0)
    admin.post("/key/delete", json={"keys": [client.api_key]}).raise_for_status()
    batch = wait(same, batch, ended)
    assert batch.status == "failed"
    assert batch.request_counts
    assert 0 < batch.request_counts.completed < 12
    assert len(results(same, batch.output_file_id)) == batch.request_counts.completed


def test_delete(
    new_client: Callable[..., openai.OpenAI], public: httpx2.Client, model: str, stack: Stack
) -> None:
    client, marker = new_client(), uuid.uuid4().hex
    batch = start(client, lines(model, [f"slow {marker} {number}" for number in range(12)]))

    def delete(who: openai.OpenAI) -> int:
        headers = {"Authorization": f"Bearer {who.api_key}"}
        return public.delete(f"/api/queve/v1/batches/{batch.id}", headers=headers).status_code

    assert delete(client) == 409
    batch = wait(client, batch, ended)
    assert delete(new_client()) == 404
    assert delete(client) == 200
    for attempt in (
        lambda: client.batches.retrieve(batch.id),
        lambda: client.files.content(batch.output_file_id or ""),
    ):
        with pytest.raises(openai.NotFoundError):
            attempt()
    client.files.delete(batch.input_file_id)
    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "litellm", "nano")
    assert marker not in dump


def test_cancel(new_client: Callable[..., openai.OpenAI], model: str) -> None:
    client = new_client()
    batch = start(client, lines(model, [f"slow {number}" for number in range(12)]))
    wait(client, batch, lambda b: b.request_counts is not None and b.request_counts.completed > 0)
    assert client.batches.cancel(batch.id).status == "cancelling"
    batch = wait(client, batch, ended)
    assert batch.status == "cancelled"
    output, errors = results(client, batch.output_file_id), results(client, batch.error_file_id)
    assert output
    assert len(output) + len(errors) == 12
    assert {entry["error"]["code"] for entry in errors.values()} == {"batch_cancelled"}
    assert batch.to_dict()["not_done"] == len(errors)


def test_deadline_and_expired_content(
    new_client: Callable[..., openai.OpenAI], model: str, stack: Stack
) -> None:
    client = new_client()
    batch = start(client, lines(model, [f"slow {number}" for number in range(12)]))
    wait(client, batch, lambda b: b.request_counts is not None and b.request_counts.completed > 0)
    execute(stack, "UPDATE batches SET expires_at = now() WHERE ended_at IS NULL")
    batch = wait(client, batch, ended)
    assert batch.status == "expired"
    assert batch.output_file_id
    assert results(client, batch.output_file_id)

    execute(stack, "UPDATE batches SET ended_at = now() - interval '8 days'")
    execute(stack, "UPDATE files SET created_at = now() - interval '8 days'")
    stack.compose("restart", "batches")  # it cleans when it starts, and every hour
    stack.compose("up", "--detach", "--wait", "--no-deps", "batches")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            client.files.retrieve(batch.input_file_id)  # the last thing that it deletes
        except openai.NotFoundError:
            break
        time.sleep(0.5)
    with pytest.raises(openai.NotFoundError):
        client.files.retrieve(batch.input_file_id)
    with pytest.raises(openai.NotFoundError):
        client.files.content(batch.output_file_id)


def test_restart_halfway(
    new_client: Callable[..., openai.OpenAI], model: str, stack: Stack
) -> None:
    client = new_client()
    batch = start(client, lines(model, [f"slow {number}" for number in range(16)]))
    wait(client, batch, lambda b: b.request_counts is not None and b.request_counts.completed > 0)
    stack.compose("kill", "batches")
    query = "SELECT count(*) FROM requests WHERE ok IS NOT NULL"
    before = int(execute(stack, f"{query} AND batch_id = '{batch.id}'"))
    stack.compose("up", "--detach", "--wait", "--no-deps", "batches")
    batch = wait(client, batch, ended)
    assert batch.status == "completed"
    assert 0 < before < 16
    assert len(results(client, batch.output_file_id)) == 16


def test_interactive_requests_while_the_engine_rejects_a_batch(
    new_client: Callable[..., openai.OpenAI], model: str
) -> None:
    client = new_client()
    batch = start(client, lines(model, [f"busy {uuid.uuid4().hex}" for _ in range(20)]))
    message: Any = [{"role": "user", "content": "Hello"}]
    while not ended(batch):
        client.chat.completions.create(model=model, messages=message)
        batch = client.batches.retrieve(batch.id)
        time.sleep(0.1)
    assert batch.status == "completed"
