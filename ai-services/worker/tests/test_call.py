"""call.model: a deferred call to a model (portal/jobs/calls/deferred.py), run as a line of a batch against the double of the
engine (queve_common.model_doubles): the whole answer kept as it went out, binary or JSON, with a form and its file,
its usage, a 4xx kept as the answer, a 5xx retried and an answer too large."""

import json
import shutil
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executors.base import Permanent
from executors.calls import steps
from queve_common.model_doubles import running


# The models that the double of Speaches has installed.
TTS, STT = "speaches-ai/Kokoro-82M-v1.0-ONNX", "Systran/faster-whisper-tiny"


@pytest.fixture
def vllm():
    yield from running("vllm", served_name="llm-chat-served")


@pytest.fixture
def speaches():
    yield from running("speaches")


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(steps.time, "sleep", lambda s: None)


def request(tmp_path, head: dict, *files: bytes) -> Path:
    src = tmp_path / "request"
    with src.open("wb") as out:
        out.write(json.dumps(head).encode() + b"\n")
        for data in files:
            out.write(data)
    return src


def context(tmp_path, src: Path, url: str, key: str, slot: dict, params: dict | None = None) -> steps.Context:
    return steps.Context(part={"id": 3, "params": {"timeout": 30, "max_response_bytes": 1 << 20, **(params or {})}},
                         input=src, work=tmp_path, slot={"url": f"{url}/v1", **slot},
                         models=httpx.Client(headers={"Authorization": f"Bearer {key}"}))


def test_a_chat_completion_with_its_usage_and_its_answer_as_it_came(tmp_path, vllm):
    url, key = vllm
    src = request(tmp_path, {"method": "POST", "path": "/v1/chat/completions", "headers": {},
                             "json": {"model": "llm-chat", "stream": False, "max_tokens": 20,
                                      "messages": [{"role": "user", "content": "Di hola"}]}})
    ctx = context(tmp_path, src, url, key, {"server": "vllm", "model": "llm-chat-served"})
    out, usage = steps.call_model(ctx)
    answer = json.loads(out.read_bytes())
    assert answer["choices"][0]["message"]["content"]
    assert usage["response"] == {"status": 200, "content_type": usage["response"]["content_type"]}
    assert usage["response"]["content_type"].startswith("application/json")
    assert usage["input_tokens"] == answer["usage"]["prompt_tokens"] > 0
    assert usage["output_tokens"] == answer["usage"]["completion_tokens"] > 0


def test_the_answer_says_the_exact_model_that_the_portal_gives(tmp_path, vllm):
    """As the door says it at once (docs/design/model-names.md, 6): the engine says the name that it serves."""
    url, key = vllm
    src = request(tmp_path, {"method": "POST", "path": "/v1/chat/completions", "headers": {},
                             "json": {"model": "llm-chat", "max_tokens": 20,
                                      "messages": [{"role": "user", "content": "Di ñandú"}]}})
    ctx = context(tmp_path, src, url, key, {"server": "vllm", "model": "llm-chat-served"})
    served = json.loads(steps.call_model(ctx)[0].read_bytes())
    ctx.part["exact"] = "qwen3.6-35b-a3b"
    out, usage = steps.call_model(ctx)
    answer = json.loads(out.read_bytes())
    assert served["model"] == "llm-chat-served" and answer["model"] == "qwen3.6-35b-a3b"
    assert answer["choices"] == served["choices"] and usage["output_tokens"] == answer["usage"]["completion_tokens"]


def test_an_error_of_the_request_is_the_answer_without_usage(tmp_path, vllm):
    url, key = vllm
    src = request(tmp_path, {"method": "POST", "path": "/v1/chat/completions", "headers": {},
                             "json": {"model": "llm-chat", "messages": "no es una lista"}})
    ctx = context(tmp_path, src, url, key, {"server": "vllm", "model": "llm-chat-served"})
    out, usage = steps.call_model(ctx)
    assert 400 <= usage["response"]["status"] < 500
    assert set(usage) == {"response"} and out.read_bytes()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the double of the speech uses ffmpeg")
def test_a_speech_is_binary_and_a_transcription_goes_with_its_file(tmp_path, speaches):
    url, key = speaches
    src = request(tmp_path, {"method": "POST", "path": "/v1/audio/speech", "headers": {},
                             "json": {"model": "tts", "input": "Hola, mundo", "voice": "ef_dora",
                                      "response_format": "wav"}})
    out, usage = steps.call_model(context(tmp_path, src, url, key, {"server": "speaches", "model": TTS}))
    audio = out.read_bytes()
    assert usage["response"]["status"] == 200 and usage["characters"] == len("Hola,mundo")
    assert audio[:4] == b"RIFF"
    # Marked as generated with AI: the engine of a node gives it without the marks of its GPU service
    # (docs/design/content-marking.md, 2.4).
    from conftest import SIGNING_ROOT
    from queve_common import marking

    assert marking.read(audio, "audio/wav", anchors=SIGNING_ROOT).state == "Trusted"
    (tmp_path / "speech").mkdir()
    src = request(tmp_path, {"method": "POST", "path": "/v1/audio/transcriptions", "headers": {},
                             "form": {"model": "stt", "language": "es", "response_format": "json"},
                             "files": [{"field": "file", "name": "voz.wav", "content_type": "audio/wav",
                                        "size": len(audio)}]}, audio)
    ctx = context(tmp_path / "speech", src, url, key, {"server": "speaches", "model": STT},
                  {"estimated": {"seconds": 1.5}})
    out, usage = steps.call_model(ctx)
    assert usage["response"]["status"] == 200, out.read_bytes()
    assert "text" in json.loads(out.read_bytes())
    assert usage["seconds"] > 0


