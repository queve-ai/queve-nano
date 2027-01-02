"""The settings of the engine of video, from the environment (compose.yaml and compose.classroom.yaml of the module):
those of every engine (queve_common.engines.EngineSettings) and its limits and options."""

from __future__ import annotations

import os
from dataclasses import dataclass

from queve_common.engines import EngineSettings, flag


@dataclass
class Settings(EngineSettings):
    # Limits of a request, checked before it reaches the model.
    max_pixels: int = 1280 * 704
    max_frames: int = 121
    max_steps: int = 60
    max_image_bytes: int = 15 * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            **cls.common(),
            max_pixels=int(e("ENGINE_MAX_PIXELS", str(1280 * 704))),
            max_frames=int(e("ENGINE_MAX_FRAMES", "121")),
            max_steps=int(e("ENGINE_MAX_STEPS", "60")),
            # The options of the backends (docs/design/video-audio.md, 3.3).
            options={
                "fake_seconds": float(e("ENGINE_FAKE_SECONDS", "3")),
                "wan_code": e("WAN_CODE_DIR", "/opt/wan"),
                "wan_offload_model": flag("WAN_OFFLOAD_MODEL", True),
                "wan_t5_cpu": flag("WAN_T5_CPU", False),
            },
        )
