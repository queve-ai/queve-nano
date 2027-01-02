"""transcription.run and speech.run: a piece of audio transcribed, or a piece of text said, by the server of the slot
(Speaches, its routes of OpenAI: api.yaml), or by the admission queue of its model in the door when the part brings
it (ctx.model_url, ctx.queue_headers; docs/design/custom-services.md, 4.10)."""

from __future__ import annotations

from queve_common import figures
from queve_common.executors import Context, Permanent, handler, provider_model
from queve_common.marking import label


# Transcription (services/media/kinds.py, Transcription): a piece of up to part_seconds, cut in its silences by
# transcription.split; the text with its segments, which the job joins with the offset of each piece.

@handler("transcription.run")
def transcription_run(ctx: Context):
    data = {"model": ctx.model(provider_model(ctx.slot.get("model", ""))), "response_format": "verbose_json",
            "timestamp_granularities[]": "segment"}
    if ctx.params.get("language"):
        data["language"] = ctx.params["language"]
    with ctx.input.open("rb") as f:
        r = ctx.models.post(f"{ctx.model_url}/audio/transcriptions", data=data, headers=ctx.queue_headers,
                            files={"file": ("audio.flac", f, "audio/flac")})
    if r.status_code in (400, 415, 422):
        raise Permanent(f"the transcription server rejected the audio: {r.status_code}")
    r.raise_for_status()
    out = ctx.output()
    out.write_bytes(r.content)
    return out, {"seconds": float(ctx.params.get("duration", 0))}


# Speech (services/media/kinds.py, Speech): a group of paragraphs, in FLAC, which speech.merge joins in the format of
# the job. The first one, with the notice of the visible label before its text if the job asked for it (the parameter
# visible_label; docs/design/content-marking.md, 2.6), which is not charged; and its figures as the engine has to read them
# (queve_common.figures), since that of a node has no marking proxy to do it. What is charged is the text as it was written.

@handler("speech.run")
def speech_run(ctx: Context):
    text, voice = ctx.input.read_text(encoding="utf-8"), ctx.params.get("voice", "")
    said = figures.for_voice(text, voice)
    r = ctx.models.post(f"{ctx.model_url}/audio/speech", headers=ctx.queue_headers,
                        json={"model": ctx.model(provider_model(ctx.slot.get("model", ""))),
                              "input": label.spoken(said, voice) if ctx.params.get(label.FIELD) else said,
                              "voice": voice, "response_format": "flac"})
    if r.status_code in (400, 404, 422):
        raise Permanent(f"the speech server rejected the text or the voice: {r.status_code} {r.text[:200]}")
    r.raise_for_status()
    out = ctx.output()
    out.write_bytes(r.content)
    return out, {"characters": len(text)}
