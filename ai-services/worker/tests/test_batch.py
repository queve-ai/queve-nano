"""batch.run: every line to the model server, low priority on vLLM, errors per line."""

import json
import shutil
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executors.calls import steps as handlers


def lines(*items):
    return "".join(json.dumps({"custom_id": c, "method": "POST", "url": "/v1/chat/completions",
                               "body": {"model": "llm-reasoning", "max_tokens": 5, "messages": [{"role": "user",
                                                                                              "content": t}]}}) + "\n"
                   for c, t in items)


def test_lines_are_sent_with_priority_and_errors_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    src = tmp_path / "in.jsonl"
    src.write_text(lines(("a", "hola"), ("b", "mal"), ("c", "adiós")))
    seen = []

    def server(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        assert str(request.url) == "http://example:8000/v1/chat/completions"
        if body["messages"][0]["content"] == "mal":
            return httpx.Response(400, json={"error": {"message": "context too long"}})
        return httpx.Response(200, json={"model": "llm-reasoning", "choices": [{"message": {"content": "ok"}}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 2}})

    ctx = handlers.Context(part={"id": 9, "params": {}, "exact": "qwen4-35b-a3b"}, input=src, work=tmp_path,
                           slot={"url": "http://example:8000/v1", "server": "vllm", "model": "llm-reasoning"},
                           models=httpx.Client(transport=httpx.MockTransport(server)), vllm_priority=10)
    out, usage = handlers.batch_run(ctx)
    records = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["custom_id"] for r in records] == ["a", "b", "c"]
    assert records[0]["error"] is None and records[0]["response"]["body"]["choices"][0]["message"]["content"] == "ok"
    # The exact model, as the door says it at once (docs/design/model-names.md, 6).
    assert records[0]["response"]["body"]["model"] == "qwen4-35b-a3b"
    assert records[1]["error"]["message"] == "context too long" and records[1]["response"]["status_code"] == 400
    assert usage == {"input_tokens": 14, "output_tokens": 4, "completed": 2, "failed": 1}
    assert all(b["priority"] == 10 for b in seen)


def test_no_priority_on_llamacpp_and_server_errors_are_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    src = tmp_path / "in.jsonl"
    src.write_text(lines(("a", "hola")))
    calls = []

    def server(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        return httpx.Response(503) if len(calls) < 2 else httpx.Response(200, json={"usage": {}})

    ctx = handlers.Context(part={"id": 1, "params": {}}, input=src, work=tmp_path,
                           slot={"url": "http://example:8001/v1", "server": "llamacpp", "model": "llm-chat"},
                           models=httpx.Client(transport=httpx.MockTransport(server)))
    out, usage = handlers.batch_run(ctx)
    assert len(calls) == 2 and "priority" not in calls[0] and calls[0]["model"] == "llm-chat"
    assert usage["completed"] == 1


@pytest.mark.parametrize("server, added, arrives", [
    ("vllm", None, {"priority": 10, "extra_body": {"min_p": 0.1}}),
    # A registered one of which queve says nothing; one lent complete, whose queue may take it to a vLLM of queve.
    ("registered", None, {"extra_body": {"min_p": 0.1}}),
    ("registered", {"priority": 10}, {"priority": 10, "extra_body": {"min_p": 0.1}}),
    # And one lent only while idle, with the number of its owner, behind a LiteLLM.
    ("registered", {"extra_body": {"priority": 900}}, {"extra_body": {"priority": 900}}),
])
@pytest.mark.parametrize("run", [handlers.batch_run, handlers.call_model])
def test_the_priority_of_a_client_does_not_go(tmp_path, run, server, added, arrives):
    """Of a line of a batch and of a deferred call: only what queve says goes to the engine."""
    asked = {"model": "llm-chat", "messages": [{"role": "user", "content": "hola"}], "priority": -5,
             "extra_body": {"priority": -5, "min_p": 0.1}}
    src, seen = tmp_path / "in", []
    src.write_text(json.dumps({"custom_id": "a", "method": "POST", "url": "/v1/chat/completions", "body": asked}
                              if run is handlers.batch_run else
                              {"method": "POST", "path": "/v1/chat/completions", "headers": {}, "json": asked}) + "\n")

    def engine(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [], "usage": {}})

    queue = {"queue": {"url": "http://door:8000/x/v1", "model": "llm-chat", "headers": {}, "body": added}} if added else {}
    ctx = handlers.Context(part={"id": 1, "params": {}, **queue}, input=src, work=tmp_path,
                           slot={"url": "http://example:8000/v1", "server": server, "model": "llm-chat"},
                           models=httpx.Client(transport=httpx.MockTransport(engine)))
    run(ctx)
    assert {k: v for k, v in seen[0].items() if k in ("priority", "extra_body")} == arrives


