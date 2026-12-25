import json
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import openai
import pytest

from .conftest import Stack
from .test_batches import ended, execute, new_client, wait

__all__ = ["new_client"]
IMAGES, EDITS = "/v1/images/generations", "/v1/images/edits"
SPEECH, TRANSCRIPTIONS = "/v1/audio/speech", "/v1/audio/transcriptions"
PRICES = {
    "output_cost_per_image": 2.0,
    "input_cost_per_character": 0.5,
    "input_cost_per_second": 0.1,
}
SECONDS = 6  # of any recording, for the engine of the tests
BATCH = 0.25  # the part of the price that a batch pays


@pytest.fixture(scope="module")
def model(admin: httpx2.Client) -> Iterator[str]:
    name = f"media-{uuid.uuid4().hex[:8]}"
    parameters = {
        "model": f"hosted_vllm/{name}",
        "api_base": "http://fake-engine:9000/v1",
        "api_key": "none",
        **PRICES,
    }
    body = {"model_name": name, "litellm_params": parameters, "model_info": {}}
    identifier = admin.post("/model/new", json=body).raise_for_status().json()["model_id"]
    yield name
    admin.post("/model/delete", json={"id": identifier})


def results(
    client: openai.OpenAI, endpoint: Any, *bodies: dict[str, Any]
) -> tuple[str, list[dict[str, Any]]]:
    """Run a batch, and return its name and the body of each answer."""
    requests = [
        {"custom_id": f"request-{number}", "method": "POST", "url": endpoint, "body": body}
        for number, body in enumerate(bodies)
    ]
    content = "\n".join(json.dumps(request) for request in requests).encode()
    file = client.files.create(file=("requests.jsonl", content), purpose="batch")
    batch = client.batches.create(input_file_id=file.id, endpoint=endpoint, completion_window="24h")
    batch = wait(client, batch, ended)
    assert batch.output_file_id, batch
    lines = client.files.content(batch.output_file_id).text.splitlines()
    return batch.id, [json.loads(line)["response"]["body"] for line in lines]


def spent(admin: httpx2.Client, client: openai.OpenAI) -> float:
    answer = admin.get("/key/info", params={"key": client.api_key}).raise_for_status()
    return float(answer.json()["info"]["spend"])


def test_images(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], model: str, stack: Stack
) -> None:
    client = new_client()
    batch, answers = results(client, IMAGES, {"model": model, "prompt": "A cat", "n": 2})
    images = answers[0]["data"]
    assert len(images) == 2
    assert "b64_json" not in images[0]
    received = json.loads(client.files.content(images[0]["file_id"]).content)
    assert received["prompt"] == "A cat"
    assert "service_tier" not in received
    assert "priority" not in received

    file = client.files.retrieve(images[1]["file_id"])
    assert (file.bytes, file.purpose) == (images[1]["bytes"], "batch_output")
    assert file.id not in [item.id for item in client.files.list()]
    with pytest.raises(openai.NotFoundError):
        new_client().files.content(file.id)

    wait_for_spend(admin, client, 2 * PRICES["output_cost_per_image"] * BATCH)

    # When its batch expires, nothing is left.
    late = "UPDATE batches SET ended_at = now() - interval '8 days'"
    execute(stack, f"{late} WHERE id = '{batch}'")
    stack.compose("restart", "batch")
    stack.compose("up", "--detach", "--wait", "batch")
    with pytest.raises(openai.NotFoundError):
        client.files.content(file.id)
    assert file.id not in stack.compose("exec", "-T", "batch", "ls", "/media")


def test_images_in_the_results(new_client: Callable[..., openai.OpenAI], model: str) -> None:
    body = {"model": model, "prompt": "A cat", "response_format": "b64_json"}
    _, answers = results(new_client(), IMAGES, body)
    assert answers[0]["data"][0]["b64_json"]


