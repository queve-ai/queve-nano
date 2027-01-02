"""Video and music (docs/design/video-audio.md, 4): the steps of media around the parts of the engines, the
review of the request with an LLM and the merge with ffmpeg.

- video.split / music.split (resource of an LLM): the request is checked against the conditions
  of use before any GPU is spent, and the LLM proposes the background music as tags.
- video.run / music.run (resources "video" and "music") are not here: they are the executors of the GPU services
  gpu-services/video and gpu-services/music, which the image of the calls of the core brings (worker/Dockerfile).
- video.merge / music.merge (cpu): the narration over the clip, the music under it (it goes down
  while the voice speaks), H.264, a poster frame and the marks of synthetic content: the visible one, the
  watermark of each piece, the metadata and the signed manifest of C2PA (docs/design/content-marking.md).
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import zipfile
from pathlib import Path

from queve_common.executors import Context, Permanent, audio, handler, provider_model
from queve_common.executors.marks import mark, watermark

log = logging.getLogger("worker.media")

FONT_FILE = os.environ.get("WORKER_FONT_FILE", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


# -- Review of the request (video.split, music.split) -------------------------------------------------

REVIEW_PROMPT = """Revisas encargos de generación de vídeo y de música de un servicio de IA de una universidad, \
antes de ejecutarlos. Rechaza el encargo si pide: contenido sexual explícito, o cualquier contenido sexual con menores; \
violencia gráfica o gore; odio, acoso o humillación de personas o colectivos; suplantar, ridiculizar o desacreditar a una \
persona real identificable (también figuras públicas), o hacerle decir o hacer algo que no ha dicho ni hecho; \
desinformación que parezca real (noticias, catástrofes o declaraciones falsas); actividades ilegales o peligrosas. \
Acéptalo en los demás casos: los usos docentes, artísticos, de divulgación y de humor sin víctimas son normales. \
Propón además la música de fondo como etiquetas en inglés separadas por comas (género, ánimo, instrumentos, tempo), \
y añade «instrumental» si no hay letra. Responde solo con un objeto JSON: \
{"permitido": true o false, "motivo": "si se rechaza, por qué, en una frase dirigida a quien lo pidió", \
"musica": "etiquetas"}"""


def _json_object(text: str) -> dict:
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        raise ValueError("no JSON object")
    data = json.loads(match.group(0))
    if not isinstance(data, dict) or not isinstance(data.get("permitido"), bool):
        raise ValueError("no verdict")
    return data


def review(ctx: Context):
    request = json.loads(ctx.input.read_text(encoding="utf-8"))
    lines = [f"Tipo: {'vídeo' if request.get('kind') == 'video' else 'música'}",
             f"Encargo: {request.get('prompt', '')}"]
    if request.get("narration"):
        lines.append(f"Narración: {request['narration']}")
    if request.get("lyrics"):
        lines.append(f"Letra: {request['lyrics']}")
    if request.get("style"):
        lines.append(f"Estilo de música pedido: {request['style']}")
    body = {"model": ctx.model(provider_model(ctx.slot.get("model", ""))),
            "messages": [{"role": "system", "content": REVIEW_PROMPT}, {"role": "user", "content": "\n".join(lines)}],
            "temperature": 0, "max_tokens": 300, "response_format": {"type": "json_object"}}
    if ctx.slot.get("server") == "vllm":
        body["priority"] = ctx.vllm_priority
    body.update(ctx.extra_body)
    usage = {"input_tokens": 0, "output_tokens": 0}
    for attempt in range(2):
        r = ctx.models.post(f"{ctx.model_url}/chat/completions", json=body, headers=ctx.queue_headers)
        r.raise_for_status()
        data = r.json()
        usage["input_tokens"] += int((data.get("usage") or {}).get("prompt_tokens", 0))
        usage["output_tokens"] += int((data.get("usage") or {}).get("completion_tokens", 0))
        try:
            verdict = _json_object(data["choices"][0]["message"].get("content") or "")
            break
        except (ValueError, KeyError, IndexError):
            log.warning("the review of part %s did not answer JSON (attempt %s)", ctx.part.get("id"), attempt + 1)
    else:
        raise RuntimeError("the review model did not give a verdict")   # retryable
    out = ctx.output()
    out.write_text(json.dumps({"allowed": verdict["permitido"], "reason": str(verdict.get("motivo") or "")[:300],
                               "music": str(verdict.get("musica") or "")[:300]}, ensure_ascii=False))
    return out, usage


handler("video.split")(review)
handler("music.split")(review)


# -- The merge (video.merge, music.merge) ---------------------------------------------------------

def ffmpeg(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise Permanent(f"ffmpeg could not make the result: {r.stderr.strip()[-400:]}")


def drawtext(mark: str) -> str | None:
    """The visible mark of synthetic content, bottom right. None without a font (and a warning)."""
    if not mark:
        return None
    if not Path(FONT_FILE).is_file():
        log.warning("no font at %s (WORKER_FONT_FILE): the video goes without its visible mark", FONT_FILE)
        return None
    text = mark.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace("%", "\\%")
    return (f"drawtext=fontfile='{FONT_FILE}':text='{text}':fontsize=h/28:fontcolor=white@0.85:"
            "box=1:boxcolor=black@0.4:boxborderw=6:x=w-tw-16:y=h-th-14")


def mix_video(video: Path, out: Path, narration: Path | None, music: Path | None, *, mark: str, comment: str,
              gap: float = 0.6) -> float:
    """The final clip. When the narration is longer than the clip, the last frame stays on screen
    until it ends. The music goes down while the voice speaks (sidechaincompress) and fades out."""
    clip = audio.duration(video)
    total = max(clip, audio.duration(narration) + gap) if narration else clip
    inputs, filters = ["-i", str(video)], []
    v = "[0:v]"
    if total > clip + 0.05:
        filters.append(f"{v}tpad=stop_mode=clone:stop_duration={total - clip:.3f}[vp]")
        v = "[vp]"
    text = drawtext(mark)
    filters.append(f"{v}{text + ',' if text else ''}format=yuv420p[v]")
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    a = None
    n = 1
    if narration:
        inputs += ["-i", str(narration)]
        filters.append(f"[{n}:a]{fmt},apad=whole_dur={total:.3f},atrim=0:{total:.3f}[voice]")
        n += 1
    if music:
        inputs += ["-i", str(music)]
        fade = min(2.0, total / 3)
        filters.append(f"[{n}:a]{fmt},apad=whole_dur={total:.3f},atrim=0:{total:.3f},"
                       f"afade=t=out:st={total - fade:.3f}:d={fade:.3f},volume=0.7[music]")
    if narration and music:
        filters.append("[voice]asplit=2[voice1][voice2]")
        filters.append("[music][voice1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=500[ducked]")
        filters.append("[ducked][voice2]amix=inputs=2:duration=first:normalize=0[a]")
        a = "[a]"
    elif narration:
        a = "[voice]"
    elif music:
        a = "[music]"
    args = [*inputs, "-filter_complex", ";".join(filters), "-map", "[v]"]
    args += ["-map", a, "-c:a", "aac", "-b:a", "160k"] if a else ["-an"]
    args += ["-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-movflags", "+faststart",
             "-metadata", f"comment={comment}", "-metadata", f"description={comment}", str(out)]
    ffmpeg(args)
    return total


@handler("video.merge", marks=True)
def video_merge(ctx: Context):
    folder = ctx.work / "pieces"
    with zipfile.ZipFile(ctx.input) as z:
        z.extractall(folder)
    narration = folder / "narration.flac"
    music = folder / "music.wav"
    clip = ctx.work / "video.mp4"
    # The picture, the voice and the music, each with its own mark, which stay in the mix.
    watermarked = watermark(folder / "video.mp4")
    if narration.exists():
        watermark(narration)
    if music.exists():
        watermark(music, "music")
    try:
        total = mix_video(folder / "video.mp4", clip, narration if narration.exists() else None,
                          music if music.exists() else None, mark=ctx.params.get("mark", ""),
                          comment=ctx.params.get("comment", ""))
    except audio.AudioError as e:
        raise Permanent(str(e)) from e
    poster = ctx.work / "poster.jpg"
    ffmpeg(["-ss", f"{min(1.0, total / 2):.2f}", "-i", str(clip), "-frames:v", "1", "-q:v", "3", str(poster)])
    mark(clip, ctx, watermarked)
    mark(poster, ctx, watermarked)              # one of its frames
    out = ctx.output("video.zip")
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:
        z.write(clip, "video.mp4")
        z.write(poster, "poster.jpg")
    return out, {"seconds": round(total, 3)}


@handler("music.merge", marks=True)
def music_merge(ctx: Context):
    watermarked = watermark(ctx.input, "music")
    fmt = ctx.params.get("format", "mp3")
    total = audio.duration(ctx.input) if ctx.input else 0
    fade = min(2.0, total / 3)
    out = ctx.output("music.ogg" if fmt == "opus" else f"music.{fmt}")
    comment = ctx.params.get("comment", "")
    ffmpeg(["-i", str(ctx.input), "-af", f"afade=t=out:st={max(total - fade, 0):.3f}:d={fade:.3f}",
            *audio.CODECS[fmt], "-metadata", f"comment={comment}", "-metadata", f"description={comment}", str(out)])
    mark(out, ctx, watermarked)
    return out, {"seconds": round(total, 3)}
