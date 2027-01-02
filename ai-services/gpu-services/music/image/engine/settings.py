"""The settings of the engine of music, from the environment (compose.yaml and compose.classroom.yaml of the module):
those of every engine (queve_common.engines.EngineSettings) and its limits and options."""

from __future__ import annotations

import os
from dataclasses import dataclass

from queve_common.engines import EngineSettings


@dataclass
class Settings(EngineSettings):
    # The longest piece, checked before it reaches the model.
    max_seconds: int = 240

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            **cls.common(),
            max_seconds=int(e("ENGINE_MAX_SECONDS", "240")),
            # The options of the backends (docs/design/video-audio.md, 3.3).
            options={
                "fake_seconds": float(e("ENGINE_FAKE_SECONDS", "3")),
                "audiocpp_cli": e("AUDIOCPP_CLI", "/app/audiocpp_cli"),
                "heartmula_cfg_scale": float(e("HEARTMULA_CFG_SCALE", "1.5")),
                "heartmula_topk": int(e("HEARTMULA_TOPK", "50")),
                "heartmula_temperature": float(e("HEARTMULA_TEMPERATURE", "1.0")),
                "heartmula_instrumental_lyrics": e("HEARTMULA_INSTRUMENTAL_LYRICS", "[Intro]\n\n[Outro]"),
            },
        )
