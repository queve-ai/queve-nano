"""The executor of «speech» (transcription.run, speech.run), alone: the requests that its steps send to a model server
in memory, as a node would run them (queve_common.executors.testing), with the admission queue of their model when the
part brings it; and, marked contract, its steps against the engine itself."""

from __future__ import annotations

import json

import httpx
import pytest
from conftest import STT, TTS, VOICE

import executor  # noqa: F401  (its steps)
from queve_common import marking
from queve_common.executors import Context, Permanent, provider_model
from queve_common.executors.testing import run_step


def test_the_model_without_the_provider_of_litellm():
    assert provider_model("openai/Systran/faster-whisper-tiny") == "Systran/faster-whisper-tiny"
    assert provider_model("speaches-ai/Kokoro-82M-v1.0-ONNX") == "speaches-ai/Kokoro-82M-v1.0-ONNX"


def test_a_piece_is_sent_to_be_transcribed():
    seen = {}

    def server(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(request.url), request.read()
        return httpx.Response(200, json={"text": "hola", "segments": [{"start": 0, "end": 1, "text": "hola"}]})

    outcome = run_step("transcription.run", b"fLaC", params={"language": "es", "duration": 600},
                       slot={"url": "http://example:8005/v1", "model": "openai/Systran/faster-whisper-tiny"},
                       transport=httpx.MockTransport(server))
    assert seen["url"] == "http://example:8005/v1/audio/transcriptions"
    assert b"Systran/faster-whisper-tiny" in seen["body"] and b"openai/" not in seen["body"]
    assert b"verbose_json" in seen["body"] and b'name="language"' in seen["body"]
    assert outcome.usage == {"seconds": 600.0} and json.loads(outcome.output)["text"] == "hola"


@pytest.mark.parametrize("status", [400, 415, 422])
def test_an_audio_that_the_server_does_not_take_is_permanent(status):
    with pytest.raises(Permanent):
        run_step("transcription.run", b"no audio", params={"duration": 3}, slot={"url": "http://speech:8000/v1"},
                 transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"detail": "no"})))


def test_a_text_is_said_in_flac():
    seen = {}

    def server(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=b"fLaC...")

    outcome = run_step("speech.run", "Hola, mundo.".encode(), params={"voice": "ef_dora"},
                       slot={"url": "http://example:8005/v1", "model": "openai/speaches-ai/Kokoro"},
                       transport=httpx.MockTransport(server))
    assert seen == {"model": "speaches-ai/Kokoro", "input": "Hola, mundo.", "voice": "ef_dora",
                    "response_format": "flac"}
    assert outcome.usage == {"characters": 12} and outcome.output == b"fLaC..."


def test_the_notice_of_the_visible_label_is_said_and_not_charged():
    seen = {}

    def server(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=b"fLaC...")

    outcome = run_step("speech.run", b"Hola.", params={"voice": "ef_dora", "visible_label": True},
                       slot={"url": "http://speech:8000/v1", "model": "tts"}, transport=httpx.MockTransport(server))
    assert seen["input"] == "Audio generado con inteligencia artificial.\n\nHola." and "visible_label" not in seen
    assert outcome.usage == {"characters": 5}


@pytest.mark.parametrize("voice, said", [("ef_dora", "Cuesta veintiún euros y 50 céntimos."),
                                         ("bf_emma", "Cuesta 21,50 €.")])
def test_the_figures_are_rewritten_for_the_engine_and_charged_as_they_were_written(voice, said):
    """A long speech, the audio of a notebook and the narration of a video: all are this step."""
    seen = {}

    def server(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=b"fLaC...")

    outcome = run_step("speech.run", "Cuesta 21,50 €.".encode(), params={"voice": voice},
                       slot={"url": "http://speech:8000/v1", "model": "tts"}, transport=httpx.MockTransport(server))
    assert seen["input"] == said and outcome.usage == {"characters": len("Cuesta 21,50 €.")}


@pytest.mark.parametrize("status", [400, 404, 422])
def test_a_voice_that_the_server_does_not_have_is_permanent(status):
    with pytest.raises(Permanent, match="rejected"):
        run_step("speech.run", b"Hola.", params={"voice": "nadie"}, slot={"url": "http://speech:8000/v1"},
                 transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"detail": "no"})))


def test_a_speech_that_fails_or_is_cut_goes_back_to_the_queue():
    """The engine without memory: a 5xx, or an answer that is cut. The part is tried again; nothing cut is kept as its output."""
    class Cut(httpx.SyncByteStream):
        def __iter__(self):
            yield b"fLaC"
            raise httpx.RemoteProtocolError("peer closed connection without sending complete message body")

    for answer, error in ((httpx.Response(500), httpx.HTTPStatusError), (httpx.Response(502), httpx.HTTPStatusError),
                          (httpx.Response(200, stream=Cut()), httpx.RemoteProtocolError)):
        with pytest.raises(error):              # not Permanent: retryable
            run_step("speech.run", b"Hola.", params={"voice": "ef_dora"}, slot={"url": "http://speech:8000/v1"},
                     transport=httpx.MockTransport(lambda r, answer=answer: answer))


def test_with_an_admission_queue_the_part_goes_through_it(tmp_path):
    """The part says where the queue of its model is, its ticket and the name of the model behind it
    (docs/design/custom-services.md, 4.10); without it, straight to the server of the slot."""
    text = tmp_path / "in.txt"
    text.write_text("Hola.")
    seen = {}

    def server(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["headers"] = str(request.url), dict(request.headers)
        seen["model"] = json.loads(request.content)["model"]
        return httpx.Response(200, content=b"fLaC...")

    queue = {"url": "http://door:8000/tts/v1", "headers": {"X-Queve-Ticket": "signed-ticket"}, "model": "tts"}
    models = httpx.Client(transport=httpx.MockTransport(server), headers={"Authorization": "Bearer model-key"})
    context = Context(part={"id": 1, "params": {"voice": "ef_dora"}, "queue": queue}, input=text,
                      slot={"url": "http://example:8005/v1", "model": "openai/kokoro"}, work=tmp_path, models=models)
    from executor.steps import speech_run

    speech_run(context)
    assert seen["url"] == "http://door:8000/tts/v1/audio/speech"
    assert seen["headers"]["x-queve-ticket"] == "signed-ticket" and seen["model"] == "tts"
    assert seen["headers"]["authorization"] == "Bearer model-key"      # the key of the model servers goes on
    context.part.pop("queue")
    speech_run(context)
    assert seen["url"] == "http://example:8005/v1/audio/speech" and "x-queve-ticket" not in seen["headers"]
    assert seen["model"] == "kokoro"


@pytest.mark.contract
def test_its_steps_against_the_engine(engine):
    """A text said and then transcribed by the engine itself, as two parts of a node."""
    url, key = engine
    said = run_step("speech.run", "Hola, esto es una prueba.".encode(), params={"voice": VOICE},
                    slot={"url": f"{url}/v1", "model": TTS}, models_key=key)
    assert marking.mime_of(said.output) == "audio/flac" and said.usage == {"characters": 25}
    heard = run_step("transcription.run", said.output, params={"language": "es", "duration": 2},
                     slot={"url": f"{url}/v1", "model": STT}, models_key=key)
    assert "prueba" in json.loads(heard.output)["text"].lower() and heard.usage == {"seconds": 2.0}
