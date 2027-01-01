"""Cutting the audio of transcriptions (ffmpeg in the image): transcription.split, of services/media/executor, and the
audio of queve_common.executors."""

import json
import math
import struct
import sys
import wave
import zipfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from executors.media import steps as handlers
from queve_common.executors import audio


def tone_with_pauses(path: Path, seconds: int, pause_every: int) -> None:
    """A 440 Hz tone with 1-second silences every `pause_every` seconds, 16 kHz mono WAV."""
    rate = 16000
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(seconds * rate):
            t = i / rate
            silent = pause_every and (t % pause_every) >= pause_every - 1
            value = 0 if silent else int(8000 * math.sin(2 * math.pi * 440 * t))
            frames += struct.pack("<h", value)
        w.writeframes(bytes(frames))


def test_cut_points_prefer_silences():
    quiet = [(58.0, 59.0), (118.5, 119.5), (190, 191)]
    cuts = audio.cut_points(200, quiet, target=60, window=10)
    assert cuts[0] == 58.5 and cuts[1] == 119.0
    assert audio.cut_points(70, quiet, target=60) == []          # last piece up to 1.25 × target


def test_short_pieces_never_pass_the_window_of_the_engine():
    """The vLLM of a queve-nano cuts by itself every 30 s, wherever it is, and loses the words there: with pieces of 24 s, none is longer."""
    quiet = [(8, 9), (33, 34), (50, 50.4), (70, 71), (110, 111)]
    cuts = audio.cut_points(150, quiet, target=24)
    pieces = [b - a for a, b in zip([0, *cuts], [*cuts, 150])]
    assert max(pieces) <= 30 and 50.2 in cuts and 70.5 in cuts, pieces


def test_split_cuts_at_silences(tmp_path):
    src = tmp_path / "in.wav"
    tone_with_pauses(src, 50, pause_every=12)
    ctx = handlers.Context(part={"id": 1, "params": {"part_seconds": 10}}, input=src, slot={}, work=tmp_path,
                           models=httpx.Client())
    out, usage = handlers.transcription_split(ctx)
    with zipfile.ZipFile(out) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert abs(manifest["duration"] - 50) < 0.1 and abs(usage["seconds"] - 50) < 0.1
        offsets = [c["offset"] for c in manifest["chunks"]]
        assert offsets[0] == 0 and len(offsets) >= 4
        # Cuts in the middle of the pauses (11.5, 23.5, 35.5…), not at the exact 10-second marks.
        assert any(abs(o - 11.5) < 0.6 for o in offsets), offsets
        assert abs(sum(c["duration"] for c in manifest["chunks"]) - 50) < 0.2
        for c in manifest["chunks"]:
            assert z.getinfo(c["file"]).file_size > 0


def test_split_rejects_a_file_without_audio(tmp_path):
    src = tmp_path / "in.txt"
    src.write_text("no audio")
    ctx = handlers.Context(part={"id": 1, "params": {}}, input=src, slot={}, work=tmp_path, models=httpx.Client())
    try:
        handlers.transcription_split(ctx)
    except handlers.Permanent:
        pass
    else:
        raise AssertionError("expected Permanent")
