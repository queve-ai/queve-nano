"""The engine of the tests of «speech»: Speaches at GPU_SERVICE_URL, with its key in GPU_SERVICE_KEY (what
scripts/gpu-service-dev.sh contract gives them: without --host, its simulated engine, Speaches on the CPU in the local
Docker, in the layer unit; with --host, the real one on a GPU); without GPU_SERVICE_URL (scripts/test.sh quick gpu),
its double (queve_common.model_doubles, the stage double of its image, which the cpu environment runs), started here
on a free port, with ffmpeg on the host. The same tests marked contract pass against the three, and those of its
executor run against model servers in memory. The models of the tests, small (those of the cpu environment before its
double), are downloaded through its API at the start."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import httpx
import pytest
from queve_common.model_doubles import running

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE / "tests")]                          # its executor
STT = os.environ.get("SPEECH_TEST_STT_MODEL", "Systran/faster-whisper-tiny")
TTS = os.environ.get("SPEECH_TEST_TTS_MODEL", "speaches-ai/Kokoro-82M-v1.0-ONNX")
VOICE = "ef_dora"                                   # JOBS_TTS_DEFAULT_VOICE (portal/jobs/conf.py)


def pytest_configure(config):
    config.addinivalue_line("markers", "contract: a test of the contract of its API, also against the real engine")


@pytest.fixture(scope="session")
def engine():
    """(its address, its key), with the models of the tests downloaded."""
    if not os.environ.get("GPU_SERVICE_URL"):
        if not shutil.which("ffmpeg"):
            pytest.skip("the double of Speaches says and reads its audio with ffmpeg")
        yield from running("speaches")
        return
    url, key = os.environ["GPU_SERVICE_URL"].rstrip("/"), os.environ.get("GPU_SERVICE_KEY", "")
    for model in (STT, TTS):
        answer = httpx.post(f"{url}/v1/models/{model}", headers={"Authorization": f"Bearer {key}"}, timeout=1800)
        assert answer.status_code in (200, 201), (model, answer.status_code, answer.text[:200])
    yield url, key


@pytest.fixture(scope="session")
def contract():
    from queve_common.contract import Contract

    return Contract.load(HERE / "api.yaml")


@pytest.fixture(scope="session")
def spoken(engine) -> bytes:
    """A sentence said by the engine, in FLAC: what the transcription reads."""
    url, key = engine
    answer = httpx.post(f"{url}/v1/audio/speech", headers={"Authorization": f"Bearer {key}"}, timeout=300,
                        json={"model": TTS, "input": "Hola, esto es una prueba.", "voice": VOICE,
                              "response_format": "flac"})
    assert answer.status_code == 200, answer.text[:300]
    return answer.content
