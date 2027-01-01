"""The invisible watermark of what queve generates, the second layer of its marks (docs/design/content-marking.md, 3.2):
it stays when a content loses its metadata (encoded again, resized, cut), and it goes in before the manifest, which
signs the bytes already watermarked. Each medium with its tool, all of them on the CPU:

    image, video   TrustMark, variant P (a picture of each few frames in the video)
    speech         AudioSeal, its causal model: also in a stream, 13 ms of audio at a time
    music          audiowmark, a program apart

What it says is always the same, that queve generated the content: IDENTIFIER, in the bits that each tool has. Neither
the project, nor the person, nor the request.

    CONTENT_WATERMARK_ENABLED   false: only the metadata and the manifest; by default, true. With CONTENT_MARKING_ENABLED
                                false there is no watermark either
    WATERMARK_DIR               the folder of the tools (weights.py); by default, /opt/watermark, that of the images
    WATERMARK_TOOLS             those that this piece needs, which each image says: without one of them it cannot mark
    WATERMARK_THREADS           the threads of each inference; by default, 4 at most

As with the signature, nothing generated leaves without it: Unavailable without its tool (marking.ready), and an error if
it fails. This module is of the standard library; numpy, Pillow, PyAV and ONNX Runtime (the extra "watermark"), on first
use (media.py, tools.py).
"""

from __future__ import annotations

import os
from pathlib import Path

IDENTIFIER = "queve"
# The files of the tools in WATERMARK_DIR, by their name in WATERMARK_TOOLS; "-check", what finds the mark.
FILES = {"image": "trustmark-encoder-P.onnx", "image-check": "trustmark-decoder-P.onnx",
         "speech": "audioseal-generator.onnx", "speech-check": "audioseal-detector.onnx", "music": "audiowmark"}
IMAGES = ("image/png", "image/jpeg", "image/webp")
AUDIOS = ("audio/mpeg", "audio/flac", "audio/wav", "audio/ogg", "audio/aac", "audio/pcm")
# The rate of the speech of the engines, and that of a PCM, which does not say its own.
RATE = 24000


class Unavailable(RuntimeError):
    """The watermark is on and this process does not have its tools: what it generates cannot leave."""


class NotReadable(ValueError):
    """The content is not of its type: there is nothing to watermark in it."""


def _on(name: str) -> bool:
    return os.environ.get(name, "true").strip().lower() not in ("false", "0", "no", "off")


def enabled() -> bool:
    return _on("CONTENT_MARKING_ENABLED") and _on("CONTENT_WATERMARK_ENABLED")


def folder() -> Path:
    return Path(os.environ.get("WATERMARK_DIR", "").strip() or "/opt/watermark")


def path_of(tool: str) -> Path:
    path = folder() / FILES[tool]
    if not path.is_file():
        raise Unavailable(f"the watermark is on and its tool is not here ({path}: docs/design/content-marking.md, 3.2)")
    return path


def ready() -> bool:
    """Whether this process can watermark what it generates: the watermark off, or every tool that its image says."""
    named = os.environ.get("WATERMARK_TOOLS", "").split()
    return not enabled() or bool(named) and all((folder() / FILES[t]).is_file() for t in named)


def medium_of(mime: str) -> str | None:
    """What a type is watermarked as; an audio is a speech unless who generated it says that it is music."""
    return "image" if mime in IMAGES else "video" if mime == "video/mp4" else "speech" if mime in AUDIOS else None


def apply(data: bytes, mime: str, medium: str | None = None, rate: int = RATE, check: bool = False) -> bytes:
    """The content with its watermark, in its same format. `check`: as it is if it already has it (what may have been
    watermarked before: a second one on the first would only add noise)."""
    medium = medium or medium_of(mime)
    if medium is None or not enabled():
        return data
    from . import media

    if check and media.find(data, mime, medium, rate):
        return data
    return media.apply(data, mime, medium, rate)


def find(data: bytes, mime: str, medium: str | None = None, rate: int = RATE, anywhere: bool = False) -> bool:
    """Whether a content has the watermark of queve. `anywhere`: also in an audio cut at any point, slower."""
    from . import media

    return media.find(data, mime, medium or medium_of(mime), rate, anywhere)
