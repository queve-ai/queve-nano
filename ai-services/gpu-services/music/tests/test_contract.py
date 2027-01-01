"""The contract of the API of «music» (api.yaml; docs/design/video-audio.md, 3.1), against its simulated engine
(scripts/test.sh quick gpu) and against the real one (scripts/gpu-service-dev.sh contract gpu-services/music --host …):
the same tests. What only the simulated engine can do quickly (its markers: a slow piece, a failure) is checked only
there."""

from __future__ import annotations

import os

import pytest
from jobs import call, ready, wait

pytestmark = pytest.mark.contract
SIMULATED = not os.environ.get("GPU_SERVICE_URL")
PIECE = {"task": "music", "tags": "piano, calm, instrumental", "lyrics": "", "seconds": 4, "seed": 1}


def test_health(engine, contract):
    health = ready(engine, contract)
    assert health["status"] == "ok" and health["task"] == "music" and health["version"] == "1"
    # Through scripts/gpu-service-dev.sh the engine is at GPU_SERVICE_URL, the real one or the image of the simulated.
    assert health["backend"] == "fake" if SIMULATED else health["backend"] in ("fake", "audiocpp")


def test_a_piece_is_made_downloaded_and_then_forgotten(engine, contract):
    ready(engine, contract)
    answer = call(engine, contract, "POST", "/v1/jobs", PIECE)
    assert answer.status_code == 202
    job = wait(engine, contract, answer.json()["id"])
    assert job["status"] == "done" and job["info"]["file"] == "music.wav" and job["info"]["seed"] == 1, job
    # What is asked is a maximum: the model may end before.
    assert job["info"]["seconds"] == 4.0 if SIMULATED else 0 < job["info"]["seconds"] <= 4.1
    result = call(engine, contract, "GET", f"/v1/jobs/{job['id']}/result")
    assert result.status_code == 200 and result.headers["content-type"] == "audio/wav"
    assert result.content[:4] == b"RIFF" and result.content[8:12] == b"WAVE"
    assert call(engine, contract, "DELETE", f"/v1/jobs/{job['id']}").status_code == 200
    assert call(engine, contract, "GET", f"/v1/jobs/{job['id']}").status_code == 404


def test_without_the_key_or_with_another(engine, contract):
    _, key = engine
    for given in ("", f"{key}x"):
        assert call(engine, contract, "POST", "/v1/jobs", PIECE, key=given).status_code == 401
        assert call(engine, contract, "GET", "/v1/jobs/0123456789abcdef01234567", key=given).status_code == 401


def test_a_request_that_does_not_exist(engine, contract):
    assert call(engine, contract, "GET", "/v1/jobs/0123456789abcdef01234567").status_code == 404
    assert call(engine, contract, "DELETE", "/v1/jobs/0123456789abcdef01234567").status_code == 404


@pytest.mark.parametrize("change", [{"tags": ""}, {"seconds": 0}, {"seconds": 241}, {"task": "video"},
                                    {"lyrics": "la" * 2001}, {"seed": "x"}],
                         ids=["tags", "no-seconds", "too-long", "task", "lyrics", "seed"])
def test_what_the_engine_does_not_take(engine, contract, change):
    answer = call(engine, contract, "POST", "/v1/jobs", {**PIECE, **change})
    assert answer.status_code == 400 and answer.json()["error"]["kind"] == "invalid"


@pytest.mark.skipif(not SIMULATED, reason="a slow piece and its cancellation: only the simulated engine has its marker")
def test_one_request_at_a_time_and_cancelling_it(engine, contract):
    first = call(engine, contract, "POST", "/v1/jobs", {**PIECE, "tags": "largo [slow]"}).json()
    busy = call(engine, contract, "POST", "/v1/jobs", PIECE)
    assert busy.status_code == 409 and busy.json()["error"]["current"] == first["id"]
    assert call(engine, contract, "DELETE", f"/v1/jobs/{first['id']}").json()["status"] == "cancelled"
    again = call(engine, contract, "POST", "/v1/jobs", PIECE).json()
    assert wait(engine, contract, again["id"])["status"] == "done"
    call(engine, contract, "DELETE", f"/v1/jobs/{again['id']}")
