"""The simulated backend of the cpu and sim environments: no model, no GPU. ffmpeg makes a test pattern of the
requested size and length, after a short wait with progress, so that the queue, the leases, the cancellation and the
merge can be tested.

Markers in the prompt for the tests: "[fail:nan]" (black video: a permanent failure), "[fail:oom]" (lack of memory:
retryable) and "[slow]" (ten times longer, to cancel it)."""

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
        raise EngineError("nan", "the model produced black frames (simulated)")
    if "[fail:oom]" in prompt:
        raise MemoryError("CUDA out of memory (simulated)")
    return seconds * 10 if "[slow]" in prompt else seconds


class FakeVideo:
    task = "video"

    def __init__(self, settings):
        self.seconds = float(settings.options.get("fake_seconds", 3))

    def generate(self, request: dict, out_dir: Path, progress) -> dict:
        wait(markers(request["prompt"], self.seconds), progress)
        w, h, frames, fps = request["width"], request["height"], request["frames"], request["fps"]
        out = out_dir / "video.mp4"
        ffmpeg(["-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate={fps}", "-frames:v", str(frames),
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out)])
        return {"file": out.name, "seconds": round(frames / fps, 3), "width": w, "height": h, "frames": frames,
                "seed": request["seed"]}
