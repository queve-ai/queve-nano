"""What the engine of video is (queve_common.engines.server.Spec): its task, its backends and the check of its
requests, within its limits (docs/design/video-audio.md, 3.1)."""

from __future__ import annotations

import base64
import binascii
import secrets
from pathlib import Path

from queve_common.engines import Invalid, integer, text
from queve_common.engines.server import Spec

from .settings import Settings


def check(request: dict, s: Settings, work: Path) -> dict:
    """The request as the backend gets it, within the limits of this engine."""
    seed = integer(request, "seed", 0, 2**31 - 1, default=secrets.randbelow(2**31))
    width, height = integer(request, "width", 256, 2048), integer(request, "height", 256, 2048)
    if width % 32 or height % 32:
        raise Invalid("width and height must be multiples of 32")
    if width * height > s.max_pixels:
        raise Invalid(f"at most {s.max_pixels} pixels per frame")
    frames = integer(request, "frames", 5, s.max_frames)
    if (frames - 1) % 4:
        raise Invalid("frames must be 4n+1")
    checked = {"prompt": text(request, "prompt", s.max_prompt), "width": width, "height": height,
               "frames": frames, "fps": integer(request, "fps", 8, 30, default=24),
               "steps": integer(request, "steps", 1, s.max_steps, default=50), "seed": seed,
               "negative_prompt": text(request, "negative_prompt", s.max_prompt, required=False)}
    for name in ("guide_scale", "shift"):
        if request.get(name) is not None:
            try:
                checked[name] = min(max(float(request[name]), 0.0), 20.0)
            except (TypeError, ValueError) as e:
                raise Invalid(f"{name} must be a number") from e
    if request.get("image"):
        try:
            data = base64.b64decode(request["image"], validate=True)
        except (binascii.Error, ValueError) as e:
            raise Invalid("image must be base64") from e
        if len(data) > s.max_image_bytes:
            raise Invalid("the image is too large")
        if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
            raise Invalid("the image must be PNG or JPEG")
        path = work / "input-image"
        path.write_bytes(data)
        checked["image_path"] = str(path)
    return checked


# The backends (each loads one model in the child process and turns a checked request into a file): wan, Wan2.2
# TI2V-5B on a GPU; fake, ffmpeg without a model, in cpu and sim and in the tests.
SPEC = Spec(task="video", check=check, version="1",
            backends={"wan": "engine.backends.wan:WanVideo", "fake": "engine.backends.fake:FakeVideo"})
