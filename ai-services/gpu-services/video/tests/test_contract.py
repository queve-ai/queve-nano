"""The contract of the API of «video» (api.yaml; docs/design/video-audio.md, 3.1), against its simulated engine
(scripts/test.sh quick gpu) and against the real one (scripts/gpu-service-dev.sh contract gpu-services/video --host …):
the same tests. What only the simulated engine can do quickly (its markers: a slow clip, a failure) is checked only
there."""

from __future__ import annotations

import base64
import os

import pytest
from jobs import call, ready, wait

pytestmark = pytest.mark.contract
SIMULATED = not os.environ.get("GPU_SERVICE_URL")
# The smallest clip that the engine takes: 256 × 256, 5 frames, 4 steps.
CLIP = {"task": "video", "prompt": "un faro al atardecer", "width": 256, "height": 256, "frames": 5, "fps": 8,
        "steps": 4, "seed": 7}


def test_health(engine, contract):
    health = ready(engine, contract)
    # Not ready between requests with ENGINE_UNLOAD, as on the classrooms: each one loads the model.
    assert health["status"] == "ok" and health["task"] == "video" and health["version"] == "1"
    # Through scripts/gpu-service-dev.sh the engine is at GPU_SERVICE_URL, the real one or the image of the simulated.
    assert health["backend"] == "fake" if SIMULATED else health["backend"] in ("fake", "wan")


def test_a_clip_is_made_downloaded_and_then_forgotten(engine, contract):
    ready(engine, contract)
    answer = call(engine, contract, "POST", "/v1/jobs", CLIP)
    assert answer.status_code == 202 and answer.json()["status"] in ("queued", "running")
    job = wait(engine, contract, answer.json()["id"])
    assert job["status"] == "done" and job["progress"] == 1.0, job
    assert job["info"]["file"] == "video.mp4" and job["info"]["seed"] == 7
    assert job["info"]["seconds"] == pytest.approx(5 / 8, abs=0.05)
    result = call(engine, contract, "GET", f"/v1/jobs/{job['id']}/result")
    assert result.status_code == 200 and result.headers["content-type"] == "video/mp4"
    assert result.content[4:8] == b"ftyp"
    assert call(engine, contract, "DELETE", f"/v1/jobs/{job['id']}").status_code == 200
    assert call(engine, contract, "GET", f"/v1/jobs/{job['id']}").status_code == 404


def test_without_the_key_or_with_another(engine, contract):
    _, key = engine
    for given in ("", f"{key}x"):
        assert call(engine, contract, "POST", "/v1/jobs", CLIP, key=given).status_code == 401
        assert call(engine, contract, "GET", "/v1/jobs/0123456789abcdef01234567", key=given).status_code == 401


def test_a_request_that_does_not_exist(engine, contract):
    assert call(engine, contract, "GET", "/v1/jobs/0123456789abcdef01234567").status_code == 404
    assert call(engine, contract, "DELETE", "/v1/jobs/0123456789abcdef01234567").status_code == 404


@pytest.mark.parametrize("change", [
    {"width": 300}, {"frames": 24}, {"width": 2048, "height": 2048}, {"task": "music"}, {"prompt": ""},
    {"image": base64.b64encode(b"GIF89a....").decode()}, {"fps": 60}, {"seed": -1},
], ids=["width", "frames", "pixels", "task", "prompt", "image", "fps", "seed"])
def test_what_the_engine_does_not_take(engine, contract, change):
    answer = call(engine, contract, "POST", "/v1/jobs", {**CLIP, **change})
    assert answer.status_code == 400 and answer.json()["error"]["kind"] == "invalid"


@pytest.mark.skipif(not SIMULATED, reason="a slow clip and its cancellation: only the simulated engine has its marker")
def test_one_request_at_a_time_and_cancelling_it(engine, contract):
    first = call(engine, contract, "POST", "/v1/jobs", {**CLIP, "prompt": "largo [slow]"}).json()
    busy = call(engine, contract, "POST", "/v1/jobs", CLIP)
    assert busy.status_code == 409 and busy.json()["error"] == {
        "message": "another request is in progress", "kind": "busy", "current": first["id"]}
    assert call(engine, contract, "GET", f"/v1/jobs/{first['id']}/result").status_code == 409
    cancelled = call(engine, contract, "DELETE", f"/v1/jobs/{first['id']}")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    again = call(engine, contract, "POST", "/v1/jobs", CLIP).json()
    assert wait(engine, contract, again["id"])["status"] == "done"
    call(engine, contract, "DELETE", f"/v1/jobs/{again['id']}")
