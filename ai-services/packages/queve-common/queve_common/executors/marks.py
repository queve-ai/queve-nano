"""The marks of the final file of a job (docs/design/content-marking.md, 2.2), for the steps that make it with ffmpeg:
the watermark of its pieces and the signed manifest. Those of the platform (speech.merge, worker/executors/audio) and
those of a service (video.merge and music.merge, services/media/executor), registered with marks=True."""

from __future__ import annotations

from .base import Context, Permanent


def watermark(path, medium: str | None = None) -> bool:
    """A piece of the final file of a job with its watermark, before it is joined or mixed (docs/design/
    content-marking.md, 2.2): as it is if it has it already, from the engine that made it. So the final file is encoded
    once and nothing is watermarked twice. Whether there is one (the watermark is on)."""
    from queve_common import marking

    try:
        return marking.watermark_file(path, medium)
    except marking.MarkingUnavailable:
        raise                                   # a retry, where its tools are
    except Exception as e:                      # noqa: BLE001  (a piece that cannot be read)
        raise Permanent(f"the result could not be watermarked as generated with AI: {e}") from e


def mark(path, ctx: Context, watermarked: bool) -> None:
    """The final file of a job, signed as generated with AI (docs/design/content-marking.md, 2.2): the model of the job
    (params.model, as its type names it), and whether its pieces have the watermark. Only in the steps registered with
    marks=True, which an executor without a signer does not offer."""
    from queve_common import marking

    try:
        marking.mark_file(path, marking.Origin(ctx.params.get("model") or "IA"), watermarked=watermarked)
    except marking.MarkingUnavailable:
        raise                                   # a retry, where there is a signer
    except Exception as e:                      # noqa: BLE001  (a file that C2PA cannot read: it does not leave)
        raise Permanent(f"the result could not be marked as generated with AI: {e}") from e
