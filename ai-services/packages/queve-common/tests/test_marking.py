"""The marking of what queve generates with AI (queve_common.marking; docs/design/content-marking.md): the manifest of
C2PA signed with a chain of tests and checked against its root, the unsigned metadata of each format, what it leaves
as it is, the certificates, the executors without a signer and the marking proxy in front of an engine."""

from __future__ import annotations

import base64
import io
import json
import shutil
import struct
import subprocess
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from queve_common import marking
from queve_common.executors import HANDLERS
from queve_common.executors.base import GENERATING, MARKING
from queve_common.executors.server import Executor
from queve_common.marking import Origin, certs, label, metadata
from queve_common.marking.testing import use_test_signer

c2pa = pytest.importorskip("c2pa")
FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
ORIGIN = Origin("z-image-turbo", "bf16")


@pytest.fixture
def signer(tmp_path, monkeypatch):
    """A chain of tests in the environment; its root, the anchor."""
    for name in ("CONTENT_MARKING_ENABLED", "CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY"):
        monkeypatch.delenv(name, raising=False)
    root = use_test_signer(tmp_path / "signing")
    yield root.read_text()
    for name in ("CONTENT_MARKING_ENABLED", "CONTENT_SIGNING_DIR"):
        monkeypatch.delenv(name, raising=False)
    marking.reset()