def test_the_visible_label_of_a_deferred_call(tmp_path):
    """The notice of a speech, not charged; an image without base64, or a label asked badly, never without saying it."""
    seen = []

    def server(asked: httpx.Request) -> httpx.Response:
        seen.append(json.loads(asked.content))
        return httpx.Response(200, json={"data": [{"url": "http://x/1.png"}]}) if "prompt" in seen[-1] else \
            httpx.Response(200, content=b"\x01\x02" * 24000, headers={"content-type": "audio/pcm"})

    def call(path: str, body: dict):
        src = request(tmp_path, {"method": "POST", "path": path, "headers": {}, "json": body})
        ctx = context(tmp_path, src, "http://e", "k", {"model": body["model"]})
        ctx.models = httpx.Client(transport=httpx.MockTransport(server))
        return steps.call_model(ctx)

    _, usage = call("/v1/audio/speech", {"model": "tts", "input": "Hola", "voice": "af_x", "response_format": "pcm",
                                         "visible_label": True})
    assert seen[-1]["input"] == "This audio was generated with artificial intelligence.\n\nHola"
    assert "visible_label" not in seen[-1] and usage["characters"] == 4
    # The figures, as the engine reads them in Spanish, and charged as they were written.
    _, usage = call("/v1/audio/speech", {"model": "tts", "input": "Son 21,50 €", "voice": "ef_dora", "response_format": "pcm"})
    assert seen[-1]["input"] == "Son veintiún euros y 50 céntimos" and usage["characters"] == len("Son21,50€")
    with pytest.raises(Permanent, match="label"):
        call("/v1/images/generations", {"model": "image", "prompt": "x", "visible_label": True})
    seen.clear()
    out, usage = call("/v1/audio/speech", {"model": "tts", "input": "Hola", "visible_label": "no"})
    assert not seen and usage == {"response": {"status": 400, "content_type": "application/json"}}
    assert json.loads(out.read_bytes())["error"]["param"] == "visible_label"


def test_a_server_error_is_retried_and_then_raised(tmp_path):
    calls = []

    def server(r: httpx.Request) -> httpx.Response:
        calls.append(r)
        return httpx.Response(503)

    src = request(tmp_path, {"method": "POST", "path": "/v1/embeddings", "headers": {},
                             "json": {"model": "embedding", "input": "hola"}})
    ctx = steps.Context(part={"id": 1, "params": {}}, input=src, work=tmp_path,
                        slot={"url": "http://example:8001/v1", "server": "llamacpp", "model": "embedding"},
                        models=httpx.Client(transport=httpx.MockTransport(server)))
    with pytest.raises(RuntimeError):
        steps.call_model(ctx)
    assert len(calls) == steps.LINE_RETRIES + 1
    assert str(calls[0].url) == "http://example:8001/v1/embeddings"


def test_through_the_admission_queue_with_its_ticket(tmp_path):
    seen = []

    def server(r: httpx.Request) -> httpx.Response:
        seen.append(r)
        return httpx.Response(200, json={"data": [{"embedding": [0.1]}], "usage": {"prompt_tokens": 3}})

    src = request(tmp_path, {"method": "POST", "path": "/v1/embeddings", "headers": {"accept": "application/json"},
                             "json": {"model": "embedding", "input": "hola"}})
    part = {"id": 1, "params": {}, "queue": {"url": "http://door:8000/embedding/v1", "model": "embedding",
                                              "headers": {"X-Queve-Ticket": "t"}}}
    ctx = steps.Context(part=part, input=src, work=tmp_path,
                        slot={"url": "http://example:8001/v1", "server": "vllm", "model": "embedding-served"},
                        models=httpx.Client(transport=httpx.MockTransport(server)))
    out, usage = steps.call_model(ctx)
    assert str(seen[0].url) == "http://door:8000/embedding/v1/embeddings"
    assert seen[0].headers["X-Queve-Ticket"] == "t" and seen[0].headers["accept"] == "application/json"
    body = json.loads(seen[0].content)
    assert body["model"] == "embedding" and body["priority"] == 10
    assert usage == {"input_tokens": 3, "output_tokens": 0, "response": {"status": 200,
                                                                         "content_type": "application/json"}}


def test_an_answer_too_large_is_permanent(tmp_path):
    def server(r: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 5000, headers={"content-type": "image/png"})

    src = request(tmp_path, {"method": "POST", "path": "/v1/images/generations", "headers": {},
                             "json": {"model": "image", "prompt": "un gato"}})
    ctx = steps.Context(part={"id": 1, "params": {"max_response_bytes": 1000}}, input=src, work=tmp_path,
                        slot={"url": "http://example:8001/v1", "server": "openai", "model": "image"},
                        models=httpx.Client(transport=httpx.MockTransport(server)))
    with pytest.raises(Permanent, match=steps.RESPONSE_TOO_LARGE):
        steps.call_model(ctx)
