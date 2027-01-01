"""The executor of «video» (video.run), alone: its step against the engine of the tests, as a node would run it
(queve_common.executors.testing), and the request that it sends."""

from __future__ import annotations

import json
import shutil

import httpx
import pytest

import executor
from queve_common import marking
from queve_common.engines import client
from queve_common.executors import Context, Permanent
from queve_common.executors.testing import run_step

PARAMS = {"width": 256, "height": 256, "frames": 9, "fps": 8, "steps": 4, "seed": 3}


@pytest.fixture(autouse=True)
def quick_polls(monkeypatch):
    monkeypatch.setattr(client, "POLL_SECONDS", 0.1)


def test_a_clip(engine, signing_root):
    url, key = engine
    outcome = run_step("video.run", json.dumps({"prompt": "un faro"}).encode(), params=PARAMS, slot={"url": url},
                       models_key=key)
    assert outcome.output[4:8] == b"ftyp" and outcome.usage == {"seconds": pytest.approx(9 / 8, abs=0.05)}
    # Marked as generated with AI, with the model of its engine (docs/design/content-marking.md, 2.2).
    reading = marking.read(outcome.output, "video/mp4", anchors=signing_root)
    assert reading.stamped or not shutil.which("openssl")       # its time stamp (4.1)
    assert reading.watermarked and marking.watermark.find(outcome.output, "video/mp4")      # and its watermark (3.2)
    assert reading.state == "Trusted" and reading.ours and "Wan2.2 TI2V-5B" in json.dumps(reading.manifest)


def test_a_node_without_the_key_gives_its_clip_as_it_came_for_queve_to_sign(tmp_path, monkeypatch):
    """docs/design/content-marking.md, 2.5: only when queve says with the part that it signs it."""
    for name in ("CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY"):
        monkeypatch.delenv(name, raising=False)
    marking.reset()
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\x00\x00\x00\x18ftypmp42 clip")
    monkeypatch.setattr(executor.steps, "engine_request", lambda ctx, payload, name: (clip, {"seconds": 1.0}))
    source = tmp_path / "in"
    source.write_text(json.dumps({"prompt": "un faro"}))

    def ctx(**part):
        return Context(part={"id": 1, "params": PARAMS, **part}, input=source, slot={}, work=tmp_path, models=None)

    try:
        assert executor.steps.video_run(ctx(unsigned=True)) == (clip, {"seconds": 1.0})
        with pytest.raises(marking.MarkingUnavailable):
            executor.steps.video_run(ctx())
    finally:
        marking.reset()


def test_what_the_engine_does_not_take_is_permanent(engine):
    url, key = engine
    with pytest.raises(Permanent, match="4n\\+1"):
        run_step("video.run", json.dumps({"prompt": "un faro"}).encode(), params={**PARAMS, "frames": 8},
                 slot={"url": url}, models_key=key)


def test_the_request_that_it_sends_with_the_image_of_the_job(monkeypatch):
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")    # its clip is not a real MP4
    asked = []

    def engine(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            asked.append(json.loads(request.content))
            return httpx.Response(202, json={"id": "abc12345", "status": "queued"})
        if request.url.path.endswith("/result"):
            return httpx.Response(200, content=b"\x00\x00\x00\x18ftypmp42 clip")
        if request.method == "GET":
            return httpx.Response(200, json={"id": "abc12345", "status": "done", "info": {"seconds": 5.04}})
        return httpx.Response(200, json={"status": "done"})

    outcome = run_step("video.run", json.dumps({"prompt": "un faro", "image": "aGVsbG8="}).encode(),
                       params={**PARAMS, "frames": 121, "fps": 24}, slot={"url": "http://video:8000"},
                       transport=httpx.MockTransport(engine))
    assert asked == [{"task": "video", "prompt": "un faro", "image": "aGVsbG8=", **PARAMS, "frames": 121, "fps": 24}]
    assert outcome.usage == {"seconds": 5.04}