def png(size: int = 16) -> bytes:
    import zlib

    rows =b"".join(b"\x00" + b"".join(bytes((x * 8 % 256, y * 8 % 256, 90)) for x in range(size)) for y in range(size))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (metadata.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def wav(seconds: float = 0.5) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x10" * int(16000 * seconds))
    return out.getvalue()


def encoded(tmp_path: Path, suffix: str) -> bytes:
    """A short tone, or a clip, in a format of ffmpeg."""
    out = tmp_path / f"sample{suffix}"
    source = ["-f", "lavfi", "-i", "testsrc=size=64x48:rate=10:duration=1"] if suffix in (".mp4", ".jpg") else \
        ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    extra = ["-frames:v", "1"] if suffix == ".jpg" else ["-pix_fmt", "yuv420p"] if suffix == ".mp4" else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", *source, *extra, str(out)], check=True)
    return out.read_bytes()


def tags(data: bytes, suffix: str, tmp_path: Path) -> dict:
    path = tmp_path / f"probe{suffix}"
    path.write_bytes(data)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    return {k.lower(): v for k, v in (json.loads(r.stdout).get("format") or {}).get("tags", {}).items()}


# -- The manifest --------------------------------------------------------------------------------------------------

def test_an_image_carries_a_manifest_of_queve_trusted_with_its_root(signer):
    marked = marking.mark(png(), ORIGIN)
    reading = marking.read(marked, anchors=signer)
    assert reading.state == "Trusted" and reading.ours
    assert reading.action["action"] == "c2pa.created"
    assert reading.action["digitalSourceType"] == marking.DIGITAL_SOURCE_TYPE
    assert reading.action["softwareAgent"] == {"name": "z-image-turbo", "version": "bf16"}
    assert reading.action["when"].endswith("Z")
    # Without a thumbnail: a small image does not double.
    assert len(marked) - len(png()) < 8000


def test_without_the_root_the_signature_is_valid_but_of_an_unknown_signer(signer):
    reading = marking.read(marking.mark(png(), ORIGIN))
    assert reading.state == "Valid" and reading.ours
    assert "signingCredential.untrusted" in reading.failures


def test_a_changed_byte_breaks_the_manifest(signer):
    marked = bytearray(marking.mark(png(), ORIGIN))
    idat = marked.index(b"IDAT")
    marked[idat + 10] ^= 0xFF
    assert marking.read(bytes(marked), anchors=signer).state == "Invalid"


def test_another_root_does_not_trust_it(signer, tmp_path):
    other = certs.make_test_chain(tmp_path / "other") / "root.pem"
    reading = marking.read(marking.mark(png(), ORIGIN), anchors=other.read_text())
    assert reading.state == "Valid" and "signingCredential.untrusted" in reading.failures


def test_marking_twice_leaves_it_as_it_was(signer):
    once = marking.mark(png(), ORIGIN)
    assert marking.is_marked(once) and not marking.is_marked(png())
    assert marking.mark(once, ORIGIN) == once


@pytest.mark.parametrize("suffix", [".wav", ".mp3", ".flac", ".mp4", ".jpg"])
def test_each_format_of_the_media(signer, tmp_path, suffix):
    if suffix != ".wav" and not FFMPEG:
        pytest.skip("ffmpeg")
    data = wav() if suffix == ".wav" else encoded(tmp_path, suffix)
    path = tmp_path / f"out{suffix}"
    path.write_bytes(data)
    assert marking.mark_file(path, ORIGIN)
    reading = marking.read(path.read_bytes(), marking.SUFFIXES[suffix], anchors=signer)
    assert reading.state == "Trusted" and reading.action["digitalSourceType"] == marking.DIGITAL_SOURCE_TYPE
    # Its type is still known by its bytes (a signed FLAC begins as an MP3).
    assert marking.mime_of(path.read_bytes()) == marking.SUFFIXES[suffix] and marking.is_marked(path.read_bytes())
    if FFMPEG and suffix in (".mp3", ".flac", ".wav"):
        # The file still plays, with its metadata for those that do not read C2PA.
        found = tags(path.read_bytes(), suffix, tmp_path)
        text = json.dumps(found, ensure_ascii=False)
        assert "trainedAlgorithmicMedia" in text and "z-image-turbo" in text, found


def test_what_it_leaves_as_it_is(signer, tmp_path):
    assert marking.mime_of(b"ID3") == marking.mime_of(b"ID3\x04" + bytes(20)) == "audio/mpeg"
    ogg = b"OggS" + bytes(60)
    assert marking.mark(ogg, ORIGIN) == ogg                  # no place for a manifest (Opus)
    assert marking.mark(b"\x00" * 40, ORIGIN, "audio/pcm") == b"\x00" * 40
    path = tmp_path / "speech.ogg"
    path.write_bytes(ogg)
    assert not marking.mark_file(path, ORIGIN)


def test_off_nothing_changes(signer, monkeypatch):
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")
    assert marking.mark(png(), ORIGIN) == png() and marking.ready()


def test_on_without_a_signer_nothing_leaves(monkeypatch):
    for name in ("CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY", "CONTENT_MARKING_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    marking.reset()
    assert not marking.ready()
    with pytest.raises(marking.MarkingUnavailable):
        marking.mark(png(), ORIGIN)


def test_the_signer_from_the_variables_of_compose(signer, monkeypatch, tmp_path):
    folder = Path(marking.os.environ["CONTENT_SIGNING_DIR"])
    monkeypatch.delenv("CONTENT_SIGNING_DIR")
    monkeypatch.setenv("CONTENT_SIGNING_CHAIN", base64.b64encode((folder / "chain.pem").read_bytes()).decode())
    monkeypatch.setenv("CONTENT_SIGNING_KEY", base64.b64encode((folder / "key.pem").read_bytes()).decode())
    marking.reset()
    assert marking.read(marking.mark(png(), ORIGIN), anchors=signer).state == "Trusted"


# -- The metadata without a signature --------------------------------------------------------------------------------

def test_the_xmp_of_a_png_and_a_jpeg():
    found = metadata.add(png(), "image/png", "Generado con IA", "queve")
    assert b"iTXt" in found and b"trainedAlgorithmicMedia" in found
    assert metadata.add(found, "image/png", "x", "y") == found               # once
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
    marked = metadata.add(jpeg, "image/jpeg", "Generado con IA", "queve")
    assert marked.index(b"\xff\xe1") == len(jpeg) - 2 and b"trainedAlgorithmicMedia" in marked
    assert metadata.add(marked, "image/jpeg", "x", "y") == marked


def test_an_id3_tag_is_extended_not_repeated():
    v3 = b"ID3\x03\x00\x00" + metadata._synchsafe(21) + b"TIT2\x00\x00\x00\x05\x00\x00\x00abcd" + bytes(6)
    out = metadata.add(v3 + b"\xff\xfb\x90\x00", "audio/mpeg", "Generado con IA", "queve")
    assert out.count(b"ID3") == 1 and out[3] == 3 and "DigitalSourceType".encode("utf-16-le") in out
    assert out.endswith(b"\xff\xfb\x90\x00") and metadata.unsynchsafe(out[6:10]) == len(out) - 14
    assert metadata.add(out, "audio/mpeg", "x", "y") == out


# -- The certificates ----------------------------------------------------------------------------------------------

def test_the_leaf_of_tests_is_what_c2pa_asks(tmp_path):
    folder = certs.make_test_chain(tmp_path)
    assert certs.leaf_problems(certs.load_chain((folder / "chain.pem").read_bytes())[0]) == []


def test_a_leaf_without_the_usages_of_c2pa(tmp_path):
    from cryptography.x509.oid import ExtendedKeyUsageOID

    folder = certs.make_test_chain(tmp_path, eku=[ExtendedKeyUsageOID.SERVER_AUTH], leaf_days=400)
    problems = certs.leaf_problems(certs.load_chain((folder / "chain.pem").read_bytes())[0])
    assert any("claimSigning" in p for p in problems) and any("documentSigning" in p for p in problems)
    assert any("400 days" in p for p in problems)


def test_the_check_of_the_command_line(tmp_path):
    from queve_common.marking.__main__ import main

    assert main(["check", str(certs.make_test_chain(tmp_path) / "chain.pem")]) == 0


# -- The executors -------------------------------------------------------------------------------------------------

def test_an_executor_without_a_signer_does_not_offer_its_marking_steps(monkeypatch, tmp_path, signer):
    monkeypatch.setitem(HANDLERS, "test.merge", lambda ctx: (None, {}))
    monkeypatch.setattr("queve_common.executors.base.MARKING", MARKING | {"test.merge"})
    monkeypatch.setattr("queve_common.executors.server.MARKING", MARKING | {"test.merge"})
    executor = Executor(str(tmp_path))
    assert "test.merge" in executor.steps()
    monkeypatch.delenv("CONTENT_SIGNING_DIR")
    assert "test.merge" not in executor.steps()
    status, answer = executor.run("test.merge", {"part": {"id": 1}})
    assert status == 404 and not answer["retryable"]
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")
    assert "test.merge" in executor.steps()


def test_an_executor_without_a_signer_says_what_it_leaves_unsigned(monkeypatch, tmp_path, signer):
    """The steps of the engines are offered without the key: queve signs what they give (design, 2.5)."""
    monkeypatch.setitem(HANDLERS, "test.run", lambda ctx: (None, {}))
    monkeypatch.setattr("queve_common.executors.server.GENERATING", GENERATING | {"test.run"})
    executor = Executor(str(tmp_path))
    assert "test.run" in executor.steps() and executor.unsigned() == []
    monkeypatch.delenv("CONTENT_SIGNING_DIR")
    assert "test.run" in executor.steps() and "test.run" in executor.unsigned()
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")
    assert executor.unsigned() == []


def test_a_mark_with_the_name_of_queve_by_another_signer_does_not_count(signer, tmp_path, monkeypatch):
    """What a node hands in may bring a manifest that says «queve», signed by anyone: `again` signs it all the same."""
    monkeypatch.setenv("CONTENT_SIGNING_DIR", str(certs.make_test_chain(tmp_path / "other")))
    marking.reset()
    forged = marking.mark(png(), Origin("otro"))
    monkeypatch.setenv("CONTENT_SIGNING_DIR", str(tmp_path / "signing"))
    marking.reset()
    assert marking.is_marked(forged) and marking.read(forged, anchors=signer).state != "Trusted"
    assert marking.mark(forged, ORIGIN) is forged
    signed = marking.read(marking.mark(forged, ORIGIN, again=True), anchors=signer)
    assert signed.state == "Trusted" and signed.action["softwareAgent"]["name"] == ORIGIN.model


# -- The marking proxy ---------------------------------------------------------------------------------------------

class Engine(BaseHTTPRequestHandler):
    """An engine of images and speech as LocalAI and Speaches answer."""
    protocol_version = "HTTP/1.1"

    def _send(self, status, kind, body, chunked=False):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for i in range(0, len(body), 7):
                piece = body[i:i + 7]
                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
            self.wfile.write(b"0\r\n\r\n")
            return
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path == "/v1/models":
            self._send(200, "application/json", json.dumps({"data": [{"id": "image"}],
                                                            "key": self.headers.get("Authorization")}).encode())
        elif self.path == "/generated/1.png":
            self._send(200, "image/png", png())
        else:
            self._send(404, "application/json", b'{"error": "not found"}')

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/images/generations":
            item = {"b64_json": base64.b64encode(png()).decode(), "revised_prompt": "x"}
            self._send(200, "application/json", json.dumps({"created": 1, "data": [item] * 2}).encode())
        elif self.path == "/v1/audio/speech":
            fmt = body.get("response_format")
            if fmt == "wav":
                self._send(200, "audio/wav", wav())
            else:
                self._send(200, "audio/pcm", b"\x01\x02" * 1000, chunked=True)
        elif self.path == "/v1/audio/transcriptions":
            self._send(200, "application/json", b'{"text": "hola"}', chunked=True)

    def log_message(self, *args):
        pass


@pytest.fixture
def proxy(signer):
    from queve_common.marking.proxy import make_server

    engine = ThreadingHTTPServer(("127.0.0.1", 0), Engine)
    front = make_server(("127.0.0.1", 0), f"http://127.0.0.1:{engine.server_address[1]}", "image")
    for server in (engine, front):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    with httpx.Client(base_url=f"http://127.0.0.1:{front.server_address[1]}", timeout=10) as client:
        yield client, signer
    for server in (front, engine):
        server.shutdown()
        server.server_close()


def test_the_proxy_marks_the_images_of_the_route_of_openai(proxy):
    client, root = proxy
    r = client.post("/v1/images/generations", json={"model": "z-image-turbo", "prompt": "un gato", "n": 2},
                    headers={"Authorization": "Bearer k"})
    assert r.status_code == 200 and r.headers["X-Content-Marking"] == "c2pa"
    data = r.json()
    assert data["data"][0]["revised_prompt"] == "x" and len(data["data"]) == 2
    for item in data["data"]:
        reading = marking.read(base64.b64decode(item["b64_json"]), anchors=root)
        assert reading.state == "Trusted" and reading.action["softwareAgent"]["name"] == "z-image-turbo"


def test_the_proxy_marks_a_speech_and_an_image_by_its_address(proxy):
    client, root = proxy
    r = client.post("/v1/audio/speech", json={"model": "tts", "input": "Hola", "response_format": "wav"})
    assert r.headers["content-type"] == "audio/wav"
    assert marking.read(r.content, anchors=root).state == "Trusted"
    r = client.get("/generated/1.png")
    assert marking.read(r.content, anchors=root).action["softwareAgent"]["name"] == "image"


def test_the_proxy_passes_on_the_rest_as_it_comes(proxy):
    client, _ = proxy
    r = client.get("/v1/models", headers={"Authorization": "Bearer k"})
    assert r.json()["key"] == "Bearer k" and "X-Content-Marking" not in r.headers
    r = client.post("/v1/audio/speech", json={"model": "tts", "input": "Hola", "response_format": "pcm"})
    assert r.content == b"\x01\x02" * 1000 and "X-Content-Marking" not in r.headers
    assert client.post("/v1/audio/transcriptions", json={}).json() == {"text": "hola"}
    assert client.get("/nothing").status_code == 404


# -- The visible label ----------------------------------------------------------------------------------------------

def points(data: bytes):
    """A picture as Pillow opens it, to compare its points."""
    image = pytest.importorskip("PIL.Image").open(io.BytesIO(data))
    image.load()
    return image


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "WEBP"])
@pytest.mark.parametrize("size", [(1024, 1024), (512, 256), (40, 40)])
def test_the_label_is_in_the_lower_right_corner_and_nowhere_else(kind, size):
    from PIL import Image, ImageChops

    out = io.BytesIO()
    Image.new("RGB", size, (200, 220, 240)).save(out, kind, quality=95)
    before, after = points(out.getvalue()), points(label.image(out.getvalue()))
    assert after.format == kind and after.size == size and after.mode == before.mode
    changed = ImageChops.difference(before.convert("RGB"), after.convert("RGB")).convert("L").point(lambda v: 255 * (v > 24))
    left, top, right, bottom = changed.getbbox()
    assert left > size[0] / 3 and right <= size[0] and bottom <= size[1]
    if min(size) > 100:
        assert top > size[1] * 0.8
        corner = after.convert("L").crop((left, top, right, bottom)).getextrema()
        assert corner[0] < 90 and corner[1] > 230           # white letters on a dark box


