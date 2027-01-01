"""content.mark: signs what a node without the key of the signature generated (docs/design/content-marking.md, 2.5). The
second leg of a part of the deferred mode: its input is the result that the node handed in, whose generator (batch.run,
call.model, video.run, music.run), model and kind of answer the portal says (portal/jobs/queue/marking.py); its output, the same
result with each image, audio or clip signed. Only an executor with the signer offers it, on the servers of queve.

What comes from the node is not trusted: every content is signed again, whatever marks it brings; what should be a
generated content and is not, or is one where nothing generated goes, is Permanent: the result is thrown away and the part
is generated again (portal/jobs/queue/part_life.py). Each content gets its watermark, if it does not have it, and its signature;
Opus, AAC and PCM, where no manifest fits, the watermark alone, and without it (CONTENT_WATERMARK_ENABLED) they go as they
are (2.3)."""

from __future__ import annotations

import base64
import binascii
import json

from ..base import Context, Permanent, handler
from .steps import SIGNED_MAX

# The audio of a line of a batch, by the format that its record says (steps.AUDIO_FORMATS).
AUDIO = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "opus": "audio/ogg", "aac": "audio/aac",
         "pcm": "audio/pcm"}
MEDIA = {"video.run": "video/mp4", "music.run": "audio/wav"}


class NotValid(Permanent):
    """What the node handed in is not what its part generates."""


def _sign(data: bytes, mime: str, origin, medium: str | None = None) -> bytes:
    from queve_common import marking

    if marking.markable(mime):
        if marking.mime_of(data) != marking.normal(mime):
            raise NotValid(f"what the node handed in is not {mime}")
    elif marking.normal(mime) in AUDIO.values():
        _plain(data)                    # nor one that could carry a manifest under the name of another
        if not marking.marks(mime):
            return data
    else:
        raise NotValid(f"what the node handed in is not {mime or 'of a known type'}")
    try:
        return marking.mark(data, origin, mime, again=True, medium=medium)
    except marking.NotReadable as e:
        raise NotValid(f"what the node handed in is not {mime}: {e}") from e


def _plain(data: bytes) -> bytes:
    """What goes without a mark: never an image, an audio or a clip that could carry one."""
    from queve_common import marking

    found = marking.mime_of(data)
    # The two bytes of the synchronism of an MP3 without ID3 may be anything (a PCM): they do not say that it is one.
    if found is not None and not (found == "audio/mpeg" and not data.startswith(b"ID3")):
        raise NotValid(f"the node handed in {found} as something else")
    return data


def _decode(text) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError, TypeError) as e:
        raise NotValid("the content that the node handed in is not base64") from e


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _sign_body(body, family: str, origin, ok: bool):
    """The JSON body of an answer with what it generated signed: the images of OpenAI (data[].b64_json), and the audio or
    the bytes that batch.run keeps in base64 (steps._answer_body). `ok`: an answer that went well, which of an image model
    has to bring its images."""
    from queve_common import marking

    images = 0
    if isinstance(body, dict):
        for item in body.get("data") if isinstance(body.get("data"), list) else []:
            if isinstance(item, dict) and "b64_json" in item:
                raw = _decode(item["b64_json"])
                item["b64_json"] = _encode(_sign(raw, marking.mime_of(raw) or "", origin))
                images += 1
            elif family == "image" and ok:
                raise NotValid("an image of the answer does not come in base64")
        audio = body.get("audio")
        if isinstance(audio, dict) and "data" in audio:
            raw, mime = _decode(audio["data"]), AUDIO.get(str(audio.get("format")))
            audio["data"] = _encode(_sign(raw, mime, origin) if mime else _plain(raw))
        elif isinstance(body.get("data"), str) and "content_type" in body:
            raw, mime = _decode(body["data"]), str(body["content_type"])
            if marking.marks(mime):
                body["data"] = _encode(_sign(raw, mime, origin))
                images += 1
            else:
                _plain(raw)
    if family == "image" and ok and not images:
        raise NotValid("the answer brings no image")
    return body


def _json(raw: bytes):
    try:
        return json.loads(raw)
    except ValueError as e:
        raise NotValid("the answer that the node handed in is not JSON") from e


def _batch(ctx: Context, family: str, origin, out) -> None:
    limit = 2 * min(int(ctx.params.get("max_response_bytes") or SIGNED_MAX), SIGNED_MAX)     # in base64, with its record
    with ctx.input.open("rb") as src, out.open("w", encoding="utf-8") as dst:
        while raw := src.readline(limit + 1):
            if len(raw) > limit:
                raise NotValid("a line of the result is larger than its limit")
            if not raw.strip():
                continue
            record = _json(raw)
            response = record.get("response") if isinstance(record, dict) else None
            if isinstance(response, dict):
                status = response.get("status_code")
                response["body"] = _sign_body(response.get("body"), family, origin,
                                              not record.get("error") and isinstance(status, int) and status < 400)
            dst.write(json.dumps(record, ensure_ascii=False) + "\n")


@handler("content.mark", marks=True)
def content_mark(ctx: Context):
    from queve_common import marking

    p, out = ctx.params, ctx.output()
    generator, family = p.get("generator"), p.get("family") or ""
    origin = marking.Origin(p.get("model") or "IA")
    if generator == "batch.run":
        _batch(ctx, family, origin, out)
        return out, {}
    if ctx.input.stat().st_size > SIGNED_MAX * (2 if family == "image" else 1):         # its images, in base64
        raise NotValid(f"what it generated is larger than what is signed ({SIGNED_MAX >> 20} MB)")
    data = ctx.input.read_bytes()
    if generator in MEDIA:
        out.write_bytes(_sign(data, MEDIA[generator], origin, "music" if generator == "music.run" else None))
        return out, {}
    said = p.get("response") or {}
    kind = marking.normal(str(said.get("content_type") or "")) or ""
    ok = int(said.get("status") or 200) < 400
    if marking.marks(kind):
        data = _sign(data, kind, origin)
    elif kind.endswith("json"):
        data = json.dumps(_sign_body(_json(data), family, origin, ok), ensure_ascii=False).encode()
    elif family == "image" and ok:
        raise NotValid(f"the answer of an image model is {kind or 'of no type'}")
    else:
        data = _plain(data)
    out.write_bytes(data)
    return out, {}