def test_persistent_server_error_fails_the_part(tmp_path, monkeypatch):
    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    src = tmp_path / "in.jsonl"
    src.write_text(lines(("a", "hola")))
    ctx = handlers.Context(part={"id": 1, "params": {}}, input=src, work=tmp_path,
                           slot={"url": "http://example:8001/v1", "server": "llamacpp"},
                           models=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(502))))
    try:
        handlers.batch_run(ctx)
    except Exception as e:
        assert not isinstance(e, handlers.Permanent)
    else:
        raise AssertionError("expected an error")


# -- The Batch API of the core (docs/design/custom-services.md, 2.11): any route of the models, and those of a service

def framed(*items: tuple[dict, bytes]) -> bytes:
    """The input of a part whose lines carry files (portal/jobs/calls/batches, _part_input): each line, then its bytes."""
    return b"".join(json.dumps(line).encode() + b"\n" + data for line, data in items)


def test_a_transcription_goes_with_its_audio_and_is_measured_by_its_seconds(tmp_path, monkeypatch):
    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    audio = b"RIFF" + b"\0" * 60
    line = {"custom_id": "t", "method": "POST", "url": "/v1/audio/transcriptions",
            "body": {"model": "stt", "response_format": "json"}, "estimated": {"seconds": 3.0},
            "files": [{"field": "file", "name": "clase.wav", "size": len(audio), "content_type": "audio/wav"}]}
    other = {**line, "custom_id": "u"}
    src = tmp_path / "in"
    src.write_bytes(framed((line, audio), (other, audio)))
    seen = []

    def server(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert str(request.url) == "http://speech:8000/v1/audio/transcriptions"
        assert request.headers["content-type"].startswith("multipart/form-data")
        assert audio in request.content and b"clase.wav" in request.content
        return httpx.Response(200, json={"text": "hola", **({"duration": 2.5} if len(seen) == 1 else {})})

    ctx = handlers.Context(part={"id": 2, "params": {}}, input=src, work=tmp_path,
                           slot={"url": "http://speech:8000/v1", "server": "speaches", "model": "stt"},
                           models=httpx.Client(transport=httpx.MockTransport(server)))
    out, usage = handlers.batch_run(ctx)
    records = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["response"]["body"]["text"] for r in records] == ["hola", "hola"]
    assert usage["seconds"] == 5.5 and usage["completed"] == 2