def test_speech(admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], model: str) -> None:
    client = new_client()
    text = "Good morning"
    _, answers = results(client, SPEECH, {"model": model, "input": text, "voice": "one"})
    assert answers[0]["content_type"] == "audio/wav"
    content = client.files.content(answers[0]["file_id"]).content
    assert len(content) == answers[0]["bytes"]
    assert json.loads(content)["input"] == text
    wait_for_spend(admin, client, len(text) * PRICES["input_cost_per_character"] * BATCH)


def test_transcription_of_an_uploaded_file(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], model: str
) -> None:
    client, other = new_client(), new_client()
    file, foreign = (
        item.files.create(file=("talk.wav", b"recording"), purpose="user_data")
        for item in (client, other)
    )
    assert file.purpose == "user_data"
    assert client.files.content(file.id).content == b"recording"
    with pytest.raises(openai.BadRequestError):
        client.batches.create(
            input_file_id=file.id, endpoint=TRANSCRIPTIONS, completion_window="24h"
        )

    body = {"model": model, "language": "es", "file": {"file_id": file.id}}
    batch, answers = results(
        client, TRANSCRIPTIONS, body, {**body, "file": {"file_id": foreign.id}}
    )
    assert len(answers) == 1
    received = json.loads(answers[0]["text"])
    assert received["file"] == ["recording"]
    assert received["language"] == ["es"]
    assert "priority" not in received
    # The file of another person is as if it did not exist.
    errors = client.batches.retrieve(batch).error_file_id
    assert errors
    assert f"There is no file {foreign.id}" in client.files.content(errors).text
    wait_for_spend(admin, client, SECONDS * PRICES["input_cost_per_second"] * BATCH)

    client.files.delete(file.id)
    with pytest.raises(openai.NotFoundError):
        client.files.content(file.id)


def test_edit_an_image_that_a_batch_has_made(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], model: str
) -> None:
    client = new_client()
    _, answers = results(client, IMAGES, {"model": model, "prompt": "A cat"})
    first = answers[0]["data"][0]["file_id"]
    body = {"model": model, "prompt": "With a hat", "images": [{"file_id": first}]}
    _, answers = results(client, EDITS, body)
    received = json.loads(client.files.content(answers[0]["data"][0]["file_id"]).content)
    assert received["prompt"] == ["With a hat"]
    assert json.loads(next(iter(received.get("image[]") or received["image"])))["prompt"] == "A cat"
    wait_for_spend(admin, client, 2 * PRICES["output_cost_per_image"] * BATCH)


@pytest.mark.parametrize(("tier", "part"), [("default", 1), ("flex", 0.5)])
def test_a_short_transcription_without_a_batch(
    admin: httpx2.Client,
    new_client: Callable[..., openai.OpenAI],
    model: str,
    tier: str,
    part: float,
) -> None:
    client = new_client()
    recording = ("talk.wav", b"recording")
    extra = {"service_tier": tier}
    answer = client.audio.transcriptions.create(model=model, file=recording, extra_body=extra)
    assert json.loads(answer.text)["file"] == ["recording"]
    wait_for_spend(admin, client, SECONDS * PRICES["input_cost_per_second"] * part)


def wait_for_spend(admin: httpx2.Client, client: openai.OpenAI, expected: float) -> None:
    """The gateway writes it some seconds later."""
    deadline = time.monotonic() + 90
    found = 0.0
    while found < expected * 0.999 and time.monotonic() < deadline:
        time.sleep(1)
        found = spent(admin, client)
    assert found == pytest.approx(expected)


@pytest.mark.parametrize("endpoint", [IMAGES, EDITS, SPEECH])
def test_only_in_a_batch(
    public: httpx2.Client, new_client: Callable[..., openai.OpenAI], model: str, endpoint: str
) -> None:
    headers = {"Authorization": f"Bearer {new_client().api_key}"}
    body = {"model": model, "prompt": "A cat", "input": "Hello", "voice": "one"}
    assert public.post(endpoint, headers=headers, json=body).status_code == 404
