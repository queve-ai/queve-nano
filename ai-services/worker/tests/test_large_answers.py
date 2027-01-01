"""The calls to the models with what is large, without having it whole in memory (docs/design/software-architecture.md, 2.3): the
files of a request, read while they are sent; an answer of up to the limit of a file, on disk; and a line of a batch with one,
the same as with a small one."""

import json
import sys
import tracemalloc
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executors.base import Permanent
from executors.calls import steps

MB = 1024 * 1024
CHAT = {"model": "served", "choices": [{"message": {"content": "una \"línea\"\ny otra"}}], "usage": {"prompt_tokens": 7,
                                                                                                   "completion_tokens": 2}}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(steps.time, "sleep", lambda s: None)


def context(tmp_path, answer, src: Path, **params) -> steps.Context:
    return steps.Context(part={"id": 9, "params": params, "exact": "exact"}, input=src, work=tmp_path,
                         slot={"url": "http://example:8000/v1", "server": "llamacpp"},
                         models=httpx.Client(transport=httpx.MockTransport(answer)))


def batch(tmp_path, *lines: dict, files: bytes = b"") -> Path:
    src = tmp_path / "input"
    src.write_bytes(b"".join(json.dumps(x).encode() + b"\n" + (files if x.get("files") else b"") for x in lines))
    return src


def line(url: str, n: int = 1, **more) -> dict:
    return {"custom_id": str(n), "url": f"/v1/{url}", "body": {"model": "m", "input": "hola"}, **more}


@pytest.mark.parametrize("url, kind, answer", (
    ("chat/completions", "application/json", json.dumps(CHAT, indent=1).encode()),
    ("chat/completions", "application/json", json.dumps(CHAT, ensure_ascii=False).encode()),
    ("audio/speech", "audio/aac", bytes(range(256)) * 9), ("rerank", "text/csv", "ñ,1\n".encode() * 100),
    ("embeddings", "application/json", b"it is cut {"),
    ("chat/completions", "application/octet-stream", bytes(range(200)))))
def test_a_line_with_a_large_answer_is_as_with_a_small_one(tmp_path, monkeypatch, url, kind, answer):
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")
    src = batch(tmp_path, line(url), line(url, 2))
    ctx = context(tmp_path, lambda r: httpx.Response(200, content=answer, headers={"Content-Type": kind}), src)
    out, usage = steps.batch_run(ctx)
    small = [json.loads(x) for x in out.read_bytes().splitlines()]
    monkeypatch.setattr(steps, "SMALL", 0)
    out, again = steps.batch_run(ctx)
    assert [json.loads(x) for x in out.read_bytes().splitlines()] == small and len(small) == 2
    assert again == usage and not (tmp_path / "answer").exists()


def test_the_limit_of_an_answer_exactly(tmp_path):
    answer = json.dumps(CHAT).encode()
    head = {"method": "POST", "path": "/v1/chat/completions", "json": {"model": "m"}}
    src = tmp_path / "input"
    src.write_text(json.dumps(head) + "\n")
    out, usage = steps.call_model(context(tmp_path, lambda r: httpx.Response(200, json=CHAT), src, max_response_bytes=len(answer)))
    assert json.loads(out.read_bytes()) == {**CHAT, "model": "exact"}
    assert usage == {"input_tokens": 7, "output_tokens": 2, "response": {"status": 200, "content_type": "application/json"}}
    size = len(httpx.Response(200, json=CHAT).content)
    for most, taken in ((size, True), (size - 1, False)):
        ctx = context(tmp_path, lambda r: httpx.Response(200, json=CHAT), src, max_response_bytes=most)
        if taken:
            steps.call_model(ctx)
        else:
            with pytest.raises(Permanent, match="response_too_large"):
                steps.call_model(ctx)


def test_the_files_of_a_request_are_read_while_they_are_sent(tmp_path):
    """Also after a retry, which sends them again from their beginning, and each with its own of a batch."""
    seen = []

    def server(r: httpx.Request) -> httpx.Response:
        seen.append((r.headers.get("Transfer-Encoding"), r.read()))
        return httpx.Response(503 if len(seen) == 1 else 200, json={"text": "hola", "duration": 2})

    said = {"files": [{"field": "file", "name": "a.wav", "size": 5, "content_type": "audio/wav"}]}
    src = batch(tmp_path, line("audio/transcriptions", **said), line("audio/transcriptions", 2, **said), files=b"RIFF1")
    out, usage = steps.batch_run(context(tmp_path, server, src))
    assert usage["seconds"] == 4 and usage["completed"] == 2 and len(seen) == 3
    assert all(kind is None and body.count(b"RIFF1") == 1 for kind, body in seen)


def test_256_mb_in_and_out_with_a_bounded_memory(tmp_path):
    src = tmp_path / "input"
    with src.open("wb") as out:
        out.write(json.dumps({"method": "POST", "path": "/v1/audio/transcriptions", "form": {"model": "stt"}, "files": [
            {"field": "file", "name": "a.wav", "size": 256 * MB, "content_type": "audio/wav"}]}).encode() + b"\n")
        for _ in range(256):
            out.write(bytes(MB))
    got = []

    def answer():
        yield b'{"segments": ["'
        for _ in range(256):
            yield b"a" * MB
        yield b'"], "duration": 3.5}'

    class Transport(httpx.BaseTransport):
        def handle_request(self, request):
            got.append(sum(len(c) for c in request.stream))
            return httpx.Response(200, headers={"Content-Type": "application/json"}, content=answer())

    ctx = context(tmp_path, None, src)
    ctx.models = httpx.Client(transport=Transport())
    tracemalloc.start()
    try:
        out, usage = steps.call_model(ctx)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert got[0] > 256 * MB and out.stat().st_size > 256 * MB and usage["seconds"] == 3.5
    assert peak < 12 * MB, peak // MB
