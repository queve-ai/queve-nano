"""The watermarks with their real tools (TrustMark, AudioSeal and audiowmark; docs/design/content-marking.md, 3.2), which
the images of the executors have, on contents made here: that the mark is found after what happens to what is published
(encoded again, resized, cut), that it is not found without it and that it is hardly noticed. In the layer unit always
(this image has them), and in quick on a machine with them (scripts/watermark.sh install); the rest of the tests, with
their doubles."""

import importlib
import io
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from queve_common import marking
from queve_common.marking import watermark
from queve_common.marking.testing import use_test_watermark
from queve_common.marking.watermark import media, tools

TOOLS = next((f for f in (Path("/opt/watermark"), Path.home() / ".cache" / "queve" / "watermark")
              if all((f / name).is_file() for name in watermark.FILES.values())), None)
pytestmark = pytest.mark.skipif(TOOLS is None, reason="without the tools of the watermark (scripts/watermark.sh install)")
RANDOM = np.random.default_rng(3)


@pytest.fixture(scope="module", autouse=True)
def real(tmp_path_factory):
    """The real tools in place of the doubles of conftest.py, which come back at the end."""
    os.environ["WATERMARK_DIR"] = str(TOOLS)
    importlib.reload(tools)
    yield
    use_test_watermark(tmp_path_factory.mktemp("doubles"))


@pytest.fixture(scope="module")
def picture() -> bytes:
    y, x = np.mgrid[0:768, 0:1024] / 768
    pixels = np.stack([120 + 80 * np.sin(6 * x + 3 * y), 110 + 70 * np.cos(5 * y), 90 + 60 * x * y], -1)
    pixels[(x - .45) ** 2 + (y - .4) ** 2 < .04] = (200, 80, 40)
    pixels[(abs(x - .9) < .12) & (abs(y - .65) < .2)] = (40, 70, 120)
    out = io.BytesIO()
    Image.fromarray(np.clip(pixels + RANDOM.normal(0, 3, pixels.shape), 0, 255).astype(np.uint8)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture(scope="module")
def voice() -> bytes:
    """Something like a voice: a tone that moves, with its formants and its syllables."""
    t = np.arange(8 * 24000) / 24000
    turns = 2 * np.pi * np.cumsum(130 + 25 * np.sin(2 * np.pi * 1.3 * t) + 10 * np.sin(2 * np.pi * 4.7 * t)) / 24000
    said = sum(np.sin(k * turns) * np.exp(-((k * 130 - f) / 250) ** 2) * g
               for k in range(1, 30) for f, g in ((600, 1), (1500, .5), (2600, .25)))
    said = .12 * said * np.clip(np.sin(2 * np.pi * 2.2 * t) + .4, 0, 1) + RANDOM.normal(0, .001, len(t))
    return media.encode(said[:, None].astype(np.float32), 24000, "audio/wav")


@pytest.fixture(scope="module")
def music() -> bytes:
    t = np.arange(15 * 48000) / 48000
    played = .3 * RANDOM.normal(0, 1, len(t)) * np.exp(-20 * (t % .5))
    for i, note in enumerate(RANDOM.integers(0, 12, 56)):
        at = t[:48000]
        played[i * 12000:i * 12000 + 48000] += np.exp(-4 * at) * sum(
            np.sin(2 * np.pi * 220 * 2 ** (note / 12) * k * at) / k for k in range(1, 9))
    return media.encode((np.stack([played, np.roll(played, 40)], -1) * .15).astype(np.float32), 48000, "audio/wav")


def ffmpeg(data: bytes, folder: Path, suffix: str, *args: str) -> bytes:
    (folder / "in").write_bytes(data)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(folder / "in"), *args, str(folder / f"out{suffix}")], check=True)
    return (folder / f"out{suffix}").read_bytes()


def distance(a: np.ndarray, b: np.ndarray, top: float) -> float:
    """In dB: PSNR if `top` is the largest value, or the SNR of an audio if it is its level."""
    return 10 * np.log10(top ** 2 / ((a.astype(float) - b) ** 2).mean())