def grey_png(size: int = 16) -> bytes:
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"\x80" * size * 3 for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def mp3() -> bytes:
    import subprocess

    return subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.5",
                           "-f", "mp3", "-"], capture_output=True, check=True).stdout


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_speech_answers_its_audio_in_base64_marked_as_generated_with_ai(tmp_path, monkeypatch):
    """The engine of a node (a classroom) gives its audio without the marks of the GPU service: batch.run marks it
    (docs/design/content-marking.md, 2.4)."""
    import base64

    from conftest import SIGNING_ROOT
    from queve_common import marking

    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    src = tmp_path / "in"
    src.write_text(json.dumps({"custom_id": "s", "method": "POST", "url": "/v1/audio/speech",
                               "body": {"model": "tts", "input": "Hola a todos", "voice": "a"}}) + "\n")
    audio = mp3()

    def server(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=audio, headers={"content-type": "audio/mpeg"})

    ctx = handlers.Context(part={"id": 3, "params": {}}, input=src, work=tmp_path,
                           slot={"url": "http://speech:8000/v1", "server": "speaches", "model": "tts"},
                           models=httpx.Client(transport=httpx.MockTransport(server)))
    out, usage = handlers.batch_run(ctx)
    [record] = [json.loads(x) for x in out.read_text().splitlines()]
    assert record["error"] is None and record["response"]["body"]["audio"]["format"] == "mp3"
    reading = marking.read(base64.b64decode(record["response"]["body"]["audio"]["data"]), "audio/mpeg",
                           anchors=SIGNING_ROOT)
    assert reading.state == "Trusted" and reading.ours
    assert usage["characters"] == 10


def test_the_images_of_a_line_are_marked_and_a_chat_is_left_as_it_is(tmp_path, monkeypatch):
    import base64

    from conftest import SIGNING_ROOT
    from queve_common import marking

    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    png = grey_png()
    src = tmp_path / "in"
    src.write_text(json.dumps({"custom_id": "i", "method": "POST", "url": "/v1/images/generations",
                               "body": {"model": "image", "prompt": "un faro", "response_format": "b64_json"}}) + "\n")

    def server(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"created": 1, "data": [{"b64_json": base64.b64encode(png).decode()}]})

    ctx = handlers.Context(part={"id": 3, "params": {}}, input=src, work=tmp_path,
                           slot={"url": "http://image:8000/v1", "server": "localai", "model": "image"},
                           models=httpx.Client(transport=httpx.MockTransport(server)))
    out, _ = handlers.batch_run(ctx)
    [record] = [json.loads(x) for x in out.read_text().splitlines()]
    image = base64.b64decode(record["response"]["body"]["data"][0]["b64_json"])
    assert marking.read(image, "image/png", anchors=SIGNING_ROOT).state == "Trusted"


