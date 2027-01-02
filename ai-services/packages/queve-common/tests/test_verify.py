"""The public validator (queve_common.marking.verify; docs/design/content-marking.md, 6): who signed a file and whether it
has the watermark, in every case that it tells apart, and what a hostile file cannot do. Each check runs in its own
process, as in the service, with the doubles of the tools of the watermark (verify_check.py)."""

from __future__ import annotations

import base64
import hashlib
import http.client
import io
import json
import logging
import os
import shutil
import socket
import subprocess
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

for _needed in ("c2pa", "numpy", "PIL", "av"):
    pytest.importorskip(_needed)

import c2pa  # noqa: E402
import numpy as np  # noqa: E402
from cryptography import x509  # noqa: E402
from PIL import Image  # noqa: E402

from queve_common import marking  # noqa: E402
from queve_common.marking import Origin, certs, metadata, tsa_double, verify, watermark  # noqa: E402
from queve_common.marking.testing import use_test_signer, use_test_watermark  # noqa: E402
from queve_common.marking.verify import Refused, check, server  # noqa: E402
from queve_common.marking.watermark import media, tools  # noqa: E402

TESTS = Path(__file__).parent
ORIGIN = Origin("z-image-turbo")
REAL = {name: getattr(tools, name) for name in ("image_mark", "image_read", "speech_mark", "speech_start", "speech_read",
                                                "music_mark", "music_read")}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@pytest.fixture(autouse=True)
def signing(tmp_path, monkeypatch):
    """queve as a deployment has it: its signer, its root given to the validator and the doubles of the watermark, here and
    in the process of each check."""
    for name in ("CONTENT_MARKING_ENABLED", "CONTENT_WATERMARK_ENABLED", "CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN",
                 "CONTENT_SIGNING_KEY", "CONTENT_SIGNING_TSA_URL", "CONTENT_SIGNING_TSA_ROOTS", "WATERMARK_DIR",
                 "WATERMARK_TOOLS", "CONTENT_SIGNING_RETIRED"):
        monkeypatch.setenv(name, os.environ.get(name, ""))
    for name, real in REAL.items():
        monkeypatch.setattr(tools, name, real)
    root = use_test_signer(tmp_path / "signing")
    use_test_watermark(tmp_path / "tools")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setenv("WORK_DIR", str(work))
    monkeypatch.setenv("CONTENT_SIGNING_ROOTS", b64(root.read_bytes()))
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(TESTS), str(TESTS.parent)]))
    monkeypatch.setattr(server, "check_module", lambda: ("verify_check",))
    yield tmp_path / "signing"
    marking.reset()


