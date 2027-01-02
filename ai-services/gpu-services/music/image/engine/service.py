"""What the engine of music is (queve_common.engines.server.Spec): its task, its backends and the check of its
requests, within its limits (docs/design/video-audio.md, 3.1)."""

from __future__ import annotations

import secrets
from pathlib import Path

from queve_common.engines import integer, text
from queve_common.engines.server import Spec

from .settings import Settings


def check(request: dict, s: Settings, work: Path) -> dict:
    """The request as the backend gets it, within the limits of this engine."""
    return {"tags": text(request, "tags", 1000), "lyrics": text(request, "lyrics", s.max_prompt, required=False),
            "seconds": integer(request, "seconds", 1, s.max_seconds),
            "seed": integer(request, "seed", 0, 2**31 - 1, default=secrets.randbelow(2**31))}


# The backends (each loads one model in the child process and turns a checked request into a file): audiocpp,
# HeartMuLa on a GPU with audio.cpp; fake, ffmpeg without a model, in cpu and sim and in the tests.
SPEC = Spec(task="music", check=check, version="1",
            backends={"audiocpp": "engine.backends.audiocpp:AudioCppMusic", "fake": "engine.backends.fake:FakeMusic"})
