"""transcription.split: the audio of a transcription (kinds.py, Transcription), of any file that ffmpeg reads, cut in its
silences before each piece is transcribed (transcription.run, of gpu-services/speech)."""

from __future__ import annotations

import json

from queve_common.executors import Context, Permanent, audio, handler


@handler("transcription.split")
def transcription_split(ctx: Context):
    import zipfile

    flac = ctx.work / "audio.flac"
    try:
        audio.to_flac(ctx.input, flac)
        total = audio.duration(flac)
    except audio.AudioError as e:
        raise Permanent(str(e)) from e
    target = float(ctx.params.get("part_seconds", 600))
    # In short pieces there are few pauses to choose from: also those between two sentences.
    cuts = audio.cut_points(total, audio.silences(flac, min_seconds=0.5 if target >= 60 else 0.2), target)
    bounds = list(zip([0.0, *cuts], [*cuts, None]))
    chunks = []
    out = ctx.output("chunks.zip")
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:
        for i, (start, end) in enumerate(bounds):
            piece = ctx.work / f"{i:03d}.flac"
            audio.cut(flac, start, end, piece)
            z.write(piece, piece.name)
            piece.unlink()
            chunks.append({"file": piece.name, "offset": start, "duration": round((end or total) - start, 3)})
        z.writestr("manifest.json", json.dumps({"duration": round(total, 3), "chunks": chunks}))
    return out, {"seconds": total}