def png(size: int = 256) -> bytes:
    y, x = np.mgrid[0:size, 0:size]
    return saved(Image.fromarray(np.stack([x * 255 // size, y * 255 // size, np.full_like(x, 120)], -1).astype(np.uint8)))


def saved(image, kind: str = "PNG", **options) -> bytes:
    out = io.BytesIO()
    image.save(out, kind, **options)
    return out.getvalue()


def voice(mime: str = "audio/wav", seconds: float = 4, rate: int = 24000) -> bytes:
    t = np.arange(int(seconds * rate)) / rate
    return media.encode((.2 * np.sin(2 * np.pi * 300 * t))[:, None].astype(np.float32), rate, mime)


def checked(data: bytes, tmp_path: Path) -> dict:
    path = tmp_path / "file"
    path.write_bytes(data)
    return server.verify(path)


def refused(data: bytes, tmp_path: Path) -> str:
    with pytest.raises(Refused) as e:
        checked(data, tmp_path)
    return e.value.code


def sign_as(folder: Path, data: bytes, monkeypatch, **chain) -> bytes:
    """Something signed as queve signs, by another one."""
    certs.make_test_chain(folder, **chain)
    monkeypatch.setenv("CONTENT_SIGNING_DIR", str(folder))
    marking.reset()
    return marking.mark(data, ORIGIN)


# -- Who signed it ---------------------------------------------------------------------------------------------------------

def test_what_queve_generates_is_of_queve_and_has_its_watermark(tmp_path):
    found = checked(marking.mark(png(), ORIGIN), tmp_path)
    assert (found["outcome"], found["watermark"], found["type"]) == ("queve", "found", "image/png")
    assert found["signer"]["organization"] == "queve (pruebas)" and found["signer"]["signed_at"] is None
    assert found["manifest"]["system"].startswith("queve") and found["manifest"]["model"] == "z-image-turbo"
    assert found["manifest"]["ai_generated"] and found["manifest"]["declares_watermark"] and found["manifest"]["created_at"]


@pytest.mark.parametrize("mime", ["audio/mpeg", "audio/flac", "audio/wav"])
def test_a_signed_audio(tmp_path, mime):
    found = checked(marking.mark(voice(mime), ORIGIN, mime), tmp_path)
    assert (found["outcome"], found["watermark"], found["type"]) == ("queve", "found", mime)


@pytest.mark.parametrize("mime", ["audio/ogg", "audio/aac"])
def test_an_audio_without_a_place_for_a_manifest_has_only_the_watermark(tmp_path, mime):
    found = checked(marking.mark(voice(mime), ORIGIN, mime), tmp_path)
    assert (found["outcome"], found["watermark"], found["manifest_supported"]) == ("none", "found", False)


def test_the_mark_of_the_music(tmp_path):
    assert checked(marking.mark(voice(seconds=6, rate=48000), ORIGIN, medium="music"), tmp_path)["watermark"] == "found"


def test_another_root_is_a_signer_that_is_not_known_even_with_the_name_of_queve(tmp_path, monkeypatch):
    data = sign_as(tmp_path / "other", png(), monkeypatch, organization="queve")
    found = checked(data, tmp_path)
    assert found["outcome"] == "unknown" and found["signer"]["organization"] == "queve"


def test_a_root_of_the_list_of_c2pa_is_a_known_signer(tmp_path, monkeypatch):
    data = sign_as(tmp_path / "other", png(), monkeypatch, organization="Una cámara")
    # A list of trust with that root; the process of the check reads it from its folder.
    lists = tmp_path / "trust"
    shutil.copytree(verify.TRUST, lists)
    (lists / verify.SIGNERS).write_bytes((tmp_path / "other" / "root.pem").read_bytes())
    monkeypatch.setattr(verify, "TRUST", lists)
    path = tmp_path / "file"
    path.write_bytes(data)
    assert verify.outcome_of(check.manifest_of(path, "image/png")) == "recognized"


def test_the_authorities_of_the_time_do_not_sign_contents(tmp_path, monkeypatch):
    data = sign_as(tmp_path / "other", png(), monkeypatch, organization="Un sello de tiempo")
    lists = tmp_path / "trust"
    shutil.copytree(verify.TRUST, lists)
    (lists / verify.TIMESTAMPS).write_bytes((tmp_path / "other" / "root.pem").read_bytes())
    monkeypatch.setattr(verify, "TRUST", lists)
    path = tmp_path / "file"
    path.write_bytes(data)
    assert verify.outcome_of(check.manifest_of(path, "image/png")) == "unknown"


def test_a_changed_content_says_nothing_of_its_manifest(tmp_path):
    data = bytearray(marking.mark(voice(), ORIGIN))
    at = data.index(b"data") + 2000
    data[at] ^= 1
    found = checked(bytes(data), tmp_path)
    assert found["outcome"] == "altered" and found["signer"] is None and found["manifest"] is None
    assert found["watermark"] == "found"


def test_without_a_manifest_and_without_a_mark(tmp_path):
    found = checked(png(), tmp_path)
    assert (found["outcome"], found["watermark"], found["signer"]) == ("none", "not_found", None)
    assert not found["remote_manifest"]


def test_only_the_watermark(tmp_path):
    found = checked(watermark.apply(png(), "image/png"), tmp_path)
    assert (found["outcome"], found["watermark"]) == ("none", "found")


def test_an_expired_certificate_is_neither_of_queve_nor_a_change(tmp_path, monkeypatch):
    data = sign_as(tmp_path / "short", png(), monkeypatch, leaf_days=3 / 86400)
    monkeypatch.setenv("CONTENT_SIGNING_ROOTS", b64((tmp_path / "short" / "root.pem").read_bytes()))
    time.sleep(4)
    assert checked(data, tmp_path)["outcome"] == "expired"
    broken = bytearray(data)
    broken[broken.rindex(b"IDAT") + 10] ^= 1
    path = tmp_path / "broken"
    path.write_bytes(broken)
    assert verify.outcome_of(check.manifest_of(path, "image/png")) == "altered"


def test_a_retired_certificate(tmp_path, signing, monkeypatch):
    data = marking.mark(png(), ORIGIN)
    leaf = certs.load_chain((signing / "chain.pem").read_bytes())[0]
    listed = [{"serial": f"{leaf.serial_number:X}", "retired_at": "2020-01-01T00:00:00Z", "reason": "clave perdida"}]
    monkeypatch.setenv("CONTENT_SIGNING_RETIRED", b64(json.dumps(listed).encode()))
    assert checked(data, tmp_path)["outcome"] == "retired"
    listed[0]["serial"] = "0A"
    monkeypatch.setenv("CONTENT_SIGNING_RETIRED", b64(json.dumps(listed).encode()))
    assert checked(data, tmp_path)["outcome"] == "queve"


def test_a_signature_before_the_retirement_counts_only_with_a_trusted_time(monkeypatch):
    monkeypatch.setenv("CONTENT_SIGNING_RETIRED", b64(json.dumps(
        [{"serial": "FF", "retired_at": "2027-03-01T00:00:00Z"}]).encode()))
    found = {"state": "Trusted", "list": "queve", "serial": "255"}
    assert verify.outcome_of(found) == "retired"
    assert verify.outcome_of({**found, "signed_at": "2027-02-01T00:00:00+00:00"}) == "queve"
    assert verify.outcome_of({**found, "signed_at": "2027-04-01T00:00:00+00:00"}) == "retired"


@pytest.mark.parametrize("listed", ["{}", "no", '[{"serial": "xyz", "retired_at": "2027-03-01T00:00:00Z"}]',
                                    '[{"serial": "FF", "retired_at": "marzo"}]', '[{"serial": "FF"}]'])
def test_a_list_of_the_retired_that_cannot_be_read_is_an_error(monkeypatch, listed):
    monkeypatch.setenv("CONTENT_SIGNING_RETIRED", b64(listed.encode()))
    with pytest.raises((ValueError, KeyError)):
        verify.retired()


@pytest.mark.skipif(shutil.which("openssl") is None, reason="without openssl")
def test_a_time_stamp_of_the_list_keeps_an_expired_signature(tmp_path, monkeypatch):
    """The authority of tests (tsa_double.py) answers with openssl ts; only in the list of the time stamps does it count."""
    authority = tsa_double.make(tmp_path / "tsa")
    with tsa_double.Server(("127.0.0.1", 0), authority) as listener:
        threading.Thread(target=listener.serve_forever, daemon=True).start()
        monkeypatch.setenv("CONTENT_SIGNING_TSA_URL", f"http://127.0.0.1:{listener.server_port}/")
        # Trusted by who signs, or it would leave the stamp out (stamps.py).
        monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", b64((authority / "root.pem").read_bytes()))
        data = sign_as(tmp_path / "short", png(), monkeypatch, leaf_days=5 / 86400)
        listener.shutdown()
    monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", "")
    monkeypatch.setenv("CONTENT_SIGNING_ROOTS", b64((tmp_path / "short" / "root.pem").read_bytes()))
    time.sleep(6)
    path = tmp_path / "file"
    path.write_bytes(data)
    unknown = check.manifest_of(path, "image/png")
    assert verify.outcome_of(unknown) == "expired" and unknown["signed_at"] is None
    lists = tmp_path / "trust"
    shutil.copytree(verify.TRUST, lists)
    (lists / verify.TIMESTAMPS).write_bytes((authority / "root.pem").read_bytes())
    monkeypatch.setattr(verify, "TRUST", lists)
    found = check.manifest_of(path, "image/png")
    assert verify.outcome_of(found) == "queve" and verify.answer("image/png", found, "found")["signer"]["signed_at"]


# -- What a hostile file cannot do ------------------------------------------------------------------------------------------

def test_a_remote_manifest_is_not_asked_for(tmp_path):
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", str(len(manifest)))
            self.end_headers()
            self.wfile.write(manifest)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as listener:
        threading.Thread(target=listener.serve_forever, daemon=True).start()
        builder = c2pa.Builder(marking.manifest(ORIGIN), context=marking._settings())
        builder.set_no_embed()
        builder.set_remote_url(f"http://127.0.0.1:{listener.server_port}/m.c2pa")
        out = io.BytesIO()
        manifest = builder.sign(marking.signer(), "image/png", io.BytesIO(png()), out)
        found = checked(out.getvalue(), tmp_path)
        assert (found["outcome"], found["remote_manifest"]) == ("none", True) and asked == []
        # c2pa-rs, left as it is, does ask for it: it is what the settings of the check prevent.
        assert c2pa.Reader("image/png", io.BytesIO(out.getvalue())).get_active_manifest() and asked
        listener.shutdown()


def test_nothing_of_the_network_is_on_in_the_settings_of_the_reader():
    settings = verify.reader_settings()
    assert settings["verify"]["remote_manifest_fetch"] is False and settings["verify"]["ocsp_fetch"] is False
    assert settings["core"]["allowed_network_hosts"] == []


def test_a_playlist_with_the_name_of_a_video_is_not_opened(tmp_path):
    secret = tmp_path / "secret.wav"
    secret.write_bytes(voice())
    playlist = f"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nfile://{secret}\n#EXT-X-ENDLIST\n".encode()
    concat = f"ffconcat version 1.0\nfile '{secret}'\n".encode()
    for data in (playlist, concat, b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"%PDF-1.7", b"GIF89a" + bytes(64), b"x"):
        assert refused(data, tmp_path) == "unsupported"
    # Not even with the first bytes of a video, or of an MP3: only the demuxer of its type opens it.
    assert refused(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00" + playlist, tmp_path) == "unreadable"
    assert refused(b"ID3\x03\x00\x00\x00\x00\x00\x00" + playlist, tmp_path) == "unreadable"


def test_ffmpeg_opens_only_the_file_and_only_with_its_demuxer(tmp_path, monkeypatch):
    import av

    playlist = tmp_path / "list.m3u8"
    segment = tmp_path / "part.aac"
    segment.write_bytes(voice("audio/aac"))
    playlist.write_text(f"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\n{segment}\n#EXT-X-ENDLIST\n")
    with av.open(str(playlist)) as opened:                  # ffmpeg, left as it is, reads the other file
        assert opened.format.name == "hls"
    for mime in (mime for mime, demuxer in verify.FORMATS.items() if demuxer):
        with pytest.raises(Refused):
            check.watermarked(playlist, mime)
    opened = []
    real = av.open
    monkeypatch.setattr(av, "open", lambda *a, **k: opened.append(k) or real(*a, **k))
    check._open(segment, "aac").close()
    assert opened[0]["options"]["protocol_whitelist"] == "none" and opened[0]["options"]["format_whitelist"] == "aac"
    with pytest.raises(OSError):
        opened[0]["io_open"]("http://example.org/x", 1, {})


def bomb(side: int) -> bytes:
    """A PNG of a few KB that says that it has side × side points, and has them."""
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")

    packer = zlib.compressobj(9)
    row = bytes(1 + side // 8)
    packed = b"".join(packer.compress(row * 1000) for _ in range(side // 1000)) + packer.flush()
    return (metadata.PNG_SIGNATURE + chunk(b"IHDR", side.to_bytes(4, "big") * 2 + bytes([1, 0, 0, 0, 0]))
            + chunk(b"IDAT", packed) + chunk(b"IEND", b""))


def test_a_decompression_bomb_is_refused_by_what_it_says_before_it_is_decoded(tmp_path):
    data = bomb(40_000)
    assert len(data) < 400_000
    started = time.monotonic()
    assert refused(data, tmp_path) == "too_large"
    assert time.monotonic() - started < 10


def test_the_top_of_the_points_of_an_image(tmp_path, monkeypatch):
    path = tmp_path / "image"
    path.write_bytes(png(64))
    monkeypatch.setattr(check, "MAX_IMAGE_PIXELS", 64 * 64)
    assert check.watermarked(path, "image/png") is False
    monkeypatch.setattr(check, "MAX_IMAGE_PIXELS", 64 * 64 - 1)
    with pytest.raises(Refused, match="too_large"):
        check.watermarked(path, "image/png")


def test_a_long_audio_is_refused_also_if_it_does_not_say_how_long_it_is(tmp_path, monkeypatch):
    path = tmp_path / "audio"
    monkeypatch.setattr(check, "MAX_DURATION", 5)
    path.write_bytes(voice("audio/wav", 6))
    with pytest.raises(Refused, match="too_long"):
        check.watermarked(path, "audio/wav")
    path.write_bytes(voice("audio/aac", 6))                 # an ADTS does not say it
    with pytest.raises(Refused, match="too_long"):
        check.watermarked(path, "audio/aac")
    # And if it lies: what counts is what is decoded.
    with check._open(path, "aac") as source, pytest.raises(Refused, match="too_long"):
        check._audio(source, source.streams.audio[0])
    path.write_bytes(voice("audio/wav", 4))
    assert check.watermarked(path, "audio/wav") is False


def test_in_a_long_audio_the_mark_is_looked_for_in_its_loudest_part(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "WINDOW", 2)
    rate = 24000
    quiet = np.zeros((3 * rate, 1), np.float32)
    loud = media.decode(watermark.apply(voice(seconds=4), "audio/wav"), "audio/wav")[0]
    path = tmp_path / "audio"
    path.write_bytes(media.encode(np.concatenate([quiet, loud, quiet]), rate, "audio/wav"))
    assert check.watermarked(path, "audio/wav")


def clip(tmp_path: Path, seconds: int, size: str = "320x240", suffix: str = ".mp4") -> bytes:
    out = tmp_path / f"clip{suffix}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=10:duration={seconds}",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out.read_bytes()


needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="without ffmpeg")


@needs_ffmpeg
def test_a_video_short_and_long(tmp_path):
    for seconds in (3, check.WHOLE_VIDEO + 10):
        plain = clip(tmp_path, seconds)
        assert checked(plain, tmp_path)["watermark"] == "not_found"
        found = checked(marking.mark(plain, Origin("Wan2.2 TI2V-5B")), tmp_path)
        assert (found["outcome"], found["watermark"], found["type"]) == ("queve", "found", "video/mp4")


@needs_ffmpeg
def test_the_tops_of_a_video(tmp_path, monkeypatch):
    path = tmp_path / "file"
    path.write_bytes(clip(tmp_path, 6))
    monkeypatch.setattr(check, "MAX_DURATION", 5)
    with pytest.raises(Refused, match="too_long"):
        check.watermarked(path, "video/mp4")
    monkeypatch.setattr(check, "MAX_DURATION", 600)
    monkeypatch.setattr(check, "MAX_FRAME_PIXELS", 320 * 240 - 1)
    with pytest.raises(Refused, match="too_large"):
        check.watermarked(path, "video/mp4")


def test_a_truncated_file_is_not_a_file_without_marks(tmp_path):
    whole = marking.mark(png(512), ORIGIN)
    assert refused(whole[:len(whole) - 400], tmp_path) == "unreadable"
    assert refused(whole[:200], tmp_path) == "unreadable"


def test_the_images_of_the_container_of_mp4_are_not_a_video():
    assert verify.type_of(b"\x00\x00\x00\x18ftypheic") is None and verify.type_of(b"\x00\x00\x00\x18ftypavif") is None
    assert verify.type_of(b"\x00\x00\x00\x18ftypisom") == "video/mp4"


def test_the_texts_of_a_manifest_are_short_and_have_no_strange_characters():
    assert verify.text("a\u202eb\x00c\nd\u200b") == "ab" + "c d"
    assert len(verify.text("x" * 5000)) == verify.MAX_TEXT
    assert verify.text({"a": 1}) == "" and verify.text(None) == "" and verify.text(True) == ""
    found = verify.answer("image/png", {"state": "Valid", "signer": ["x"], "generator": "q" * 999, "created_at": "<b>"}, "x")
    assert found["signer"]["name"] == "" and len(found["manifest"]["system"]) == verify.MAX_TEXT
    assert found["manifest"]["created_at"] is None and found["watermark"] == "not_checked"


# -- The process of each check -----------------------------------------------------------------------------------------------

def test_a_check_that_does_not_end_is_killed_with_what_it_started_and_says_what_it_had(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTENT_VERIFY_TEST_WAY", "stuck")
    monkeypatch.setenv("CONTENT_VERIFY_TEST_PID", str(tmp_path / "pid"))
    monkeypatch.setenv("CONTENT_VERIFY_SECONDS", "3")
    started = time.monotonic()
    found = checked(marking.mark(png(), ORIGIN), tmp_path)
    assert time.monotonic() - started < 8
    assert (found["outcome"], found["watermark"]) == ("queve", "not_checked")       # never «not_found»
    state = Path(f"/proc/{(tmp_path / 'pid').read_text()}/stat")
    for _ in range(50):
        try:
            if state.read_text().split()[2] == "Z":
                break
        except (FileNotFoundError, ProcessLookupError):     # reaped, before opening it or before reading it
            break
        time.sleep(0.1)
    else:
        pytest.fail("what the check started is still running")


def test_a_check_that_dies_did_not_check(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTENT_VERIFY_TEST_WAY", "dies")
    assert refused(png(), tmp_path) == "not_checked"


def test_without_its_tools_the_watermark_is_not_checked(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "check_module", lambda: ("queve_common.marking.verify.check",))
    data = marking.mark(png(), ORIGIN)
    monkeypatch.setenv("WATERMARK_DIR", str(tmp_path / "none"))
    found = checked(data, tmp_path)
    assert (found["outcome"], found["watermark"]) == ("queve", "not_checked")


def test_what_a_process_taken_by_a_file_writes_is_not_believed_whole(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTENT_VERIFY_TEST_WAY", "lies")
    found = checked(png(), tmp_path)
    assert (found["outcome"], found["watermark"], found["signer"]) == ("altered", "not_checked", None)


def test_the_check_gets_nothing_else_of_the_environment(tmp_path, monkeypatch):
    seen = {}
    real = subprocess.Popen

    def popen(*args, **kwargs):
        seen.update(kwargs["env"])
        return real(*args, **kwargs)

    monkeypatch.setenv("SOME_SECRET", "x")
    monkeypatch.setattr(server.subprocess, "Popen", popen)
    checked(png(), tmp_path)
    assert "SOME_SECRET" not in seen and not any("SIGNING_KEY" in name for name in seen)


# -- The service --------------------------------------------------------------------------------------------------------------

@pytest.fixture
def service():
    running = server.Server(("127.0.0.1", 0))
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield running
    running.shutdown()
    running.server_close()


def post(service, data: bytes, size: int | None = None) -> tuple[int, dict]:
    connection = http.client.HTTPConnection("127.0.0.1", service.server_port, timeout=60)
    connection.request("POST", "/verify", body=data, headers={"Content-Length": str(len(data) if size is None else size)})
    answer = connection.getresponse()
    return answer.status, json.loads(answer.read())


def left(tmp_path: Path) -> list:
    return list((tmp_path / "work").iterdir())


def test_the_service_answers_and_keeps_nothing(service, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    status, found = post(service, marking.mark(png(), ORIGIN))
    assert status == 200 and found["outcome"] == "queve"
    assert post(service, b"GIF89a") == (415, {"error": {"code": "unsupported"}})
    assert post(service, b"\x89PNG\r\n\x1a\nxxxxxxxx") == (422, {"error": {"code": "unreadable"}})
    time.sleep(0.2)
    assert left(tmp_path) == []
    # The log says the type and the result, nothing of the content.
    assert "queve watermark=found" in caplog.text and "z-image" not in caplog.text and "file" not in caplog.text


def test_a_file_that_is_too_large_is_refused_before_it_is_read(service, tmp_path, monkeypatch):
    monkeypatch.setenv("CONTENT_VERIFY_MAX_MB", "1")
    assert post(service, b"x" * 100, size=(1 << 20) + 1) == (413, {"error": {"code": "too_large"}})
    assert left(tmp_path) == []


def test_a_file_that_does_not_arrive_leaves_nothing(service, tmp_path):
    with socket.create_connection(("127.0.0.1", service.server_port)) as sock:
        sock.sendall(b"POST /verify HTTP/1.1\r\nHost: x\r\nContent-Length: 1000\r\n\r\nabc")
        time.sleep(0.3)
        assert len(left(tmp_path)) == 1
    for _ in range(50):
        if not left(tmp_path):
            return
        time.sleep(0.1)
    pytest.fail("the file is still there")


def test_with_everything_taken_it_says_so_at_once(service, monkeypatch):
    for _ in range(verify.simultaneous() * server.FILES):
        assert service.slots.files.acquire(blocking=False)
    assert post(service, png()) == (503, {"error": {"code": "saturated"}})
    service.slots.files.release()
    monkeypatch.setattr(server, "WAIT", 0.1)
    for _ in range(verify.simultaneous()):
        service.slots.checks.acquire()
    assert post(service, png()) == (503, {"error": {"code": "saturated"}})


def test_its_health_says_whether_it_has_its_tools(service, tmp_path, monkeypatch):
    def health():
        connection = http.client.HTTPConnection("127.0.0.1", service.server_port, timeout=10)
        connection.request("GET", "/health")
        return connection.getresponse().status

    assert health() == 200
    monkeypatch.setenv("WATERMARK_DIR", str(tmp_path / "none"))
    assert health() == 503


# -- The lists of trust --------------------------------------------------------------------------------------------------------

def test_the_lists_of_trust_are_those_of_their_source():
    said = verify.sources()
    assert said["commit"] in said["source"] and said["published_at"] and said["license"]
    for name in (verify.SIGNERS, verify.TIMESTAMPS):
        data = (verify.TRUST / name).read_bytes()
        assert said["files"][name]["sha256"] == hashlib.sha256(data).hexdigest()
        listed = verify.certificates(data.decode())
        assert len(listed) == said["files"][name]["certificates"] > 0
        for _, der in listed:
            x509.load_der_x509_certificate(der)


def test_the_fingerprint_is_that_of_openssl(signing):
    (pem, der), = verify.certificates(verify.roots())
    assert pem.encode().strip() == (signing / "root.pem").read_bytes().strip()
    assert verify.fingerprint(der).count(":") == 31
