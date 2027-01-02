"""music.run: the piece that the engine of the slot makes (its contract: api.yaml), from the request of the job (its
tags and its lyrics, the input of the part) and its length and seed (the params of the part). The part lasts
minutes: queve_common.engines.client waits for the engine and cancels the request there if the job is cancelled.
What it makes leaves marked as generated with AI."""

from __future__ import annotations

import json

from queve_common import marking
from queve_common.engines.client import engine_request
from queve_common.executors import Context, handler


# The model of the engine, as the signed manifest of what it makes names it (docs/design/content-marking.md, 2.2).
ENGINE = "HeartMuLa-oss-3B"


# Marked as generated with AI: its piece is what the core gives (/v1/music), or what a montage of media mixes.
@handler("music.run", generates=True)
def music_run(ctx: Context):
    request = json.loads(ctx.input.read_text(encoding="utf-8"))
    p = ctx.params
    payload = {"task": "music", "tags": request["tags"], "lyrics": request.get("lyrics", ""),
               "seconds": p["seconds"], "seed": p["seed"]}
    out, info = engine_request(ctx, payload, "music.wav")
    if not ctx.unsigned:             # a node without the key: queve signs it (docs/design/content-marking.md, 2.5)
        marking.mark_file(out, marking.Origin(ENGINE), medium="music")
    return out, {"seconds": float(info.get("seconds") or p["seconds"])}
