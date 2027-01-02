"""What every engine reads from its environment (the Compose file of its service): each service extends it with its
limits and the options of its backends."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def flag(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class EngineSettings:
    backend: str = "fake"
    api_key: str = ""
    port: int = 8000
    work_dir: Path = Path("/work")
    # Where the weights are (read only), from ENGINE_MODEL_<NAME>: each backend reads the paths it needs.
    models: dict = field(default_factory=dict)
    dtype: str = "float16"
    max_prompt: int = 4000
    # Finished results are kept this long if nobody deletes them.
    keep_seconds: int = 3600
    # Load the model when the engine starts, not with the first request.
    preload: bool = True
    # End the model process after each request: an engine that takes turns in its GPU with another one (the profile media
    # of the classrooms). With preload, it loads its model once at its start, to know that it can, and ends it too.
    unload: bool = False
    # The options of the backends (each service, its own).
    options: dict = field(default_factory=dict)

    @classmethod
    def common(cls) -> dict:
        """The fields of every engine, from the environment, for the from_env() of each service."""
        e = os.environ.get
        return dict(
            backend=e("ENGINE_BACKEND", "fake"),
            api_key=e("ENGINE_API_KEY", ""),
            port=int(e("ENGINE_PORT", "8000")),
            work_dir=Path(e("ENGINE_WORK_DIR", "/work")),
            models={k[len("ENGINE_MODEL_"):].lower(): v for k, v in os.environ.items() if k.startswith("ENGINE_MODEL_")},
            dtype=e("ENGINE_DTYPE", "float16"),
            keep_seconds=int(e("ENGINE_KEEP_SECONDS", "3600")),
            preload=flag("ENGINE_PRELOAD", True),
            unload=flag("ENGINE_UNLOAD", False),
        )
