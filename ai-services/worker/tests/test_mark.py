"""content.mark: queve signs what a node without the key generated (docs/design/content-marking.md, 2.5). The two legs
of a part: the calls of the node, without the key, give their result as it came; the step that has it signs each content,
checked against the root of the tests, and refuses what is not what the part generates."""

import base64
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conftest import SIGNING_ROOT, STAMPED
from executors.base import HANDLERS, Context, Permanent
from queve_common import marking
from queve_common.marking import watermark
from test_batch import grey_png


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def wav(seconds: float = 0.2) -> bytes:
    import io
    import wave

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x01\x02" * int(8000 * seconds))
    return out.getvalue()


def sign(folder: Path, content: bytes, **params) -> bytes:
    source = folder / "raw"
    source.write_bytes(content)
    out, usage = HANDLERS["content.mark"](Context(part={"id": 5, "params": {"model": "z-image-turbo", **params}},
                                                  input=source, slot={}, work=folder, models=None))
    assert usage == {}
    return out.read_bytes()


def record(body, status: int = 200, error=None) -> bytes:
    return json.dumps({"id": "r", "custom_id": "a", "response": {"status_code": status, "body": body},
                       "error": error}).encode() + b"\n"


def trusted(data: bytes, mime: str, model: str = "z-image-turbo") -> bool:
    found = marking.read(data, mime, anchors=SIGNING_ROOT)
    return found.state == "Trusted" and found.ours and found.stamped == STAMPED and found.action["softwareAgent"]["name"] == model


@pytest.fixture
def without_key(monkeypatch):
    for name in ("CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY", "CONTENT_SIGNING_DIR"):
        monkeypatch.delenv(name, raising=False)
    marking.reset()
    yield monkeypatch
    marking.reset()


def node_batch(folder: Path, url: str, answer: httpx.Response) -> bytes:
    """What batch.run of a node without the key hands in, when queve says that it signs it."""
    source = folder / "in"
    source.write_text(json.dumps({"custom_id": "a", "method": "POST", "url": url, "body": {"model": "x", "prompt": "x"}}) + "\n")
    out, usage = HANDLERS["batch.run"](Context(
        part={"id": 3, "params": {}, "unsigned": True}, input=source, work=folder, slot={"url": "http://e/v1", "model": "x"},
        models=httpx.Client(transport=httpx.MockTransport(lambda request: answer))))
    assert usage["completed"] == 1
    return out.read_bytes()


def test_the_images_of_a_batch_in_its_two_legs(tmp_path, without_key):
    raw = node_batch(tmp_path, "/v1/images/generations",
                     httpx.Response(200, json={"data": [{"b64_json": b64(grey_png())}, {"b64_json": b64(grey_png(8))}]}))
    assert not any(marking.is_marked(base64.b64decode(d["b64_json"]))
                   for d in json.loads(raw)["response"]["body"]["data"])
    without_key.setenv("CONTENT_SIGNING_DIR", str(ROOT_DIR))
    marking.reset()
    signed = json.loads(sign(tmp_path, raw, generator="batch.run", family="image"))
    assert [trusted(base64.b64decode(d["b64_json"]), "image/png") for d in signed["response"]["body"]["data"]] == [True] * 2
    assert signed["custom_id"] == "a" and signed["error"] is None


def test_the_speech_of_a_batch_in_its_two_legs(tmp_path, without_key):
    raw = node_batch(tmp_path, "/v1/audio/speech",
                     httpx.Response(200, content=wav(), headers={"content-type": "audio/wav"}))
    without_key.setenv("CONTENT_SIGNING_DIR", str(ROOT_DIR))
    marking.reset()
    audio = json.loads(sign(tmp_path, raw, generator="batch.run", family="tts", model="kokoro-82m"))
    audio = audio["response"]["body"]["audio"]
    assert audio["format"] == "wav" and trusted(base64.b64decode(audio["data"]), "audio/wav", "kokoro-82m")


def test_a_deferred_call(tmp_path):
    said = {"status": 200, "content_type": "audio/wav"}
    assert trusted(sign(tmp_path, wav(), generator="call.model", family="tts", response=said), "audio/wav")
    body = json.dumps({"data": [{"b64_json": b64(grey_png())}]}).encode()
    said = {"status": 200, "content_type": "application/json; charset=utf-8"}
    found = json.loads(sign(tmp_path, body, generator="call.model", family="image", response=said))
    assert trusted(base64.b64decode(found["data"][0]["b64_json"]), "image/png")
    # An error of the model is the answer, without anything to sign.
    error = b'{"error": {"message": "no"}}'
    said = {"status": 400, "content_type": "application/json"}
    assert json.loads(sign(tmp_path, error, generator="call.model", family="image", response=said)) == json.loads(error)