def test_the_label_keeps_what_is_transparent():
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGBA", (300, 300), (10, 20, 30, 0)).save(out, "PNG")
    after = points(label.image(out.getvalue()))
    assert after.mode == "RGBA" and after.getpixel((5, 5))[3] == 0


def test_the_proxy_labels_an_image_only_if_it_is_asked(proxy, monkeypatch):
    client, root = proxy
    body = {"model": "z-image-turbo", "prompt": "un gato"}
    without = client.post("/v1/images/generations", json=body)
    plain = points(base64.b64decode(without.json()["data"][0]["b64_json"]))
    assert plain.tobytes() == points(png()).tobytes()
    assert client.post("/v1/images/generations", json={**body, "visible_label": False}).headers["X-Content-Marking"] == "c2pa"
    r = client.post("/v1/images/generations", json={**body, "visible_label": True})
    assert r.headers["X-Content-Marking"] == "c2pa, label" and r.json().keys() == without.json().keys()
    for item in r.json()["data"]:
        labelled = base64.b64decode(item["b64_json"])
        assert item["revised_prompt"] == "x" and points(labelled).tobytes() != plain.tobytes()
        assert marking.read(labelled, anchors=root).state == "Trusted"          # signed over the label
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "false")          # it is apart from the marks
    r = client.post("/v1/images/generations", json={**body, "visible_label": True})
    assert r.headers["X-Content-Marking"] == "label" and points(base64.b64decode(r.json()["data"][0]["b64_json"])).size == (16, 16)


