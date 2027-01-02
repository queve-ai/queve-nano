"""The settings of the general services of media (docs/design/video-audio.md, 4; custom-services.md, 4.13.4):

- **its own**, the [[setting]] of its manifest (MEDIA_*), which the operation tunes in env/ and queve gives to its
  processes from the manifest (scripts/features.py compose): `number`, `yes` and `text`, read each time (the tests
  change them with monkeypatch.setenv);
- **those of the platform** that it shares with queve (`platform`): the size of an upload (FILE_MAX_MB, also of
  the documents), the voice by default and the pieces of a speech (also of the notebooks), the profiles of video (their
  prices, [[price]] expand = "JOBS_VIDEO_PROFILES", are of queve), the visible mark of a video (the page of a job of
  queve shows it) and the name of the service: those of Django in queve, and alone the same defaults.
"""

from __future__ import annotations

import os

from .sdk import service
from .texts import later


def text(name: str) -> str:
    return service.setting(name).strip()


def number(name: str) -> int:
    return int(text(name))


def yes(name: str) -> bool:
    return text(name).lower() in ("1", "true", "yes", "on")


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# Alone, without the settings of queve: the same defaults as portal/jobs/conf.py and portal/config/settings.py.
PLATFORM = {
    "FILE_MAX_BYTES": int(_env("FILE_MAX_MB", "2048")) * 1024 * 1024,
    "JOBS_SPEECH_PART_CHARACTERS": int(_env("JOBS_SPEECH_PART_CHARACTERS", "3000")),
    "JOBS_TTS_DEFAULT_VOICE": _env("JOBS_TTS_DEFAULT_VOICE", "ef_dora"),
    # The most characters of a voice in one call to its model, from the page; what is longer, the deferred job.
    "MEDIA_SPEECH_AT_ONCE": 5000,
    # What the page says of how long many images, or a long voice, may take, if the platform makes them when it has room.
    "MEDIA_WAITS": "",
    # The voices of the model of speech, with their names; none, if a platform does not say them.
    "JOBS_TTS_VOICES": [("ef_dora", later("Dora (female)")), ("em_alex", later("Álex (male)"))],
    # Who makes each thing, for the metadata of what is generated, by the name of its model for the services (tts, video-480p, music); empty,
    # the models of queve (kinds.MODELS).
    "MEDIA_MODELS": {},
    # The models of video and music of the core (the catalog of compute: their family, their name, what their engine
    # takes and what they admit), as config/settings.py gives them (JOBS_LONG_MODELS).
    "JOBS_LONG_MODELS": {
        "video-480p": {"family": "video", "label": later("480p (832 × 480), faster"),
                       "params": {"width": 832, "height": 480, "frames": 121, "fps": 24, "steps": 50},
                       "admits": {"max_prompt": 2000, "image_input": _env("VIDEO_IMAGE_INPUT", "false").lower()
                                  in ("1", "true", "yes", "on"), "max_image_mb": 10}},
        "video-720p": {"family": "video", "label": later("720p (1280 × 704), about three times slower"),
                       "params": {"width": 1280, "height": 704, "frames": 121, "fps": 24, "steps": 50},
                       "admits": {"max_prompt": 2000, "image_input": _env("VIDEO_IMAGE_INPUT", "false").lower()
                                  in ("1", "true", "yes", "on"), "max_image_mb": 10}},
        "music": {"family": "music", "label": later("Music (deferred only)"), "params": {},
                  "admits": {"max_prompt": 300, "max_lyrics": 3000, "min_seconds": 5, "max_seconds": 120}},
    },
    "JOBS_MEDIA_MARK": _env("JOBS_MEDIA_MARK", later("Made with AI")),
    "SERVICE_DISPLAY_NAME": _env("SERVICE_DISPLAY_NAME", later("AI service")),
}


def platform(name: str):
    from django.conf import settings

    return getattr(settings, name, PLATFORM[name])


def long_models(family: str) -> dict:
    """The models of the core of a family (video, music), by name, with what each one admits."""
    return {name: m for name, m in platform("JOBS_LONG_MODELS").items() if m["family"] == family}


def admits(model: str) -> dict:
    return (platform("JOBS_LONG_MODELS").get(model) or {}).get("admits") or {}
