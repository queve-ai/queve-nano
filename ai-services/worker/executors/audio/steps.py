"""speech.merge: the pieces of a speech, said by speech.run of gpu-services/speech, joined with ffmpeg in the format of
the job, whose file is marked as generated with AI (docs/design/content-marking.md). It is of the platform, not of a
service, because the jobs of two order it: the speech of media (services/media/kinds.py) and the audio of a notebook
(services/documents/kinds.py), and a service brings nothing to another. The other steps with ffmpeg are of media
(services/media/executor), and the image exec-media brings them all (worker/Dockerfile)."""

from __future__ import annotations

from queve_common.executors import audio
from queve_common.executors.marks import mark, watermark

from ..base import Context, Permanent, handler


@handler("speech.merge", marks=True)
def speech_merge(ctx: Context):
    import zipfile

    fmt = ctx.params.get("format", "mp3")
    pieces_dir = ctx.work / "pieces"
    with zipfile.ZipFile(ctx.input) as z:
        z.extractall(pieces_dir)
    pieces = sorted(pieces_dir.iterdir())
    watermarked = all([watermark(piece) for piece in pieces])
    out = ctx.output(f"speech.{fmt}")
    if fmt == "opus":
        out = ctx.output("speech.ogg")
    # The metadata of synthetic content in every format, also in Opus, where no manifest of C2PA fits.
    from queve_common import marking

    note = marking.Origin(ctx.params.get("model") or "IA").description()
    try:
        audio.concat(pieces, out, [*audio.CODECS[fmt], "-metadata", f"comment={note}", "-metadata", f"description={note}"])
    except audio.AudioError as e:
        raise Permanent(str(e)) from e
    mark(out, ctx, watermarked)
    return out, {"seconds": audio.duration(out)}
