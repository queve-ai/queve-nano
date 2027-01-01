"""A backend of the tests of queve_common.engines (test_engines.py): no model, a file of a few bytes after a short
wait with progress, loaded in the child process of the runner as "engine_backend:Echo". Markers in the text:
"[fail:nan]" (a permanent failure), "[fail:oom]" (lack of memory: retryable) and "[slow]" (long, to cancel it)."""

from __future__ import annotations

import time
from pathlib import Path

from queve_common.engines import EngineError


class Echo:
    task = "echo"

    def __init__(self, settings):
        self.seconds = float(settings.options.get("seconds", 0.2))

    def generate(self, request: dict, out_dir: Path, progress) -> dict:
        text = request["text"]
        if "[fail:nan]" in text:
            raise EngineError("nan", "nothing came out (simulated)")
        if "[fail:oom]" in text:
            raise MemoryError("CUDA out of memory (simulated)")
        seconds = self.seconds * (50 if "[slow]" in text else 1)
        for i in range(10):
            progress(i / 10)
            time.sleep(seconds / 10)
        out = out_dir / "echo.wav"
        out.write_bytes(text.upper().encode())
        return {"file": out.name, "seconds": seconds}


class Broken:
    task = "echo"

    def __init__(self, settings):
        raise RuntimeError("no weights here")


class Slow(Echo):
    """A model that takes a while to load (options["load_seconds"])."""

    def __init__(self, settings):
        time.sleep(float(settings.options.get("load_seconds", 1.5)))
        super().__init__(settings)
