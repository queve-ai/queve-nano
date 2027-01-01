"""The visible label of what queve generates (docs/design/content-marking.md, 2.6): «IA» in a corner of an image, and a
notice said at the start of a speech. Only when who generates asks for it, with a field of queve in the body of the
request, `visible_label: true` (images/generations, audio/speech): without it, nothing here runs. It is apart from the
marks of the law (the watermark and the manifest), which are always there and go after it, over the labelled content.

The marking proxies put it (proxy.py), before the engine sees the request; and, for an engine without a proxy (that of a
classroom), the executor that asks it (worker/executors/calls). The notice is said by the engine itself, as the start of
its text, so that it has the voice of the speech and comes out as it is said; it is not charged: queve counts the
characters that were asked for.

Standard library; Pillow, on the first image."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from ..texts import Texts

t = Texts(Path(__file__).resolve().parents[1])

FIELD = "visible_label"
# The routes that take it, without their prefix.
IMAGES, SPEECH = "images/generations", "audio/speech"
TEXT = "IA"
NOTICE = "Audio generado con inteligencia artificial."
# In English, for the voices of Kokoro in English, whose names begin with its letter (a: American, b: British).
NOTICE_ENGLISH = "This audio was generated with artificial intelligence."
ENGLISH_VOICES = ("af_", "am_", "bf_", "bm_")
# The label of an image: how high its letters are, of the shortest side; and at least, in points.
SIZE, LEAST = 0.05, 12


class NotValid(ValueError):
    """The request asks for the label in a way that it cannot have: a 400 for who asked."""

    param = FIELD               # the field that is wrong


def refusal(error: NotValid) -> dict:
    """The body of that 400, in the shape of OpenAI."""
    return {"error": {"message": str(error), "type": "invalid_request_error", "param": error.param,
                      "code": "invalid_request"}}


def taken(route: str, asked: dict) -> bool:
    """Whether a request wants the label, whose field goes out of its body: the engines do not know it. NotValid if its value
    is not a boolean, or if the images would come by their address, where there is nothing to draw on."""
    if FIELD not in asked:
        return False
    wanted = asked.pop(FIELD)
    if not isinstance(wanted, bool):
        raise NotValid(t("«{0}» has to be true or false.", FIELD))
    if wanted and route == IMAGES and asked.get("response_format") == "url":
        raise NotValid(t("«{0}» needs response_format b64_json.", FIELD))
    return wanted


def spoken(text: str, voice: str = "") -> str:
    """The text of a speech with its notice before it, in a paragraph of its own."""
    notice = NOTICE_ENGLISH if str(voice).startswith(ENGLISH_VOICES) else NOTICE
    return f"{notice}\n\n{text}"


def speech(asked: dict) -> dict:
    """The request of a speech with its notice; as it is if it says nothing (its engine answers why not)."""
    text = asked.get("input")
    if not isinstance(text, str) or not text.strip():
        return asked
    return {**asked, "input": spoken(text, asked.get("voice") or "")}


def image(data: bytes) -> bytes:
    """An image with «IA» in white on a dark box, in its lower right corner, in its same format."""
    from PIL import Image, ImageDraw, ImageFont

    source = Image.open(io.BytesIO(data))
    kind = source.format
    if kind not in ("PNG", "JPEG", "WEBP"):
        raise ValueError(f"an image in {kind} cannot be labelled")
    width, height = source.size
    letters = max(round(min(width, height) * SIZE), LEAST)
    font = ImageFont.load_default(letters)
    left, top, right, bottom = font.getbbox(TEXT)
    pad = max(letters // 3, 2)
    box_width, box_height = right - left + 2 * pad, bottom - top + 2 * pad
    x, y = width - box_width - pad, height - box_height - pad
    layer = Image.new("RGBA", source.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.rounded_rectangle((x, y, x + box_width, y + box_height), radius=pad, fill=(0, 0, 0, 190))
    draw.text((x + pad - left, y + pad - top), TEXT, font=font, fill=(255, 255, 255, 255))
    labelled = Image.alpha_composite(source.convert("RGBA"), layer)
    out = io.BytesIO()
    options = {"compress_level": 1} if kind == "PNG" else {"quality": 95}
    if source.info.get("icc_profile"):
        options["icc_profile"] = source.info["icc_profile"]
    (labelled if source.has_transparency_data and kind != "JPEG" else labelled.convert("RGB")).save(out, kind, **options)
    return out.getvalue()


def images(answer: bytes) -> bytes:
    """The JSON of OpenAI for images with the label in each one. ValueError if one of them does not come in base64: who asked
    for the label never gets an image without it."""
    body = json.loads(answer)
    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("the answer brings no image to label")
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("b64_json"), str):
            raise ValueError("an image that does not come in base64 cannot be labelled")
        item["b64_json"] = base64.b64encode(image(base64.b64decode(item["b64_json"]))).decode()
    return json.dumps(body).encode()