def test_a_piece_of_music(tmp_path):
    assert trusted(sign(tmp_path, wav(), generator="music.run", family="music", model="m"), "audio/wav", "m")


@pytest.mark.parametrize("fmt, mime", [("opus", "audio/ogg"), ("aac", "audio/aac"), ("pcm", "audio/pcm")])
def test_a_speech_without_a_place_for_a_manifest_has_the_watermark(tmp_path, monkeypatch, fmt, mime):
    from queve_common.marking.watermark import media

    speech = media.encode(*media.decode(wav(1), "audio/wav"), mime) if fmt != "pcm" else wav(1)[44:]
    line = record({"audio": {"data": b64(speech), "format": fmt}})
    said = {"status": 200, "content_type": mime}

    def both() -> tuple[bytes, bytes]:
        found = json.loads(sign(tmp_path, line, generator="batch.run", family="tts"))
        return (base64.b64decode(found["response"]["body"]["audio"]["data"]),
                sign(tmp_path, speech, generator="call.model", family="tts", response=said))

    assert not watermark.find(speech, mime) and all(watermark.find(s, mime) for s in both())
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    assert both() == (speech, speech)                   # nothing to put in it


def test_every_content_that_it_signs_has_its_watermark(tmp_path):
    from queve_common.marking.watermark import media

    music = media.encode(media.decode(wav(2), "audio/wav")[0], 48000, "audio/wav")
    found = sign(tmp_path, music, generator="music.run", family="music")
    assert watermark.find(found, "audio/wav", "music") and marking.read(found, anchors=SIGNING_ROOT).watermarked
    body = record({"data": [{"b64_json": b64(grey_png(256))}]})
    image = json.loads(sign(tmp_path, body, generator="batch.run", family="image"))["response"]["body"]["data"][0]
    assert watermark.find(base64.b64decode(image["b64_json"]), "image/png")


def test_the_lines_with_an_error_go_as_they_are(tmp_path):
    failed = record({"error": {"message": "no"}}, 400, {"code": "request_failed", "message": "no"})
    assert json.loads(sign(tmp_path, failed, generator="batch.run", family="image")) == json.loads(failed)


def test_what_brings_the_name_of_queve_is_signed_again(tmp_path, without_key):
    """A node can write «queve» in a manifest signed by itself: it is not taken for that of queve."""
    from queve_common.marking import certs

    without_key.setenv("CONTENT_SIGNING_DIR", str(certs.make_test_chain(tmp_path / "other")))
    forged = marking.mark(grey_png(), marking.Origin("falso"))
    without_key.setenv("CONTENT_SIGNING_DIR", str(ROOT_DIR))
    marking.reset()
    assert marking.is_marked(forged)
    found = json.loads(sign(tmp_path, record({"data": [{"b64_json": b64(forged)}]}), generator="batch.run", family="image"))
    assert trusted(base64.b64decode(found["response"]["body"]["data"][0]["b64_json"]), "image/png")


@pytest.mark.parametrize("content, params", [
    (record({"data": [{"url": "http://node/x.png"}]}), {"generator": "batch.run", "family": "image"}),
    (record({"data": []}), {"generator": "batch.run", "family": "image"}),
    (record({"data": [{"b64_json": b64(b"no es una imagen")}]}), {"generator": "batch.run", "family": "image"}),
    (record({"data": [{"b64_json": "%%"}]}), {"generator": "batch.run", "family": "image"}),
    (record({"audio": {"data": b64(wav()), "format": "opus"}}), {"generator": "batch.run", "family": "tts"}),
    (record({"audio": {"data": b64(b"texto"), "format": "mp3"}}), {"generator": "batch.run", "family": "tts"}),
    (record({"audio": {"data": b64(b"OggS" + bytes(60)), "format": "opus"}}), {"generator": "batch.run", "family": "tts"}),
    (b"texto", {"generator": "call.model", "family": "tts", "response": {"content_type": "audio/aac"}}),
    (b"no es JSON\n", {"generator": "batch.run", "family": "image"}),
    (grey_png(), {"generator": "call.model", "family": "image", "response": {"content_type": "text/plain"}}),
    (grey_png(), {"generator": "call.model", "family": "tts", "response": {"content_type": "text/plain"}}),
    (grey_png(), {"generator": "video.run", "family": "video"}),
])
def test_what_is_not_what_the_part_generates_is_not_signed(tmp_path, content, params):
    with pytest.raises(Permanent):
        sign(tmp_path, content, **params)


ROOT_DIR = Path(marking.os.environ["CONTENT_SIGNING_DIR"])
