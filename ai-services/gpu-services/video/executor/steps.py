"""video.run: the clip that the engine of the slot makes (its contract: api.yaml), from the request of the job (its
prompt and its image, the input of the part) and the parameters of its quality (the params of the part). The part
lasts minutes: queve_common.engines.client waits for the engine and cancels the request there if the job is
cancelled. What it makes leaves marked as generated with AI."""

from __future__ import annotations

import json

from queve_common import marking
from queve_common.engines.client import engine_request
from queve_common.executors import Context, handler


# The model of the engine, as the signed manifest of what it makes names it (docs/design/content-marking.md, 2.2).
ENGINE = "Wan2.2 TI2V-5B"


# Marked as generated with AI: its clip is what the core gives (/v1/videos), or what a montage of media mixes.
@handler("video.run", generates=True)
def video_run(ctx: Context):
    request = json.loads(ctx.input.read_text(encoding="utf-8"))
    p = ctx.params
    payload = {"task": "video", "prompt": request["prompt"], "width": p["width"], "height": p["height"],
               "frames": p["frames"], "fps": p["fps"], "steps": p["steps"], "seed": p["seed"]}
    if request.get("image"):
        payload["image"] = request["image"]
    out, info = engine_request(ctx, payload, "video.mp4")
    if not ctx.unsigned:             # a node without the key: queve signs it (docs/design/content-marking.md, 2.5)
        marking.mark_file(out, marking.Origin(ENGINE))
    return out, {"seconds": float(info.get("seconds") or p["frames"] / p["fps"])}
