"""The watermark of what queve generates (queve_common.marking.watermark; docs/design/content-marking.md, 3.2): in each
format, before the manifest, once; the speech as the engine says it, through the marking proxy; and what does not leave
without it. With the doubles of its tools (queve_common.marking.testing): the real ones, in worker/tests/
test_watermark_tools.py."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import pickle
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

for _needed in ("c2pa", "numpy", "PIL", "av"):
    pytest.importorskip(_needed)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from queve_common import marking  # noqa: E402
from queve_common.marking import Origin, watermark  # noqa: E402
from queve_common.marking.testing import use_test_signer, use_test_watermark  # noqa: E402
from queve_common.marking.watermark import media, stream, tools, weights  # noqa: E402

ORIGIN = Origin("kokoro-82m")
VARIABLES = ("CONTENT_MARKING_ENABLED", "CONTENT_WATERMARK_ENABLED", "CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN",
             "CONTENT_SIGNING_KEY", "WATERMARK_DIR", "WATERMARK_TOOLS")
REAL = {name: getattr(tools, name) for name in ("image_mark", "image_read", "speech_mark", "speech_start", "speech_read",
                                                "music_mark", "music_read")}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    """A signer of tests and the doubles; its root, the anchor."""
    for name in VARIABLES:              # as they were at the end
        monkeypatch.setenv(name, os.environ.get(name, ""))
    for name, real in REAL.items():
        monkeypatch.setattr(tools, name, real)
    anchor = use_test_signer(tmp_path / "signing").read_text()
    use_test_watermark(tmp_path / "tools")
    yield anchor
    marking.reset()


def picture(kind: str = "PNG", mode: str = "RGB", size=(512, 384)) -> bytes:
    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    image = Image.fromarray(np.stack([x * 255 // w, y * 255 // h, np.full_like(x, 120)], -1).astype(np.uint8)).convert(mode)
    if mode == "RGBA":
        image.putalpha(Image.fromarray((x * 255 // w).astype(np.uint8)))
    out = io.BytesIO()
    image.save(out, kind)
    return out.getvalue()


def voice(seconds: float = 2, rate: int = 24000, channels: int = 1) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return np.repeat((0.3 * np.sin(2 * np.pi * 220 * t) * np.abs(np.sin(2 * np.pi * t))).astype(np.float32)[:, None],
                     channels, axis=1)


def clip(sound: bool = False) -> bytes:
    import av

    out = io.BytesIO()
    with av.open(out, "w", format="mp4") as target:
        stream_ = target.add_stream("libx264", rate=12)
        codec = stream_.codec_context
        codec.width, codec.height, codec.pix_fmt = 320, 192, "yuv420p"
        voice_ = target.add_stream("aac", rate=24000, layout="mono") if sound else None
        for i in range(18):
            frame = np.full((192, 320, 3), 90, np.uint8)
            frame[40:90, 10 + 8 * i:60 + 8 * i] = (200, 60, 40)
            target.mux(stream_.encode(av.VideoFrame.from_ndarray(frame, format="rgb24")))
        target.mux(stream_.encode(None))
        if voice_:
            frame = av.AudioFrame.from_ndarray((voice(1.5)[:, 0] * 32767).astype(np.int16)[None], format="s16", layout="mono")
            frame.sample_rate = 24000
            target.mux(voice_.encode(frame))
            target.mux(voice_.encode(None))
    return out.getvalue()


# -- Each format ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind, mime", [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_an_image_has_the_watermark_under_its_signature(root, kind, mime):
    data = picture(kind)
    marked = marking.mark(data, ORIGIN)
    assert not watermark.find(data, mime) and watermark.find(marked, mime)
    # The manifest signs the bytes already watermarked, and says so.
    reading = marking.read(marked, anchors=root)
    assert reading.state == "Trusted" and reading.watermarked
    image = Image.open(io.BytesIO(marked))
    assert image.format == kind and image.size == (512, 384)
    # Without its metadata and encoded again, the watermark is what is left.
    again = io.BytesIO()
    image.convert("RGB").save(again, "JPEG", quality=75)
    assert not marking.is_marked(again.getvalue()) and watermark.find(again.getvalue(), "image/jpeg")


def test_an_image_keeps_its_transparency():
    marked = Image.open(io.BytesIO(marking.mark(picture(mode="RGBA"), ORIGIN)))
    before = Image.open(io.BytesIO(picture(mode="RGBA")))
    assert marked.mode == "RGBA" and marked.getchannel("A").tobytes() == before.getchannel("A").tobytes()


@pytest.mark.parametrize("mime", ["audio/mpeg", "audio/flac", "audio/wav", "audio/ogg", "audio/aac", "audio/pcm"])
@pytest.mark.parametrize("rate, channels", [(24000, 1), (48000, 2)])
def test_a_speech_in_each_format(root, mime, rate, channels):
    if mime == "audio/pcm" and channels == 2:
        pytest.skip("a PCM of a speech has one channel")
    data = media.encode(voice(rate=rate, channels=channels), rate, mime)
    marked = marking.mark(data, ORIGIN, mime, rate=rate)
    assert not watermark.find(data, mime, rate=rate) and watermark.find(marked, mime, rate=rate)
    samples, found = media.decode(marked, mime, rate)
    assert abs(len(samples) / found - 2) < 0.1 and samples.shape[1] == channels
    if marking.markable(mime):
        assert marking.read(marked, mime, anchors=root).state == "Trusted"
    else:                               # all that Opus, AAC and PCM carry
        assert not marking.is_marked(marked, mime)


def test_a_clip_with_its_sound(root):
    data = clip(sound=True)
    marked = marking.mark(data, ORIGIN)
    assert not watermark.find(data, "video/mp4") and watermark.find(marked, "video/mp4")
    assert marking.read(marked, anchors=root).state == "Trusted"

    def shape(content):
        import av

        with av.open(io.BytesIO(content)) as source:
            frames = [f.pts * f.time_base for f in source.decode(video=0)]
        with av.open(io.BytesIO(content)) as source:
            return frames, b"".join(bytes(p) for p in source.demux(audio=0))

    assert shape(marked) == shape(data)         # the same moments, and the sound as it was


def test_music_has_that_of_its_own_tool():
    data = media.encode(voice(rate=48000, channels=2), 48000, "audio/wav")
    marked = marking.mark(data, ORIGIN, medium="music")
    assert watermark.find(marked, "audio/wav", "music") and not watermark.find(marked, "audio/wav")


def test_what_cannot_be_read_does_not_leave():
    for data, mime in ((b"OggS" + bytes(60), "audio/ogg"), (picture()[:300], "image/png"), (b"nada", "audio/mpeg"),
                       (media.encode(voice(), 24000, "audio/wav"), "audio/ogg")):
        with pytest.raises(marking.NotReadable):
            marking.mark(data, ORIGIN, mime)


# -- Once, and only if it is on ------------------------------------------------------------------------------------------------

def test_what_has_it_already_is_not_watermarked_again(tmp_path):
    for mime in ("audio/ogg", "audio/pcm"):         # no manifest says that they have it
        once = marking.mark_answer("audio/speech", mime, media.encode(voice(), 24000, mime), ORIGIN)
        assert marking.mark_answer("audio/speech", mime, once, ORIGIN) == once
    piece = tmp_path / "piece"
    piece.write_bytes(media.encode(voice(), 24000, "audio/flac"))
    assert marking.watermark_file(piece)
    once = piece.read_bytes()
    assert watermark.find(once, "audio/flac")
    assert marking.watermark_file(piece) and piece.read_bytes() == once


def test_who_has_seen_to_the_watermark_only_signs():
    data = picture()
    said = marking.mark(data, ORIGIN, watermarked=True)
    assert marking.read(said).watermarked and not watermark.find(said, "image/png")
    assert not marking.read(marking.mark(data, ORIGIN, watermarked=False)).watermarked


def test_off_only_the_signature_is_left(monkeypatch, root, tmp_path):
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    marked = marking.mark(picture(), ORIGIN)
    reading = marking.read(marked, anchors=root)
    assert reading.state == "Trusted" and not reading.watermarked and not watermark.find(marked, "image/png")
    opus = media.encode(voice(), 24000, "audio/ogg")
    assert marking.mark(opus, ORIGIN, "audio/ogg") == opus and not marking.marks("audio/ogg")
    piece = tmp_path / "piece.ogg"
    piece.write_bytes(opus)
    assert not marking.watermark_file(piece) and piece.read_bytes() == opus


def test_without_the_marks_there_is_no_watermark_either(monkeypatch):
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")
    assert not watermark.enabled() and marking.mark(picture(), ORIGIN) == picture()


def test_without_its_tools_nothing_leaves(tmp_path, monkeypatch):
    assert marking.ready()
    (tmp_path / "tools" / watermark.FILES["speech"]).unlink()
    assert not marking.ready()
    with pytest.raises(marking.MarkingUnavailable):
        marking.mark(media.encode(voice(), 24000, "audio/ogg"), ORIGIN, "audio/ogg")
    # An image that does not say its tools cannot mark, rather than find it out with the first content.
    monkeypatch.delenv("WATERMARK_TOOLS")
    assert not marking.ready()
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    assert marking.ready()


# -- The speech as it is said ---------------------------------------------------------------------------------------------------

def test_a_speech_in_pieces_is_the_same_as_whole():
    pcm = media.encode(voice(), 24000, "audio/pcm")
    whole = media.apply(pcm, "audio/pcm", "speech")
    speech, out = stream.SpeechFile("audio/pcm"), b""
    for at in range(0, len(pcm), 777):                  # also an odd number of bytes
        out += speech.feed(pcm[at:at + 777])
        assert len(out) >= at + min(777, len(pcm) - at) - 2 * tools.FRAME - 1       # no more than a frame behind
    out += speech.close()
    difference = np.frombuffer(out, "<i2").astype(int) - np.frombuffer(whole, "<i2")
    assert len(out) == len(pcm) and np.abs(difference).max() <= 1


@pytest.mark.parametrize("mime", ["audio/mpeg", "audio/flac", "audio/wav", "audio/ogg", "audio/aac", "audio/pcm"])
@pytest.mark.parametrize("rate", [None, 16000])
def test_a_speech_in_the_format_that_was_asked_for(mime, rate):
    pcm = media.encode(voice(), 24000, "audio/pcm")
    speech = stream.SpeechFile(mime, rate)
    data = b"".join(speech.feed(pcm[at:at + 4800]) for at in range(0, len(pcm), 4800)) + speech.close()
    samples, found = media.decode(data, mime, rate or 24000)
    assert found == (48000 if mime == "audio/ogg" else rate or 24000) and abs(len(samples) / found - 2) < 0.15
    assert watermark.find(data, mime, rate=rate or 24000)


class Speaches(BaseHTTPRequestHandler):
    """An engine of speech that gives its samples as it says them, and waits in between."""
    protocol_version = "HTTP/1.1"
    asked: list = []
    pause = 0.0
    cut = False

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).asked.append(body)
        if body.get("voice") == "nobody" or body.get("response_format") not in ("pcm", "mp3"):
            answer = b'{"detail": "no"}'
            self.send_response(422)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)
            return
        pcm = media.encode(voice(), 24000, "audio/pcm")
        self.send_response(200)
        self.send_header("Content-Type", f"audio/{body['response_format']}")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for i, at in enumerate(range(0, len(pcm), 24000)):
            if i:
                time.sleep(self.pause)
            piece = pcm[at:at + 24000]
            self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
            self.wfile.flush()
            if self.cut:
                self.close_connection = True
                return
        self.wfile.write(b"0\r\n\r\n")

    def log_message(self, *args):
        pass


@pytest.fixture
def proxy(monkeypatch):
    from queve_common.marking.proxy import make_server

    monkeypatch.setattr(Speaches, "asked", [])
    engine = ThreadingHTTPServer(("127.0.0.1", 0), Speaches)
    front = make_server(("127.0.0.1", 0), f"http://127.0.0.1:{engine.server_address[1]}", "tts")
    for server in (engine, front):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    with httpx.Client(base_url=f"http://127.0.0.1:{front.server_address[1]}", timeout=20) as client:
        yield client
    for server in (front, engine):
        server.shutdown()
        server.server_close()


REQUEST = {"model": "kokoro-82m", "input": "Hola", "voice": "ef_dora"}


@pytest.mark.parametrize("fmt, mime, marks", [
    (None, "audio/mpeg", "c2pa, watermark"), ("flac", "audio/flac", "c2pa, watermark"),
    ("wav", "audio/wav", "c2pa, watermark"), ("opus", "audio/ogg", "watermark"), ("aac", "audio/aac", "watermark"),
    ("pcm", "audio/pcm", "watermark")])
def test_the_proxy_asks_for_the_samples_and_gives_the_format(proxy, root, fmt, mime, marks):
    r = proxy.post("/v1/audio/speech", json={**REQUEST, **({"response_format": fmt} if fmt else {})})
    assert r.status_code == 200 and r.headers["content-type"] == mime and r.headers["X-Content-Marking"] == marks
    assert Speaches.asked == [{**REQUEST, "response_format": "pcm", "sample_rate": 24000}]
    assert watermark.find(r.content, mime)
    if "c2pa" in marks:
        reading = marking.read(r.content, mime, anchors=root)
        assert reading.state == "Trusted" and reading.watermarked
        assert reading.action["softwareAgent"]["name"] == "kokoro-82m"


@pytest.mark.parametrize("fmt", ["pcm", "opus", "aac"])
def test_the_proxy_gives_a_speech_while_it_is_being_said(proxy, monkeypatch, fmt):
    monkeypatch.setattr(Speaches, "pause", 0.7)
    started = time.monotonic()
    with proxy.stream("POST", "/v1/audio/speech", json={**REQUEST, "response_format": fmt}) as r:
        pieces = r.iter_raw()
        next(pieces)
        first = time.monotonic() - started
        for _ in pieces:
            pass
    assert first < 0.6 and time.monotonic() - started > 2


def test_the_proxy_says_the_notice_of_a_speech_that_asks_for_it(proxy):
    r = proxy.post("/v1/audio/speech", json={**REQUEST, "visible_label": True, "response_format": "opus"})
    assert r.headers["X-Content-Marking"] == "watermark, label" and watermark.find(r.content, "audio/ogg")
    [asked] = Speaches.asked
    assert asked["input"] == "Audio generado con inteligencia artificial.\n\nHola" and "visible_label" not in asked
    r = proxy.post("/v1/audio/speech", json={**REQUEST, "visible_label": True, "response_format": "wav"})
    assert r.headers["X-Content-Marking"] == "c2pa, watermark, label"


def test_the_engine_gets_the_figures_of_a_speech_as_it_reads_them(proxy, monkeypatch):
    """What is asked at once (the API, the chat reading aloud, a page), with the watermark and without it."""
    asked = {**REQUEST, "input": "Son 21,50 € al 68,4 %.", "response_format": "pcm"}
    said = "Son veintiún euros y 50 céntimos al 68 coma 4 %."
    assert proxy.post("/v1/audio/speech", json=asked).status_code == 200
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    proxy.post("/v1/audio/speech", json=asked)
    proxy.post("/v1/audio/speech", json={**asked, "visible_label": True})
    proxy.post("/v1/audio/speech", json={**asked, "voice": "af_heart"})
    assert [a["input"] for a in Speaches.asked] == [
        said, said, f"Audio generado con inteligencia artificial.\n\n{said}", asked["input"]]


def test_the_proxy_passes_on_what_the_engine_does_not_take(proxy):
    r = proxy.post("/v1/audio/speech", json={**REQUEST, "voice": "nobody"})
    assert r.status_code == 422 and r.json() == {"detail": "no"} and "X-Content-Marking" not in r.headers
    assert proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": "midi"}).status_code == 422
    assert proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": "midi", "sample_rate": 1}).status_code == 422
    assert Speaches.asked[1]["response_format"] == "midi"            # as it came


def test_a_speech_that_cannot_be_watermarked_is_an_error(proxy, monkeypatch):
    def broken(*args):
        raise RuntimeError("no memory")

    monkeypatch.setattr(tools, "speech_mark", broken)
    for fmt in ("pcm", "opus", "mp3"):
        r = proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": fmt})
        assert r.status_code == 502 and "marking" in r.json()["error"]["message"]


@pytest.mark.parametrize("engine", [True, False])
def test_a_speech_that_fails_halfway_is_seen_to_be_cut(proxy, monkeypatch, engine):
    """By its engine, or by its watermark: never a shorter speech that looks whole."""
    if engine:
        monkeypatch.setattr(Speaches, "cut", True)
    else:
        real = tools.speech_mark

        def broken(samples, state):
            if state["at"]:
                raise RuntimeError("no memory")
            return real(samples, state)

        monkeypatch.setattr(tools, "speech_mark", broken)
    with pytest.raises(httpx.RemoteProtocolError):
        proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": "pcm"})
    # The one that is signed goes whole or does not go.
    assert proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": "wav"}).status_code == 502


def test_a_speech_cut_by_its_engine_is_cut_too_without_the_watermark(proxy, monkeypatch):
    monkeypatch.setattr(Speaches, "cut", True)
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    for fmt in ("pcm", "mp3"):
        with pytest.raises(httpx.RemoteProtocolError):
            proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": fmt})


def test_with_the_watermark_off_the_proxy_does_not_touch_the_request(proxy, monkeypatch):
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    r = proxy.post("/v1/audio/speech", json={**REQUEST, "response_format": "pcm"})
    assert r.content == media.encode(voice(), 24000, "audio/pcm") and "X-Content-Marking" not in r.headers
    assert Speaches.asked == [{**REQUEST, "response_format": "pcm"}]


# -- Its tools ---------------------------------------------------------------------------------------------------------------

def test_a_file_with_another_sum_is_not_installed(tmp_path, monkeypatch):
    source = tmp_path / "weights"
    source.write_bytes(b"other")
    monkeypatch.setitem(weights.TOOLS, "image", ("image.onnx", source.as_uri(), hashlib.sha256(b"these").hexdigest(), None))
    with pytest.raises(SystemExit, match="SHA-256"):
        weights.install(tmp_path / "out", ["image"])
    assert not list((tmp_path / "out").iterdir())
    monkeypatch.setitem(weights.TOOLS, "image", ("image.onnx", source.as_uri(), hashlib.sha256(b"other").hexdigest(), None))
    weights.install(tmp_path / "out", ["image"])
    assert (tmp_path / "out" / "image.onnx").read_bytes() == b"other"


def test_a_checkpoint_is_read_without_running_what_it_brings(tmp_path):
    class Harmful:
        def __reduce__(self):
            return os.system, (f"touch {tmp_path / 'ran'}",)

    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as z:
        z.writestr("generator/data.pkl", pickle.dumps({"model": {"bits": 16}, "xp.cfg": Harmful()}))
    assert weights.read_checkpoint(content.getvalue()) == {"bits": 16}
    assert not (tmp_path / "ran").exists()


def test_the_images_of_a_json_have_both_marks(root):
    from queve_common.marking.proxy import mark_images

    answer = json.dumps({"data": [{"b64_json": base64.b64encode(picture()).decode()}]}).encode()
    marked, count = mark_images(answer, ORIGIN)
    image = base64.b64decode(json.loads(marked)["data"][0]["b64_json"])
    assert count == 1 and watermark.find(image, "image/png") and marking.read(image, anchors=root).state == "Trusted"


def test_the_command_that_finds_it(tmp_path, capsys):
    from queve_common.marking.__main__ import main

    for name, mime, medium in (("a.png", "image/png", None), ("a.opus", "audio/ogg", None), ("a.aac", "audio/aac", None),
                               ("a.pcm", "audio/pcm", None), ("a.wav", "audio/wav", "music")):
        data = picture() if mime == "image/png" else media.encode(voice(), 24000, mime)
        path = tmp_path / name
        asked = ["find", str(path), *([medium] if medium else [])]
        path.write_bytes(data)
        assert main(asked) == 1, name
        path.write_bytes(watermark.apply(data, mime, medium))
        assert main(asked) == 0 and "watermarked by queve" in capsys.readouterr().out, name