def test_the_engine_gets_the_request_as_it_came_or_without_the_field(proxy, monkeypatch):
    client, _ = proxy
    asked = []

    def post(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        asked.append(raw)
        self._send(200, "audio/pcm", b"\x01\x02" * 10)

    monkeypatch.setattr(Engine, "do_POST", post)
    raw = b'{"model":  "tts", "input": "Hola",\n "voice": "ef_dora", "response_format": "pcm"}'
    r = client.post("/v1/audio/speech", content=raw)
    assert asked.pop() == raw and "X-Content-Marking" not in r.headers
    mentioned = json.dumps({"model": "tts", "input": "el campo visible_label", "response_format": "pcm"}).encode()
    client.post("/v1/audio/speech", content=mentioned)
    assert asked.pop() == mentioned
    for voice, notice in (("ef_dora", label.NOTICE), ("bf_emma", label.NOTICE_ENGLISH)):
        r = client.post("/v1/audio/speech", json={"model": "tts", "input": "Hola", "voice": voice, "visible_label": True,
                                                  "response_format": "pcm"})
        assert json.loads(asked.pop()) == {"model": "tts", "input": f"{notice}\n\nHola", "voice": voice, "response_format": "pcm"}
        assert r.headers["X-Content-Marking"] == "label"
    client.post("/v1/images/generations", json={"model": "image", "prompt": "x", "visible_label": False})
    assert json.loads(asked.pop()) == {"model": "image", "prompt": "x", "size": "1024x1024"}
    raw = b'{"model":  "image", "prompt": "x",\n "size": "512x512"}'
    client.post("/v1/images/generations", content=raw)
    assert asked.pop() == raw
    client.post("/v1/images/generations", json={"model": "image", "prompt": "x", "size": "64x64", "step": 90})
    assert json.loads(asked.pop()) == {"model": "image", "prompt": "x", "size": "64x64"}


def test_an_image_that_is_not_made_is_a_400_that_the_engine_does_not_see(proxy, monkeypatch):
    client, _ = proxy
    monkeypatch.setattr(Engine, "do_POST", lambda self: self._send(500, "text/plain", b"it was asked"))
    for body, param in (({"prompt": "x", "size": "4096x4096"}, "size"), ({}, "prompt")):
        r = client.post("/v1/images/generations", json={"model": "image", **body})
        assert r.status_code == 400 and r.json()["error"]["param"] == param


@pytest.mark.parametrize("route, body", [
    ("images/generations", {"visible_label": "sí"}), ("audio/speech", {"visible_label": 1}),
    ("images/generations", {"visible_label": True, "response_format": "url"})])
def test_a_label_that_is_asked_badly_is_a_400_that_the_engine_does_not_see(proxy, monkeypatch, route, body):
    client, _ = proxy
    monkeypatch.setattr(Engine, "do_POST", lambda self: self._send(500, "text/plain", b"it was asked"))
    r = client.post(f"/v1/{route}", json={"model": "m", "prompt": "x", "input": "x", **body})
    assert r.status_code == 400 and r.json()["error"]["param"] == "visible_label"


@pytest.mark.parametrize("kind, answer", [("application/json", b'{"data": [{"url": "http://x/1.png"}]}'),
                                          ("application/json", b'{"data": []}'), ("image/png", b"\x89PNG")])
def test_an_image_that_cannot_be_labelled_does_not_leave(proxy, monkeypatch, kind, answer):
    client, _ = proxy

    def post(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._send(200, kind, answer)

    monkeypatch.setattr(Engine, "do_POST", post)
    r = client.post("/v1/images/generations", json={"model": "image", "prompt": "x", "visible_label": True})
    assert r.status_code == 502


def test_the_proxy_passes_on_a_form_while_it_arrives():
    """The audio of a transcription, of up to 2 GB: the engine has its beginning before its end has been sent."""
    from queve_common.marking.proxy import make_server

    began, got = threading.Event(), []

    class Listener(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            left, first = int(self.headers["Content-Length"]), self.rfile.read(1000)
            began.set()
            got.append((left, first + self.rfile.read(left - 1000), self.headers.get("Transfer-Encoding")))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    engine = ThreadingHTTPServer(("127.0.0.1", 0), Listener)
    front = make_server(("127.0.0.1", 0), f"http://127.0.0.1:{engine.server_address[1]}")
    for server in (engine, front):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    body = b"--b\r\n" + b"audio" * 100_000 + b"\r\n--b--\r\n"

    def pieces():
        yield body[:300_000]
        assert began.wait(5), "the proxy waits for the whole form"
        yield body[300_000:]

    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{front.server_address[1]}", timeout=10) as client:
            for _ in range(2):              # the connection stays good for the next one
                r = client.post("/v1/audio/transcriptions", content=pieces(), headers={
                    "Content-Type": "multipart/form-data; boundary=b", "Content-Length": str(len(body))})
                assert r.status_code == 200
    finally:
        for server in (front, engine):
            server.shutdown()
            server.server_close()
    assert got == [(len(body), body, None)] * 2


def test_the_proxy_fails_rather_than_give_it_unmarked(proxy, monkeypatch):
    client, _ = proxy

    def broken(*args, **kwargs):
        raise RuntimeError("no key")

    monkeypatch.setattr("queve_common.marking.proxy.mark", broken)
    r = client.post("/v1/images/generations", json={"model": "image", "prompt": "x"})
    assert r.status_code == 502 and "marking" in r.json()["error"]["message"]


def test_the_proxy_does_not_start_without_a_signer(monkeypatch):
    from queve_common.marking import proxy as module

    for name in ("CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY", "CONTENT_MARKING_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MARKING_UPSTREAM", "http://127.0.0.1:1")
    with pytest.raises(SystemExit) as e:
        module.main()
    assert "no signer" in str(e.value)