def ask(tmp_path, route: str, body: dict, answer: httpx.Response, remote: bool = False, **part) -> tuple[dict, dict, dict]:
    """A line of a batch: what the engine was asked, its record and its usage."""
    src, seen = tmp_path / "in", {}
    src.write_text(json.dumps({"custom_id": "x", "method": "POST", "url": f"/v1/{route}", "body": body}) + "\n")

    def server(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return answer

    ctx = handlers.Context(part={"id": 3, "params": {}, **part}, input=src, work=tmp_path,
                           slot={"url": "http://e:8000/v1", "server": "registered" if remote else "e", "model": body["model"]},
                           models=httpx.Client(transport=httpx.MockTransport(server)))
    out, usage = handlers.batch_run(ctx)
    [record] = [json.loads(x) for x in out.read_text().splitlines()]
    return seen, record, usage


@pytest.mark.parametrize("unsigned, remote", [(False, False), (True, False), (False, True)])
def test_the_visible_label_of_the_images_of_an_engine_without_a_proxy(tmp_path, unsigned, remote):
    """That of a classroom or that of others: its executor draws it, before the marks (docs/design/content-marking.md, 2.6)."""
    import base64

    image = {"b64_json": base64.b64encode(grey_png(64)).decode()}
    body = {"model": "image", "prompt": "un faro"}
    _, record, _ = ask(tmp_path, "images/generations", body, httpx.Response(200, json={"data": [image]}), unsigned=True)
    assert record["response"]["body"]["data"] == [image]
    seen, record, usage = ask(tmp_path, "images/generations", {**body, "visible_label": True},
                              httpx.Response(200, json={"data": [image]}), remote=remote, unsigned=unsigned)
    assert ("visible_label" in seen) is not (unsigned or remote)            # their engines do not know it
    assert record["response"]["body"]["data"][0]["b64_json"] != image["b64_json"] and usage["images"] == 1
    if unsigned:
        from queve_common.marking import label

        assert base64.b64decode(record["response"]["body"]["data"][0]["b64_json"]) == label.image(grey_png(64))


def test_the_visible_label_that_the_marking_proxy_put_is_not_put_again(tmp_path):
    import base64

    from queve_common import marking

    given = marking.mark(marking.label.image(grey_png(64)), marking.Origin("image"))
    answer = httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(given).decode()}]},
                            headers={"X-Content-Marking": "c2pa, watermark, label"})
    seen, record, _ = ask(tmp_path, "images/generations", {"model": "image", "prompt": "x", "visible_label": True}, answer)
    assert seen["visible_label"] is True
    assert base64.b64decode(record["response"]["body"]["data"][0]["b64_json"]) == given


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_notice_of_a_speech_goes_in_its_text_and_is_not_charged(tmp_path):
    answer = httpx.Response(200, content=mp3(), headers={"content-type": "audio/mpeg"})
    body = {"model": "tts", "input": "Hola a todos", "voice": "ef_dora"}
    seen, _, usage = ask(tmp_path, "audio/speech", {**body, "visible_label": True}, answer)
    assert seen["input"] == "Audio generado con inteligencia artificial.\n\nHola a todos" and "visible_label" not in seen
    assert usage["characters"] == 10
    seen, _, _ = ask(tmp_path, "audio/speech", body, answer)
    assert seen["input"] == "Hola a todos"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_figures_of_a_speech_are_rewritten_for_the_engine_and_charged_as_they_were_written(tmp_path):
    answer = httpx.Response(200, content=mp3(), headers={"content-type": "audio/mpeg"})
    seen, _, usage = ask(tmp_path, "audio/speech", {"model": "tts", "input": "Son 21,50 €", "voice": "ef_dora"}, answer)
    assert seen["input"] == "Son veintiún euros y 50 céntimos" and usage["characters"] == len("Son21,50€")


def test_a_label_asked_badly_is_the_error_of_its_line(tmp_path):
    seen, record, usage = ask(tmp_path, "images/generations", {"model": "image", "prompt": "x", "visible_label": "sí"},
                              httpx.Response(500))
    assert not seen and record["response"]["status_code"] == 400 and usage["failed"] == 1
    assert "visible_label" in record["error"]["message"]


def test_the_request_of_an_image_for_an_engine_without_a_proxy(tmp_path):
    """The limits of the marking proxy (queve_common.images), also in a classroom; not for a model of others."""
    answer = httpx.Response(200, json={"data": []})
    body = {"model": "image", "prompt": "un faro", "step": 90}
    seen, _, _ = ask(tmp_path, "images/generations", body, answer)
    assert seen["size"] == "1024x1024" and "step" not in seen
    seen, _, _ = ask(tmp_path, "images/generations", body, answer, remote=True)
    assert seen["step"] == 90 and "size" not in seen
    seen, record, usage = ask(tmp_path, "images/generations", {**body, "size": "4096x4096"}, httpx.Response(500))
    assert not seen and record["response"]["status_code"] == 400 and usage["failed"] == 1
    assert "size" in record["error"]["message"]


def test_without_the_key_what_a_model_generates_does_not_leave(tmp_path, monkeypatch):
    """Without the signer, and without queve saying that it signs it (test_mark.py), an image cannot be marked: the part
    goes back to the queue; the lines of a chat are not touched."""
    from queve_common import marking

    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    for name in ("CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY", "CONTENT_SIGNING_DIR"):
        monkeypatch.delenv(name, raising=False)
    marking.reset()
    try:
        ctx = handlers.Context(part={"id": 1}, input=None, work=tmp_path, slot={}, models=None)
        assert handlers._marked(ctx, "chat/completions", "application/json", b'{"x": 1}', {"model": "llm"}) == b'{"x": 1}'
        with pytest.raises(marking.MarkingUnavailable):
            handlers._marked(ctx, "images/generations", "image/png", grey_png(), {"model": "image"})
    finally:
        marking.reset()


