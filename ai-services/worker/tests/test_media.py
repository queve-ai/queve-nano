"""Video and music: the review with the LLM and the merge with ffmpeg, the steps of media (services/media/executor), which
the conftest loads; here, and not in services/media/tests, because they run with ffmpeg and the tools of the marks of
the image of the executor (scripts/test.sh quick worker and unit). The parts of the engines (video.run, music.run) are the executors of their GPU services: gpu-services/video and gpu-services/music,
with their tests."""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executors import base as handlers
from executors.media import montage as media
from test_audio import tone_with_pauses
from conftest import SIGNING_ROOT, STAMPED
from queve_common import marking
from queve_common.executors import audio
from queve_common.marking import watermark



def ctx(tmp_path, params, input_path, slot, server, cancelled=lambda: False):
    return handlers.Context(part={"id": 9, "params": params}, input=input_path, slot=slot, work=tmp_path,
                            models=httpx.Client(transport=httpx.MockTransport(server)), cancelled=cancelled)


# -- Review --------------------------------------------------------------------------------------------

def llm(answers):
    seen = []

    def server(request):
        seen.append(json.loads(request.content))
        content = answers.pop(0)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
    return server, seen


def request_file(tmp_path, **request):
    path = tmp_path / "review.json"
    path.write_text(json.dumps({"kind": "video", "prompt": "un faro al atardecer", **request}))
    return path


def test_review_accepts_and_proposes_music(tmp_path):
    server, seen = llm(['```json\n{"permitido": true, "motivo": "", "musica": "ambient, piano, calm, instrumental"}\n```'])
    out, usage = media.review(ctx(tmp_path, {}, request_file(tmp_path, narration="Hola"),
                                  {"url": "http://llm/v1", "model": "llm-chat", "server": "llamacpp"}, server))
    assert json.loads(out.read_text()) == {"allowed": True, "reason": "", "music": "ambient, piano, calm, instrumental"}
    assert usage == {"input_tokens": 100, "output_tokens": 20}
    body = seen[0]
    assert body["model"] == "llm-chat" and "priority" not in body and body["temperature"] == 0
    assert "Narración: Hola" in body["messages"][1]["content"]


def test_review_rejects_with_a_reason_for_the_person(tmp_path):
    server, _ = llm(['{"permitido": false, "motivo": "Suplanta a una persona real.", "musica": ""}'])
    out, _ = media.review(ctx(tmp_path, {}, request_file(tmp_path), {"url": "http://llm/v1", "model": "m"}, server))
    assert json.loads(out.read_text())["allowed"] is False and "persona real" in json.loads(out.read_text())["reason"]


def test_review_asks_again_and_then_gives_up_as_retryable(tmp_path):
    server, seen = llm(["no sé", "tampoco"])
    with pytest.raises(RuntimeError):
        media.review(ctx(tmp_path, {}, request_file(tmp_path), {"url": "http://llm/v1", "model": "m",
                                                                  "server": "vllm"}, server))
    assert len(seen) == 2 and seen[0]["priority"] == 10


def test_review_in_a_lent_server_has_the_priority_that_queve_says_with_the_part(tmp_path):
    server, seen = llm(['{"permitido": true, "motivo": "", "musica": ""}'])
    asked = ctx(tmp_path, {}, request_file(tmp_path), {"url": "http://llm/v1", "model": "m", "server": "registered"}, server)
    asked.part["queue"] = {"body": {"priority": 900}}
    media.review(asked)
    assert seen[0]["priority"] == 900


# -- The merge -----------------------------------------------------------------------------------------

def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name:format=duration:"
                        "format_tags=comment", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout)


def clip(path: Path, seconds: float) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x192:rate=24",
                    "-t", str(seconds), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def bundle(tmp_path, narration: float | None, music: float | None) -> Path:
    path = tmp_path / "merge.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.write(clip(tmp_path / "v.mp4", 2), "video.mp4")
        if narration:
            tone_with_pauses(tmp_path / "n.wav", narration, 0)
            audio.to_flac(tmp_path / "n.wav", tmp_path / "n.flac")
            z.write(tmp_path / "n.flac", "narration.flac")
        if music:
            tone_with_pauses(tmp_path / "m.wav", music, 0)
            z.write(tmp_path / "m.wav", "music.wav")
    return path


def merge(tmp_path, narration, music, mark="Generado con IA"):
    work = tmp_path / "work"
    work.mkdir()
    params = {"mark": mark, "comment": "Generado con IA (queve)", "model": "Wan2.2 TI2V-5B"}
    out, usage = media.video_merge(ctx(work, params, bundle(tmp_path, narration, music), {},
                                       lambda r: httpx.Response(404)))
    with zipfile.ZipFile(out) as z:
        z.extractall(tmp_path / "result")
    return tmp_path / "result", usage


