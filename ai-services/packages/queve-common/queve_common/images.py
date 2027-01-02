"""The request of an image as its engine has to get it (docs/design/speech-and-images.md, 6): Z-Image-Turbo with
stable-diffusion.cpp in LocalAI, which takes from a request more than queve offers and says nothing of what it does not
understand.

    prepared(asked) -> the body of a request to images/generations, or NotValid (its 400, with label.refusal)

- Only the fields that queve offers go (FIELDS). The steps and the guidance are those of the definition of the model, a
  distilled one: 8 steps, without guidance, so that a negative prompt does nothing; LocalAI would take any from the request.
- The size: that of OpenAI, 1024x1024, without one (LocalAI: 512x512, also for a size that it cannot read); up to that many
  points in all, which is what was measured in the memory of its GPU.
- The prompt: with something in it (LocalAI answers 200 without images), up to MAX_PROMPT characters, and without «|», where
  LocalAI cuts it (the rest is its negative prompt).

Who asks an engine calls it: the marking proxy (marking/proxy.py), and the executor, since the engine of a node has no proxy
(worker/executors/calls). Doing it twice changes nothing. Standard library."""

from __future__ import annotations

import re

from .texts import texts_of
from .marking import label

t = texts_of(__file__)

FIELDS = ("model", "prompt", "n", "size", "response_format", "seed", "user", label.FIELD)
SIZE, SIDES, POINTS = "1024x1024", (64, 2048), 1024 * 1024
MAX_PROMPT = 2000


class NotValid(label.NotValid):
    """The request asks for an image that is not made: a 400 for who asked, with the field that is wrong."""

    def __init__(self, param: str, message: str):
        super().__init__(message)
        self.param = param


def _size(size) -> str:
    if size in (None, "", "auto"):
        return SIZE
    found = re.fullmatch(r"([0-9]{2,5})x([0-9]{2,5})", size) if isinstance(size, str) else None
    width, height = (int(found[1]), int(found[2])) if found else (0, 0)
    if min(width, height) < SIDES[0] or max(width, height) > SIDES[1] or width * height > POINTS:
        raise NotValid("size", t("«size» has to be <width>x<height>, with {0} to {1} points per side and no more points in all than "
                                 "{2} (for example, 1024x1024, 832x1216 or 512x512).", SIDES[0], SIDES[1], SIZE))
    return size


def prepared(asked: dict) -> dict:
    """The body for the engine; the same one if nothing changes in it."""
    prompt = asked.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise NotValid("prompt", t("«prompt» has to be a text that describes the image."))
    if len(prompt) > MAX_PROMPT:
        raise NotValid("prompt", t("«prompt» takes up to {0} characters, and this one has {1}.", MAX_PROMPT, len(prompt)))
    made = {k: v for k, v in asked.items() if k in FIELDS}
    made.update(prompt=prompt.replace("|", "/"), size=_size(asked.get("size")))
    return asked if made == asked else made