def test_an_answer_too_large_is_the_error_of_its_line(tmp_path, monkeypatch):
    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    src = tmp_path / "in.jsonl"
    src.write_text(lines(("a", "hola"), ("b", "otra")))

    def server(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"x": "y" * 500} if b"hola" in request.content else {"ok": 1})

    ctx = handlers.Context(part={"id": 5, "params": {"max_response_bytes": 100}}, input=src, work=tmp_path,
                           slot={"url": "http://example:8000/v1", "server": "llamacpp"},
                           models=httpx.Client(transport=httpx.MockTransport(server)))
    out, usage = handlers.batch_run(ctx)
    records = [json.loads(x) for x in out.read_text().splitlines()]
    assert records[0]["error"]["code"] == "response_too_large" and records[0]["response"] is None
    assert records[1]["error"] is None and usage["completed"] == 1 and usage["failed"] == 1


def test_the_lines_to_a_service_each_with_its_idempotency(tmp_path, monkeypatch):
    """batch.service: each line to where the service answers, with the token of the execution and Idempotency-Key
    <job>:<custom_id>; a 4xx is the error of its line; a 5xx, retried, and then the part goes back to the queue."""
    monkeypatch.setattr(handlers.time, "sleep", lambda s: None)
    src = tmp_path / "in.jsonl"
    url = "/api/queve/v1/summary_now/thing"
    src.write_text("".join(json.dumps({"custom_id": c, "method": "POST", "url": url, "body": {"text": c}}) + "\n"
                           for c in ("a", "b")))
    seen = []

    def server(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = json.loads(request.content)
        if body["text"] == "b":
            return httpx.Response(422, json={"error": {"message": "texto corto"}})
        return httpx.Response(200, json={"summary": "corto"})

    call = {"url": "http://portal:8000" + url, "headers": {"Authorization": "Bearer tok", "Idempotency-Key": "job_1",
                                                           "Queve-Deferred": "job_1"}}
    monkeypatch.setattr(handlers, "_service_client",
                        lambda timeout: httpx.Client(transport=httpx.MockTransport(server)))
    ctx = handlers.Context(part={"id": 6, "params": {}, "call": call}, input=src, work=tmp_path, slot={},
                           models=httpx.Client())
    out, usage = handlers.batch_service(ctx)
    records = [json.loads(x) for x in out.read_text().splitlines()]
    assert [str(r.url) for r in seen] == ["http://portal:8000" + url] * 2
    assert [r.headers["Idempotency-Key"] for r in seen] == ["job_1:a", "job_1:b"]
    assert all(r.headers["Authorization"] == "Bearer tok" and r.headers["Queve-Deferred"] == "job_1" for r in seen)
    assert records[0]["response"]["body"] == {"summary": "corto"} and records[0]["error"] is None
    assert records[1]["error"]["message"] == "texto corto" and records[1]["response"]["status_code"] == 422
    assert usage == {"completed": 1, "failed": 1}

    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    monkeypatch.setattr(handlers, "_service_client",
                        lambda timeout: httpx.Client(transport=httpx.MockTransport(broken)))
    ctx = handlers.Context(part={"id": 6, "params": {}, "call": call}, input=src, work=tmp_path, slot={},
                           models=httpx.Client())
    with pytest.raises(Exception) as e:
        handlers.batch_service(ctx)
    assert not isinstance(e.value, handlers.Permanent)
    without = handlers.Context(part={"id": 6, "params": {}}, input=src, work=tmp_path, slot={},
                               models=httpx.Client())
    with pytest.raises(handlers.Permanent):
        handlers.batch_service(without)
