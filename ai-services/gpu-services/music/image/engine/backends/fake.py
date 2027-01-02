"""The simulated backend of the cpu and sim environments: no model, no GPU. ffmpeg makes a few tones of the requested
length, after a short wait with progress, so that the queue, the leases, the cancellation and the merge can be
tested.

Markers in the tags or the lyrics for the tests: "[fail:nan]" (silence: a permanent failure), "[fail:oom]" (lack of
memory: retryable) and "[slow]" (ten times longer, to cancel it)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from queve_common.engines import EngineError


def wait(seconds: float, progress) -> None:
    steps = 10
    for i in range(steps):
        progress(i / steps)
        time.sleep(seconds / steps)
    progress(1.0)


def ffmpeg(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-300:]}")


def markers(prompt: str, seconds: float) -> float:
    if "[fail:nan]" in prompt:
        raise EngineError("nan", "the model produced silence (simulated)")
    if "[fail:oom]" in prompt:
        raise MemoryError("CUDA out of memory (simulated)")
    return seconds * 10 if "[slow]" in prompt else seconds


class FakeMusic:
    task = "music"

    def __init__(self, settings):
        self.seconds = float(settings.options.get("fake_seconds", 3))

    def generate(self, request: dict, out_dir: Path, progress) -> dict:
        wait(markers(request["tags"] + request.get("lyrics", ""), self.seconds), progress)
        seconds = request["seconds"]
        out = out_dir / "music.wav"
        ffmpeg(["-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}:sample_rate=48000",
                "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}:sample_rate=48000",
                "-filter_complex", "[0][1]amix=inputs=2,volume=0.5,aformat=channel_layouts=stereo",
                "-c:a", "pcm_s16le", str(out)])
        return {"file": out.name, "seconds": float(seconds), "seed": request["seed"]}