def test_narration_longer_than_the_clip_keeps_the_last_frame_and_ducks_the_music(tmp_path):
    result, usage = merge(tmp_path, narration=3, music=8)
    info = probe(result / "video.mp4")
    assert {s["codec_type"]: s["codec_name"] for s in info["streams"]} == {"video": "h264", "audio": "aac"}
    assert usage["seconds"] == pytest.approx(3.6, abs=0.15)
    assert float(info["format"]["duration"]) == pytest.approx(3.6, abs=0.2)
    assert info["format"]["tags"]["comment"] == "Generado con IA (queve)"
    assert (result / "poster.jpg").read_bytes()[:3] == b"\xff\xd8\xff"
    # The clip and its poster, with the signed manifest of what generated them (docs/design/content-marking.md).
    for name, mime in (("video.mp4", "video/mp4"), ("poster.jpg", "image/jpeg")):
        reading = marking.read((result / name).read_bytes(), mime, anchors=SIGNING_ROOT)
        assert reading.state == "Trusted" and reading.action["softwareAgent"]["name"] == "Wan2.2 TI2V-5B", name
        assert reading.watermarked and reading.stamped == STAMPED, name
    assert watermark.find((result / "video.mp4").read_bytes(), "video/mp4")


@pytest.fixture
def puts(monkeypatch):
    """How many times each tool of the watermark puts its mark (once per picture, that of the video)."""
    from queve_common.marking.watermark import tools

    counted = {}

    def counting(name, real):
        def call(*args):
            counted[name] = counted.get(name, 0) + 1
            return real(*args)
        return call

    for name in ("image_mark", "speech_mark", "music_mark"):
        monkeypatch.setattr(tools, name, counting(name, getattr(tools, name)))
    return counted


def test_what_comes_from_the_engines_with_its_watermark_is_not_watermarked_again(tmp_path, puts):
    """video.run, music.run and the marking proxy of the speech give theirs already: their pieces are mixed as they are,
    and the mark of the picture is still in the result."""
    source = bundle(tmp_path, 3, 8)
    pieces = tmp_path / "pieces"
    with zipfile.ZipFile(source) as z:
        z.extractall(pieces)
    with zipfile.ZipFile(source, "w") as z:
        for name, medium in (("video.mp4", None), ("narration.flac", None), ("music.wav", "music")):
            assert marking.mark_file(pieces / name, marking.Origin("m"), medium=medium)
            z.write(pieces / name, name)
    assert set(puts) == {"image_mark", "speech_mark", "music_mark"}
    puts.clear()
    work = tmp_path / "work"
    work.mkdir()
    out, _ = media.video_merge(ctx(work, {"mark": "Generado con IA", "model": "m"}, source, {},
                                   lambda r: httpx.Response(404)))
    assert not puts
    with zipfile.ZipFile(out) as z:
        for name, mime in (("video.mp4", "video/mp4"), ("poster.jpg", "image/jpeg")):
            assert marking.read(z.read(name), mime).watermarked
        assert watermark.find(z.read("video.mp4"), "video/mp4")


def test_with_the_watermark_off_the_montage_is_only_signed(tmp_path, puts, monkeypatch):
    monkeypatch.setenv("CONTENT_WATERMARK_ENABLED", "false")
    result, _ = merge(tmp_path, narration=None, music=None)
    reading = marking.read((result / "video.mp4").read_bytes(), "video/mp4", anchors=SIGNING_ROOT)
    assert reading.state == "Trusted" and not reading.watermarked and not puts


def test_a_silent_clip_has_no_audio(tmp_path):
    result, usage = merge(tmp_path, narration=None, music=None, mark="")
    info = probe(result / "video.mp4")
    assert [s["codec_type"] for s in info["streams"]] == ["video"] and usage["seconds"] == pytest.approx(2, abs=0.1)


def test_music_only_lasts_what_the_clip(tmp_path):
    result, usage = merge(tmp_path, narration=None, music=6)
    assert float(probe(result / "video.mp4")["format"]["duration"]) == pytest.approx(2, abs=0.15)


def test_music_merge(tmp_path):
    tone_with_pauses(tmp_path / "m.wav", 4, 0)
    work = tmp_path / "work"
    work.mkdir()
    out, usage = media.music_merge(ctx(work, {"format": "mp3", "comment": "Generado con IA (queve)"}, tmp_path / "m.wav",
                                       {}, lambda r: httpx.Response(404)))
    assert out.name == "music.mp3" and usage["seconds"] == pytest.approx(4, abs=0.1)
    assert probe(out)["format"]["tags"]["comment"] == "Generado con IA (queve)"
    assert marking.read(out.read_bytes(), "audio/mpeg", anchors=SIGNING_ROOT).state == "Trusted"
    assert watermark.find(out.read_bytes(), "audio/mpeg", "music")
