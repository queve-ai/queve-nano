"""Audio with ffmpeg, for the executors whose image brings it (exec-media): extract the audio of any file, find its
silences and cut it in pieces of about a given length, cut at a silence when there is one near, and join pieces
(docs/design/custom-services.md, 2). The platform (speech.merge, worker/executors/audio) and media
(services/media/executor) use it."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

# How the final audio of a job is encoded, by its format.
CODECS = {"mp3": ["-c:a", "libmp3lame", "-q:a", "4"], "opus": ["-c:a", "libopus", "-b:a", "48k"],
          "wav": ["-c:a", "pcm_s16le"]}
SILENCE = re.compile(r"silence_(start|end): (-?[0-9.]+)")


class AudioError(Exception):
    pass


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *args], capture_output=True, text=True)


def to_flac(source: Path, target: Path) -> None:
    """Mono, 16 kHz FLAC: what Whisper uses, and about 10 MB per 10 minutes."""
    r = run(["-v", "error", "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac", str(target)])
    if r.returncode != 0 or not target.exists():
        raise AudioError("ffmpeg cannot read the audio of the file")


def duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError as e:
        raise AudioError("ffprobe cannot read the duration") from e


def silences(path: Path, noise_db: int = -30, min_seconds: float = 0.5) -> list[tuple[float, float]]:
    r = run(["-i", str(path), "-af", f"silencedetect=noise={noise_db}dB:d={min_seconds}", "-f", "null", "-"])
    found, start = [], None
    for kind, value in SILENCE.findall(r.stderr):
        if kind == "start":
            start = max(float(value), 0.0)
        elif start is not None:
            found.append((start, float(value)))
            start = None
    return found


def cut_points(total: float, quiet: list[tuple[float, float]], target: float, window: float = 60) -> list[float]:
    """Where to cut: near every `target` seconds, at the middle of the closest silence within
    ±window, or right at the target if there is none. No piece is longer than 1.25 × target."""
    window = min(window, target / 4)
    middles = [(a + b) / 2 for a, b in quiet]
    cuts, last = [], 0.0
    while total - last > target * 1.25:
        goal = last + target
        near = [m for m in middles if abs(m - goal) <= window and m > last + target / 2]
        cut = min(near, key=lambda m: abs(m - goal)) if near else goal
        cuts.append(round(cut, 3))
        last = cut
    return cuts


def cut(source: Path, start: float, end: float | None, target: Path) -> None:
    args = ["-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(source)]
    if end is not None:
        args += ["-t", f"{end - start:.3f}"]
    r = run([*args, "-c:a", "flac", str(target)])
    if r.returncode != 0:
        raise AudioError("ffmpeg cannot cut the audio")


def concat(pieces: list[Path], target: Path, codec_args: list[str]) -> None:
    """Join audio pieces in order, re-encoding to the target format."""
    listing = target.parent / "pieces.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces))
    r = run(["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), *codec_args, str(target)])
    if r.returncode != 0:
        raise AudioError("ffmpeg cannot join the audio")
