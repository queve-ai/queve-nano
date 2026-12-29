import base64
import contextlib
import io
import json
import struct
import time
import uuid
import wave
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import openai
import pytest
from openai.types import Batch

from .conftest import Stack
from .test_batches import ended, execute, new_client, wait

__all__ = ["new_client"]
IMAGES, EDITS = "/v1/images/generations", "/v1/images/edits"
VIDEOS = "/v1/videos"
SPEECH, TRANSCRIPTIONS = "/v1/audio/speech", "/v1/audio/transcriptions"
PRICES = {
    "output_cost_per_image": 2.0,
    "input_cost_per_character": 0.5,
    "input_cost_per_second": 0.1,
}
VIDEO_PRICE = 0.2
MUSIC_PRICE = 0.3
SECONDS = 6  # of any recording and video, for the engine of the tests
BATCH = 0.25  # the part of the price that a batch pays


@contextlib.contextmanager
def registered(admin: httpx2.Client, prices: dict[str, float], **info: Any) -> Iterator[str]:
    name = f"media-{uuid.uuid4().hex[:8]}"
    parameters = {
        "model": f"hosted_vllm/{name}",
        "api_base": "http://fake-engine:9000/v1",
        "api_key": "none",
        **prices,
    }
    body = {"model_name": name, "litellm_params": parameters, "model_info": info}
    identifier = admin.post("/model/new", json=body).raise_for_status().json()["model_id"]
    try:
        yield name
    finally:
        admin.post("/model/delete", json={"id": identifier})


@pytest.fixture(scope="module")
def model(admin: httpx2.Client) -> Iterator[str]:
    with registered(admin, PRICES) as name:
        yield name


@pytest.fixture(scope="module")
def video_model(admin: httpx2.Client) -> Iterator[str]:
    """Alone: with a price by second of audio, LiteLLM also charges each look at its state."""
    with registered(admin, {"output_cost_per_video_per_second": VIDEO_PRICE}) as name:
        yield name


def start_batch(client: openai.OpenAI, endpoint: Any, *bodies: dict[str, Any]) -> Batch:
    requests = [
        {"custom_id": f"request-{number}", "method": "POST", "url": endpoint, "body": body}
        for number, body in enumerate(bodies)
    ]
    content = "\n".join(json.dumps(request) for request in requests).encode()
    file = client.files.create(file=("requests.jsonl", content), purpose="batch")
    return client.batches.create(input_file_id=file.id, endpoint=endpoint, completion_window="24h")


def results(
    client: openai.OpenAI, endpoint: Any, *bodies: dict[str, Any]
) -> tuple[str, list[dict[str, Any]]]:
    """Run a batch, and return its name and the body of each answer."""
    batch = wait(client, start_batch(client, endpoint, *bodies), ended)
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
    stack.compose("restart", "batches")
    stack.compose("up", "--detach", "--wait", "--no-deps", "batches")
    with pytest.raises(openai.NotFoundError):
        client.files.content(file.id)
    assert file.id not in stack.compose("exec", "-T", "batches", "ls", "/media")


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


def test_music(admin: httpx2.Client, new_client: Callable[..., openai.OpenAI]) -> None:
    client = new_client()
    options = {"lyrics": "[verse]\nThe sun rises", "duration_seconds": "2"}
    with registered(admin, {"output_cost_per_second": MUSIC_PRICE}) as name:
        body = {"model": name, "input": "pop", "language": "en", "options": options}
        # In another format, its seconds could not be counted.
        body |= {"response_format": "mp3", "voice_ref": "/etc/passwd"}
        _, answers = results(client, SPEECH, body)
        content = client.files.content(answers[0]["file_id"]).content
        with wave.open(io.BytesIO(content)) as song:
            received = json.loads(song.readframes(song.getnframes()))
        assert received["options"] == options
        assert received["language"] == "en"
        assert received.keys().isdisjoint({"response_format", "service_tier", "voice_ref"})
        wait_for_spend(admin, client, 2 * MUSIC_PRICE * BATCH)


@pytest.mark.parametrize("options", [{}, {"options": {"lyrics": "La"}}])
def test_a_batch_waits_more_than_the_others(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], options: dict[str, Any]
) -> None:
    with registered(admin, {"timeout": 1}) as name:
        body = {"model": name, "input": "slow song", "voice": "one", **options}
        _, answers = results(new_client(), SPEECH, body)
        assert answers[0]["file_id"]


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


def jobs(stack: Stack, batch: str) -> str:
    query = "SELECT job FROM requests WHERE job IS NOT NULL"
    return execute(stack, f"{query} AND batch_id = '{batch}'")


def test_video(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], video_model: str, stack: Stack
) -> None:
    client = new_client()
    image = client.files.create(file=("boat.png", b"a boat"), purpose="user_data")
    body = {"model": video_model, "prompt": "It sails"}
    frames = {"num_frames": 81, "fps": 16}
    requests = [{**body, **frames}, {**body, "input_reference": {"file_id": image.id}}]
    batch, answers = results(client, VIDEOS, *requests)
    assert [answer["content_type"] for answer in answers] == ["video/mp4"] * 2
    alone, moved = (json.loads(client.files.content(item["file_id"]).content) for item in answers)
    assert alone["prompt"] == ["It sails"]
    assert alone["num_frames"] == ["81"]
    assert moved["input_reference"] == ["a boat"]
    assert len(jobs(stack, batch).split()) == 2
    wait_for_spend(admin, client, (81 / 16 + SECONDS) * VIDEO_PRICE * BATCH)


