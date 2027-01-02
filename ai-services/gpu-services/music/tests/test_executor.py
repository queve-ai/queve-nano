"""The executor of «music» (music.run), alone: its step against the engine of the tests, as a node would run it
(queve_common.executors.testing), and the request that it sends."""

from __future__ import annotations

import json
import shutil

import httpx
import pytest

import executor  # noqa: F401  (its steps)
from queve_common import marking
from queve_common.engines import client
from queve_common.executors import Permanent
from queve_common.executors.testing import run_step


@pytest.fixture(autouse=True)
def quick_polls(monkeypatch):
    monkeypatch.setattr(client, "POLL_SECONDS", 0.1)


def test_a_piece(engine, signing_root):
    url, key = engine
    outcome = run_step("music.run", json.dumps({"tags": "piano, calm, instrumental"}).encode(),
                       params={"seconds": 3, "seed": 1}, slot={"url": url}, models_key=key)
    assert outcome.output[:4] == b"RIFF" and outcome.usage == {"seconds": 3.0}
    # Marked as generated with AI, with the model of its engine (docs/design/content-marking.md, 2.2).
    reading = marking.read(outcome.output, "audio/wav", anchors=signing_root)
    assert reading.stamped or not shutil.which("openssl")       # its time stamp (4.1)
    # With its watermark, that of the music (3.2).
    assert reading.watermarked and marking.watermark.find(outcome.output, "audio/wav", "music")
    assert reading.state == "Trusted" and reading.ours and "HeartMuLa-oss-3B" in json.dumps(reading.manifest)


def test_what_the_engine_does_not_take_is_permanent(engine):
    url, key = engine
    with pytest.raises(Permanent, match="seconds"):
        run_step("music.run", json.dumps({"tags": "piano"}).encode(), params={"seconds": 0, "seed": 1},
                 slot={"url": url}, models_key=key)


def test_the_request_that_it_sends(monkeypatch):
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")    # its piece is not a real WAV
    asked = []

    def engine(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            asked.append(json.loads(request.content))
            return httpx.Response(202, json={"id": "abc12345", "status": "queued"})
        if request.url.path.endswith("/result"):
            return httpx.Response(200, content=b"RIFF....WAVE")
        if request.method == "GET":
            return httpx.Response(200, json={"id": "abc12345", "status": "done", "info": {"seconds": 5.04}})
        return httpx.Response(200, json={"status": "done"})

    outcome = run_step("music.run", json.dumps({"tags": "piano, calm, instrumental", "lyrics": ""}).encode(),
                       params={"seconds": 30, "seed": 1}, slot={"url": "http://music:8000"},
                       transport=httpx.MockTransport(engine))
    assert asked == [{"task": "music", "tags": "piano, calm, instrumental", "lyrics": "", "seconds": 30, "seed": 1}]
    assert outcome.usage == {"seconds": 5.04}