def test_an_image(picture):
    marked = marking.mark(picture, marking.Origin("m"))
    before, after = (Image.open(io.BytesIO(d)).convert("RGB") for d in (picture, marked))
    assert distance(np.asarray(before), np.asarray(after), 255) > 45
    assert not watermark.find(picture, "image/png")
    w, h = after.size
    for name, image, quality in (("JPEG 75", after, 75), ("JPEG 50", after, 50), ("half", after.resize((w // 2, h // 2)), 90),
                                 ("cut", after.crop((60, 40, w - 60, h - 40)), 75)):
        out = io.BytesIO()
        image.save(out, "JPEG", quality=quality)
        assert watermark.find(out.getvalue(), "image/jpeg"), name


def test_the_mark_of_the_images_says_queve_to_any_reader_of_trustmark():
    """The packet of TrustMark with its code, checked here with the arithmetic of BCH: the remainder of the 40 bits by the
    generator of its polynomial (137, 8 errors) is the 56 that follow them."""
    bits = "".join(str(int(b)) for b in tools.IMAGE_BITS)
    assert int(bits[:40], 2).to_bytes(5, "big") == b"queve" and bits[96:] == "0000"
    field, value = [0] * 127, 1
    for i in range(127):
        field[i] = value
        value = value << 1 ^ (137 if value & 64 else 0)
    # A word of the code is zero in the first 16 powers of the root of the field.
    word = bits[:96]
    for power in range(1, 17):
        total = 0
        for i, bit in enumerate(reversed(word)):
            total ^= field[i * power % 127] if bit == "1" else 0
        assert total == 0, power


def test_a_clip(picture, tmp_path):
    (tmp_path / "picture.png").write_bytes(picture)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "picture.png"), "-vf",
                    "zoompan=z='1+0.004*on':d=36:s=832x480:fps=24", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                    str(tmp_path / "clip.mp4")], check=True)
    clip = (tmp_path / "clip.mp4").read_bytes()
    marked = marking.mark(clip, marking.Origin("m"))
    assert not watermark.find(clip, "video/mp4")
    for args in (["-crf", "28"], ["-crf", "30", "-vf", "scale=640:-2"], ["-crf", "28", "-vf", "crop=iw-64:ih-48"],
                 ["-crf", "23", "-ss", "0.5"]):
        assert watermark.find(ffmpeg(marked, tmp_path, ".mp4", "-pix_fmt", "yuv420p", *args), "video/mp4"), args
    # The poster of a montage: a frame of the clip encoded again (video.merge).
    mixed = ffmpeg(marked, tmp_path, ".mp4", "-pix_fmt", "yuv420p", "-crf", "20")
    assert watermark.find(ffmpeg(mixed, tmp_path, ".jpg", "-ss", "1", "-frames:v", "1", "-q:v", "3"), "image/jpeg")


def test_a_speech(voice, tmp_path):
    marked = watermark.apply(voice, "audio/wav")
    before, after = (media.decode(d, "audio/wav")[0] for d in (voice, marked))
    assert distance(before, after, float(np.sqrt((before ** 2).mean()))) > 15
    assert not watermark.find(voice, "audio/wav", anywhere=True)
    for suffix, mime, args in ((".mp3", "audio/mpeg", ["-b:a", "64k"]), (".ogg", "audio/ogg", ["-c:a", "libopus", "-b:a", "24k"]),
                               (".aac", "audio/aac", ["-b:a", "64k"]), (".wav", "audio/wav", ["-ar", "16000"]),
                               (".mp3", "audio/mpeg", ["-ss", "2.3457", "-t", "4", "-b:a", "64k"])):
        assert watermark.find(ffmpeg(marked, tmp_path, suffix, *args), mime, anywhere=True), args


def test_a_speech_in_pieces_is_as_whole(voice):
    samples = media.decode(voice, "audio/wav")[0][:, 0]
    whole = samples + media.speech_mark(samples[:, None], 24000)[:, 0]
    speech = media.Speech()
    pieces = [speech.feed(samples[at:at + 1000]) for at in range(0, len(samples), 1000)] + [speech.close()]
    assert np.abs(np.concatenate(pieces) - whole).max() < 1e-3


