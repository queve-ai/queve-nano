"""The contract of the API of «speech» (api.yaml; docs/design/speech-and-images.md, 3), against its simulated engine
(Speaches on the CPU: scripts/gpu-service-dev.sh contract gpu-services/speech, in the layer unit), against its double
(scripts/test.sh quick gpu) and against the real one (--host …): the same tests."""

from __future__ import annotations

import json
import shutil
import subprocess

import httpx
import pytest
from conftest import STT, TTS, VOICE
from queve_common import marking

pytestmark = pytest.mark.contract


def call(engine, contract, method, path, key=True, **kw):
    url, secret = engine
    headers = {"Authorization": f"Bearer {secret}"} if key is True else ({"Authorization": f"Bearer {key}"} if key else {})
    answer = httpx.request(method, f"{url}{path}", headers=headers, timeout=600, **kw)
    body = answer.json() if answer.headers.get("content-type", "").startswith("application/json") else None
    contract.check(method, path.split("?")[0], answer.status_code, body)
    return answer


def test_its_health_with_its_key(engine, contract):
    answer = call(engine, contract, "GET", "/health")
    assert answer.status_code == 200 and answer.text == "OK"


def test_every_route_asks_for_its_key(engine, contract):
    """Speaches answers 403 without the key or with another one, /health included (its healthcheck sends it)."""
    for key in (None, "another-key"):
        assert call(engine, contract, "GET", "/health", key=key).status_code == 403
        assert call(engine, contract, "GET", "/v1/models", key=key).status_code == 403
        assert call(engine, contract, "POST", "/v1/audio/speech", key=key,
                    json={"model": TTS, "input": "Hola", "voice": VOICE}).status_code == 403


def test_its_models_with_the_voices_of_the_speech(engine, contract):
    models = {m["id"]: m for m in call(engine, contract, "GET", "/v1/models").json()["data"]}
    assert models[STT]["task"] == "automatic-speech-recognition"
    assert models[TTS]["task"] == "text-to-speech" and VOICE in {v["id"] for v in models[TTS]["voices"]}


def test_a_model_downloaded_again_and_one_that_does_not_exist(engine, contract):
    assert call(engine, contract, "POST", f"/v1/models/{STT}").status_code in (200, 201)
    assert call(engine, contract, "POST", "/v1/models/queve-tests/no-such-model").status_code == 404


def test_a_text_said_in_flac(spoken):
    """Alone, or signed by its marking proxy (port 8005 of Example): the manifest goes in an ID3 before the FLAC."""
    assert marking.mime_of(spoken) == "audio/flac"


def test_a_signed_flac_is_heard_as_any_other(engine, contract, spoken, tmp_path):
    """What the marking proxy gives is read by ffmpeg, with its whole length, and taken by the transcription."""
    from queve_common.marking.testing import use_test_signer

    signed = spoken
    if not marking.is_marked(spoken):
        with pytest.MonkeyPatch.context() as env:
            for name in ("CONTENT_MARKING_ENABLED", "CONTENT_SIGNING_DIR", "CONTENT_WATERMARK_ENABLED"):
                env.setenv(name, "")            # what use_test_signer sets is undone after the test
            use_test_signer(tmp_path)
            signed = marking.mark(spoken, marking.Origin(TTS))
        marking.reset()
    assert signed[:3] == b"ID3" and marking.mime_of(signed) == "audio/flac"
    if shutil.which("ffprobe"):
        (tmp_path / "signed.flac").write_bytes(signed)
        found = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=codec_name,sample_rate,nb_read_packets:format=duration",
             "-of", "json", str(tmp_path / "signed.flac")], capture_output=True, text=True, check=True).stdout)
        assert found["streams"][0]["codec_name"] == "flac" and int(found["streams"][0]["nb_read_packets"]) > 0
        assert float(found["format"]["duration"]) > 0.5
    answer = call(engine, contract, "POST", "/v1/audio/transcriptions",
                  data={"model": STT, "response_format": "verbose_json", "language": "es"},
                  files={"file": ("audio.flac", signed, "audio/flac")})
    assert answer.status_code == 200 and "prueba" in answer.json()["text"].lower()


def test_what_the_speech_does_not_take(engine, contract):
    """A voice that the model does not have and a model that it has not downloaded: the executor does not retry them."""
    assert call(engine, contract, "POST", "/v1/audio/speech",
                json={"model": TTS, "input": "Hola", "voice": "no-such-voice"}).status_code == 422
    assert call(engine, contract, "POST", "/v1/audio/speech",
                json={"model": "queve-tests/no-such-model", "input": "Hola", "voice": VOICE}).status_code == 404


def test_the_transcription_with_its_segments(engine, contract, spoken):
    """As the executor asks for it: verbose_json, by segments, with its language."""
    answer = call(engine, contract, "POST", "/v1/audio/transcriptions",
                  data={"model": STT, "response_format": "verbose_json", "timestamp_granularities[]": "segment",
                        "language": "es"},
                  files={"file": ("audio.flac", spoken, "audio/flac")})
    assert answer.status_code == 200
    result = answer.json()
    assert "prueba" in result["text"].lower() and result["language"] == "es" and result["duration"] > 0.5
    assert result["segments"] and result["segments"][0]["start"] == 0


def test_what_the_transcription_does_not_take(engine, contract):
    """A file that is not an audio (415) and a request without it (422): the executor does not retry them."""
    assert call(engine, contract, "POST", "/v1/audio/transcriptions", data={"model": STT},
                files={"file": ("text.txt", b"no audio", "text/plain")}).status_code == 415
    assert call(engine, contract, "POST", "/v1/audio/transcriptions", data={"model": STT},
                files={"other": ("x", b"x")}).status_code == 422