def test_a_restart_does_not_make_the_video_again(
    new_client: Callable[..., openai.OpenAI], video_model: str, stack: Stack
) -> None:
    client = new_client()
    batch = start_batch(client, VIDEOS, {"model": video_model, "prompt": "It sails"})
    deadline = time.monotonic() + 30
    while not (job := jobs(stack, batch.id)):
        assert time.monotonic() < deadline
        time.sleep(0.2)
    stack.compose("restart", "batches")
    stack.compose("up", "--detach", "--wait", "--no-deps", "batches")
    batch = wait(client, batch, ended)
    assert batch.request_counts
    assert batch.request_counts.completed == 1
    assert jobs(stack, batch.id) == job


def test_an_engine_that_lost_the_video(
    new_client: Callable[..., openai.OpenAI], video_model: str, stack: Stack
) -> None:
    batch, answers = results(new_client(), VIDEOS, {"model": video_model, "prompt": "lost"})
    assert answers[0]["content_type"] == "video/mp4"
    query = "SELECT attempts FROM requests"
    assert execute(stack, f"{query} WHERE batch_id = '{batch}'") == "1"


def test_a_video_that_fails(new_client: Callable[..., openai.OpenAI], video_model: str) -> None:
    client = new_client()
    batch = start_batch(client, VIDEOS, {"model": video_model, "prompt": "wrong"})
    batch = wait(client, batch, ended)
    assert batch.error_file_id
    assert "could not make it" in client.files.content(batch.error_file_id).text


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


def test_a_recording_that_the_engine_does_not_read(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI]
) -> None:
    """In AU, that is easy to write here. The engine only knows WAV."""
    header = struct.pack(">4s5I", b".snd", 24, 1600, 3, 8000, 1)
    client = new_client()
    with registered(admin, PRICES, only_wav=True) as model:
        answer = client.audio.transcriptions.create(
            model=model, file=("a.au", header + b"\0" * 1600)
        )
        assert json.loads(answer.text)["file"][0].startswith("RIFF")
        with pytest.raises(openai.BadRequestError, match="WAV, MP3, FLAC or OGG"):
            client.audio.transcriptions.create(model=model, file=("a.mp3", b"nothing"))


def test_a_model_of_another_type(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI]
) -> None:
    """The engine answers 404, and LiteLLM would leave everybody without it for some seconds."""
    client = new_client()
    recording = ("talk.wav", b"recording")
    with registered(admin, PRICES, type="transcription") as model:
        for _ in range(3):
            with pytest.raises(openai.BadRequestError, match="/api/openai/v1/audio/transcriptions"):
                client.chat.completions.create(
                    model=model, messages=[{"role": "user", "content": "nowhere"}]
                )
            assert client.audio.transcriptions.create(model=model, file=recording).text
        with pytest.raises(openai.BadRequestError, match="is of the type transcription"):
            client.embeddings.create(model=model, input="Hello")


def test_what_would_stop_an_engine(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI]
) -> None:
    client = new_client()
    with registered(admin, PRICES, no_edits=True) as model:
        assert client.images.generate(model=model, prompt="A cat", size="2048x2048").data
        with pytest.raises(openai.BadRequestError, match="cannot change them"):
            client.images.edit(model=model, image=("cat.png", b"image"), prompt="A dog")
        with pytest.raises(openai.BadRequestError, match="2048x2048"):
            client.images.generate(model=model, prompt="A cat", size="4096x4096")  # type: ignore[call-overload]


def wait_for_spend(admin: httpx2.Client, client: openai.OpenAI, expected: float) -> None:
    """The gateway writes it some seconds later."""
    deadline = time.monotonic() + 90
    found = 0.0
    while found < expected * 0.999 and time.monotonic() < deadline:
        time.sleep(1)
        found = spent(admin, client)
    assert found == pytest.approx(expected)


def test_images_and_speech_at_once(
    admin: httpx2.Client, new_client: Callable[..., openai.OpenAI], model: str
) -> None:
    client = new_client()
    images = client.images.generate(model=model, prompt="A cat", n=2).data or []
    assert len(images) == 2
    assert json.loads(base64.b64decode(images[0].b64_json or ""))["prompt"] == "A cat"
    changed = client.images.edit(model=model, image=("cat.png", b"image"), prompt="A dog").data
    assert changed
    # The engine does not know who can wait, so it is not cheaper.
    extra = {"service_tier": "flex"}
    speech = client.audio.speech.create(model=model, input="Hello", voice="one", extra_body=extra)
    assert json.loads(speech.content)["input"] == "Hello"
    characters = len("Hello") * PRICES["input_cost_per_character"]
    wait_for_spend(admin, client, 3 * PRICES["output_cost_per_image"] + characters)


def test_only_in_a_batch(
    admin: httpx2.Client, public: httpx2.Client, new_client: Callable[..., openai.OpenAI]
) -> None:
    """What an administrator decides for a model, and any video."""
    client = new_client()
    with registered(admin, PRICES, only_batches=True) as later:
        with pytest.raises(openai.BadRequestError, match="only be used in batches"):
            client.images.generate(model=later, prompt="A cat")
        _, answers = results(client, IMAGES, {"model": later, "prompt": "A cat"})
        assert answers[0]["data"][0]["file_id"]
        headers = {"Authorization": f"Bearer {client.api_key}"}
        body = {"model": later, "prompt": "A cat"}
        assert public.post(VIDEOS, headers=headers, json=body).status_code == 404