def test_a_piece_of_music(music, tmp_path):
    marked = watermark.apply(music, "audio/wav", "music")
    before, after = (media.decode(d, "audio/wav")[0] for d in (music, marked))
    assert distance(before, after, float(np.sqrt((before ** 2).mean()))) > 25
    assert not watermark.find(music, "audio/wav", "music")
    for suffix, mime, args in ((".mp3", "audio/mpeg", ["-b:a", "128k"]), (".ogg", "audio/ogg", ["-c:a", "libopus", "-b:a", "96k"]),
                               (".mp3", "audio/mpeg", ["-ss", "3.21", "-b:a", "128k"])):
        assert watermark.find(ffmpeg(marked, tmp_path, suffix, *args), mime, "music"), args


def test_what_the_steps_give_has_it_and_only_once(voice, tmp_path, monkeypatch):
    """The speech as the marking proxy gives it, joined in an MP3: the mark is recognised, not put again."""
    piece = tmp_path / "piece.flac"
    piece.write_bytes(marking.mark(media.encode(*media.decode(voice, "audio/wav"), "audio/flac"), marking.Origin("m")))
    before = piece.read_bytes()
    assert marking.watermark_file(piece) and piece.read_bytes() == before


def test_the_public_validator_finds_it_in_each_type(picture, voice, music, tmp_path):
    """verify/check.py (docs/design/content-marking.md, 6), which reads each file its own way, within its limits: what is
    published of what queve generates, and not what it did not."""
    from queve_common.marking.verify import check, type_of

    def found(data: bytes) -> bool:
        path = tmp_path / "file"
        path.write_bytes(data)
        return check.watermarked(path, type_of(data))

    marked = {"picture": watermark.apply(picture, "image/png"), "voice": watermark.apply(voice, "audio/wav"),
              "music": watermark.apply(music, "audio/wav", "music")}
    for name, plain in (("picture", picture), ("voice", voice), ("music", music)):
        assert found(marked[name]) and not found(plain), name
    for name, suffix, args in (("voice", ".m4a", ["-b:a", "64k"]), ("voice", ".aac", ["-b:a", "64k"]),
                               ("voice", ".mp3", ["-ss", "1.2345", "-b:a", "64k"]), ("voice", ".flac", []),
                               ("music", ".ogg", ["-c:a", "libopus", "-b:a", "96k"]), ("music", ".mp3", ["-b:a", "128k"])):
        assert found(ffmpeg(marked[name], tmp_path, suffix, *args)), (name, suffix, args)
    # A long audio: its loudest minute.
    samples, rate = media.decode(marked["voice"], "audio/wav")
    assert found(media.encode(np.concatenate([np.zeros((70 * rate, 1), np.float32), samples]), rate, "audio/wav"))


def test_the_public_validator_finds_it_in_an_image_that_was_cropped(picture, tmp_path):
    from queve_common.marking.verify import check

    y, x = np.mgrid[0:1024, 0:1024] / 1024
    pixels = np.stack([120 + 80 * np.sin(6 * x + 3 * y), 110 + 70 * np.cos(5 * y), 90 + 60 * x * y], -1)
    out = io.BytesIO()
    Image.fromarray(np.clip(pixels + RANDOM.normal(0, 3, pixels.shape), 0, 255).astype(np.uint8)).save(out, "PNG")
    whole = Image.open(io.BytesIO(watermark.apply(out.getvalue(), "image/png")))
    side = int(1024 * .7)
    for left in (0, 100, 1024 - side):
        cut = io.BytesIO()
        whole.crop((left, left, left + side, left + side)).save(cut, "JPEG", quality=80)
        (tmp_path / "cut").write_bytes(cut.getvalue())
        assert not watermark.find(cut.getvalue(), "image/jpeg"), left       # as step 2 looks for it
        assert check.watermarked(tmp_path / "cut", "image/jpeg"), left
