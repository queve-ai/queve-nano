"""What this place can offer of images, voice, video and music, from its settings (env.example). The services ask it as those of queve, in the
settings of Django with the same names (settings.py):

    ADAPTER_BATCHES_URL       where the platform takes batches: video and music are only made there, and so are many images and long voices
    SERVICES_VOICES           the voices of its model of speech, <voice>=<its name>,…, the first one by default
    SERVICES_VIDEO_IMAGE      the models of video that can also start from an image, by their names in ADAPTER_MODELS: video-480p,…
    SERVICES_MODEL_OPTIONS    what the requests to a model carry besides, in JSON: {"<model>": {"num_frames": 81, "fps": 16}}
    SERVICES_MARKING          true: what is generated leaves with the marks that nobody sees, which the executors put (compose.yaml)"""

from __future__ import annotations

import fnmatch
import json
from collections.abc import Mapping
from typing import Any

from django.utils.functional import lazy
from queve_common.texts import language, texts_of

import adapter as adapters

t = texts_of(__file__)

# What no platform answers at once.
ONLY_IN_BATCHES = ("video-*", "music")
# What is asked at once though there are batches, and it takes seconds: the images of one request (the most that the page asks), and a voice
# of so many characters. Measured in a queve-nano (docs/design/platform-adapter.md, 11.2): 4 images, 16 s; 1000 characters, 28 s.
IMAGES_AT_ONCE, VOICE_AT_ONCE = 4, 1000
SIZES = {"video-720p": "1280x704"}


def options(environ: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    try:
        found = json.loads(environ.get("SERVICES_MODEL_OPTIONS", "").strip() or "{}")
    except ValueError:
        found = None
    if not isinstance(found, dict) or not all(isinstance(fields, dict) for fields in found.values()):
        raise adapters.Misconfigured('SERVICES_MODEL_OPTIONS: a JSON, {"<model>": {"<field>": <value>}}')
    return found


def nowhere(environ: Mapping[str, str], models: Mapping[str, str]) -> set[str]:
    """The names of ADAPTER_MODELS that nobody makes here: those that go in batches, without an address for them."""
    if in_batches(environ):
        return set()
    return {name for name in models for pattern in ONLY_IN_BATCHES if fnmatch.fnmatchcase(name, pattern)}


def waits(environ: Mapping[str, str], uses: list[str]) -> bool:
    """Whether something that needs those models always waits for a batch of the platform."""
    return in_batches(environ) and any(use.removeprefix("model:") in ONLY_IN_BATCHES for use in uses)


def in_batches(environ: Mapping[str, str]) -> bool:
    return bool(environ.get("ADAPTER_BATCHES_URL", "").strip())


def at_once(path: str, body: Mapping[str, Any]) -> bool:
    """Whether a request of images or of voice is asked to its model at once, though there are batches."""
    if path == "images/generations":
        return isinstance(n := body.get("n") or 1, int) and n <= IMAGES_AT_ONCE
    return len(str(body.get("input") or "")) <= VOICE_AT_ONCE


def models(environ: Mapping[str, str]) -> dict[str, str]:
    """The model of each use that somebody makes here; none, if they are not well written (adapter.load says it)."""
    try:
        found = adapters.models_of(environ)
    except adapters.Misconfigured:
        return {}
    return {name: model for name, model in found.items() if name not in nowhere(environ, found)}


def _size(width: str, height: str, seconds: str) -> str:
    return t("{0} × {1}, {2} seconds", width, height, seconds.replace(".", ",") if language() == "es" else seconds)


def long_models(environ: Mapping[str, str]) -> dict[str, dict]:
    """The models of video and music, as JOBS_LONG_MODELS of queve: what each one makes and admits."""
    from_an_image = {name.strip() for name in environ.get("SERVICES_VIDEO_IMAGE", "").split(",")}
    found: dict[str, dict] = {}
    for name, model in models(environ).items():
        said = options(environ).get(model, {})
        if name.startswith("video-"):
            width, _, height = str(said.get("size") or SIZES.get(name, "832x480")).partition("x")
            frames, fps = int(said.get("num_frames") or 121), int(said.get("fps") or 24)
            seconds = f"{frames / fps:.1f}".rstrip("0").rstrip(".")
            found[name] = {"family": "video", "label": lazy(_size, str)(width, height, seconds),
                           "params": {"width": int(width), "height": int(height), "frames": frames, "fps": fps},
                           "admits": {"max_prompt": 2000, "image_input": name in from_an_image, "max_image_mb": 10}}
        elif name == "music":
            found[name] = {"family": "music", "label": lazy(lambda: t("Music"), str)(), "params": {},
                           "admits": {"max_prompt": 300, "max_lyrics": 3000, "min_seconds": 5, "max_seconds": 120}}
    return found


def voices(environ: Mapping[str, str]) -> list[tuple[str, str]]:
    if not environ.get("SERVICES_VOICES", "").strip():
        return []
    return list(adapters._pairs(environ, "SERVICES_VOICES").items())
