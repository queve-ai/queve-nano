"""The types of job of the general services of media (docs/design/custom-services.md, 2; video-audio.md, 4) on the SDK:
speech, transcription and the montages of video and music. Their manifest declares them ([[job_type]] with
`hooks = true`, with their label and their page), and queve leads their jobs and calls their hooks here (service.py
registers them). Each hook gets its job as queve sees it (call.job) and reads and writes its files by the public API as
the process (call.jobs); it answers with what changes (hooks.JobUpdate, or the parts that it adds). How each one is
ordered and estimated: create.py. The many images are a batch of /v1/images/generations of the core, which the page
orders (docs/design/video-audio.md, 4.6).

- **speech:** the text by paragraphs (speech.run, tts, FLAC), joined by a worker with ffmpeg (finish: speech.merge);
- **transcription:** a worker cuts the audio at its silences (transcription.split, cpu), each piece is transcribed
  (transcription.run, stt), and on_merge joins the texts shifting their time marks (TXT, SRT, VTT and JSON);
- **the montages of video and music** (video_montage, music_montage): with the review on, the first part
  (video.split, music.split, on an LLM) checks the request against the conditions of use and proposes the music; then
  the parts of the engines, steps of the core (video.run and music.run, which name only their model and their seed:
  queve gives them what their model says to its engine), the voice, and the merge with ffmpeg, which marks it.
"""

from __future__ import annotations

import base64
import contextlib
import json
import math
import re
import shutil
import tempfile
import zipfile

from queve_service import QueveError, hooks
from queve_service.hooks import JobUpdate, Part

from . import conf
from .texts import later, t

COPY = 1024 * 1024


@contextlib.contextmanager
def _zipped(files):
    """The files, (name, what queve has of each: queve_service.files.Remote), in a ZIP on disk without compression (images and
    audios are already compressed), while the block lasts: none of them is whole in memory."""
    with tempfile.TemporaryFile(prefix="media-zip-") as out:
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:
            for name, data in files:
                with z.open(name, "w", force_zip64=True) as dst, data.open() as src:
                    shutil.copyfileobj(src, dst, COPY)
        yield out


def as_files(call, parts, folder: str) -> list[Part]:
    """The parts that a hook adds, with their inputs (bytes, a text or something to read) written as files of the job (an
    answer of a hook carries no bytes): parts/<folder>/<n>."""
    found = []
    for n, p in enumerate(parts):
        path = ""
        if "input" in p:
            path = call.jobs.write(call.job["id"], f"parts/{folder}/{n:04d}", p["input"])
        found.append(Part(p["kind"], p["resource"], params=p.get("params") or {}, units=p.get("units") or 0,
                          input_path=path or p.get("input_path", "")))
    return found


class Media(hooks.JobType):
    """A type of media: queve asks its `order` for a job of the API of the jobs and for its estimate (create.py)."""

    name = ""
    # Whether a job may be ordered with the quota spent, with very low priority (as allow_very_low of its manifest).
    allow_very_low = True

    def order(self, ctx, fields: dict, files: dict, estimate_only: bool):
        from . import create

        return create.order(ctx, self.name, fields, files, estimate_only, allow_very_low=self.allow_very_low)


class Speech(Media):
    name = "speech"

    def finish(self, call) -> Part:
        pieces = [(f"{part['seq']:05d}.flac", output) for part, output in call.jobs.outputs(call.job["id"], "speech.run")]
        with _zipped(pieces) as z:
            bundle = call.jobs.write(call.job["id"], "parts/merge.zip", z)
        return Part("speech.merge", "cpu", input_path=bundle, units=len(pieces),
                    params={"format": call.job["params"].get("format", "mp3"), "model": made_by("tts", MODELS["speech"])})

    def on_merge(self, call) -> JobUpdate:
        fmt = call.job["params"].get("format", "mp3")
        return JobUpdate(results={fmt: call.jobs.write(call.job["id"], f"result/speech.{fmt}", call.output)})


def _timestamp(seconds: float, sep: str) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


# What is read at once: two lines of 42 letters, as in the subtitles of television.
CUE = 84
BRIEF = 15                      # letters of a sentence that alone would be gone before it is read, such as «Yes.»
ENDS = re.compile(r"(?<=[.!?…])\s+"), re.compile(r"(?<=[,;:])\s+"), re.compile(r"\s+")


def sentences(text: str, level: int = 0) -> list[str]:
    """A text in pieces that are read at once: by its sentences and, if one is longer, by its commas or its words."""
    text = text.strip()
    if not text or level == len(ENDS) or level and len(text) <= CUE:
        return [text] if text else []
    found: list[str] = []
    for piece in ENDS[level].split(text):
        for part in sentences(piece, level + 1):
            # By commas and by words, as many as fit; of the sentences, only a brief one goes with another.
            if found and len(found[-1]) + len(part) < CUE and (level or min(len(found[-1]), len(part)) < BRIEF):
                found[-1] += f" {part}"
            else:
                found.append(part)
    return found


def cues(segments: list[dict]) -> list[dict]:
    """The segments of a model as subtitles. Within one, which lasts some seconds, the time goes by the letters: it is not known better."""
    found = []
    for segment in segments:
        pieces = sentences(segment["text"])
        start, letters = float(segment["start"]), sum(map(len, pieces))
        for piece in pieces:
            end = start + (float(segment["end"]) - float(segment["start"])) * len(piece) / letters
            found.append({"start": round(start, 3), "end": round(end, 3), "text": piece})
            start = end
    for cue, after in zip(found, found[1:]):        # a segment may start a moment before the former one ends
        cue["end"] = max(cue["start"], min(cue["end"], after["start"]))
    return found


def subtitles(segments: list[dict], vtt: bool) -> str:
    lines = ["WEBVTT", ""] if vtt else []
    for i, seg in enumerate(segments, start=1):
        sep = "." if vtt else ","
        if not vtt:
            lines.append(str(i))
        lines.append(f"{_timestamp(seg['start'], sep)} --> {_timestamp(seg['end'], sep)}")
        lines.append(seg["text"].strip())
        lines.append("")
    return "\n".join(lines)


# A transcription with less than 1 character per second of audio is almost empty: its notice says so.
CHARACTERS_PER_SECOND = 1.0
THIN = later("Your transcription has ended, but it came out almost empty for how long the audio is: check that the voice is heard "
             "well.")


UNTIMED = later("The model did not say when each sentence is said: the subtitles have the text of each piece of the audio "
                "all at once.")


def thin(text: str, seconds: float) -> bool:
    return seconds >= 60 and len(text) / seconds < CHARACTERS_PER_SECOND


class Transcription(Media):
    name = "transcription"

    def on_split(self, call) -> JobUpdate:
        # Its pieces, those of up to 6 hours of audio, one at a time.
        with call.output.local() as path, zipfile.ZipFile(path) as z:
            manifest = json.loads(z.read("manifest.json"))
            parts = as_files(call, ({"kind": "transcription.run", "resource": "stt", "input": z.open(chunk["file"]),
                                     "units": chunk["duration"],
                                     "params": {"offset": chunk["offset"], "duration": chunk["duration"],
                                                "language": call.job["params"].get("language", "")}}
                                    for chunk in manifest["chunks"]), "pieces")
        return JobUpdate(parts=parts, params={**call.job["params"], "duration": manifest["duration"]})

    def on_merge(self, call) -> JobUpdate:
        untimed = False
        segments, texts, language = [], [], call.job["params"].get("language", "")
        for part, output in call.jobs.outputs(call.job["id"], "transcription.run"):
            data = json.loads(output.read())
            offset = float(part["params"]["offset"])
            language = language or data.get("language", "")
            said = (data.get("text") or "").strip()
            texts.append(said)
            found = data.get("segments") or []
            if not found and said:              # an engine that does not say when: the whole piece, as one
                found, untimed = [{"start": 0, "end": part["params"]["duration"], "text": said}], True
            for seg in found:
                segments.append({"start": round(offset + float(seg["start"]), 3),
                                 "end": round(offset + float(seg["end"]), 3), "text": str(seg["text"]).strip()})
        text = "\n".join(t for t in texts if t)
        duration = call.job["params"].get("duration")
        full = {"text": text, "language": language, "duration": duration, "segments": segments}
        base, job = "result/transcription", call.job["id"]
        results = {"txt": call.jobs.write(job, f"{base}.txt", text + "\n"),
                   "srt": call.jobs.write(job, f"{base}.srt", subtitles(cues(segments), vtt=False)),
                   "vtt": call.jobs.write(job, f"{base}.vtt", subtitles(cues(segments), vtt=True)),
                   "json": call.jobs.write(job, f"{base}.json", json.dumps(full, ensure_ascii=False, indent=1))}
        return JobUpdate(results=results, state={**(call.job.get("state") or {}),
                                                 "thin": thin(text, float(duration or 0)), "untimed": untimed})

    def describe(self, call) -> JobUpdate:
        """Its notice, when what it heard is almost nothing for how long the audio lasts, or without the time of each phrase."""
        found, state = {}, call.job.get("state") or {}
        if "notice" in call.aspects and (said := [str(text) for name, text in (("thin", THIN), ("untimed", UNTIMED)) if state.get(name)]):
            found["notice"] = " ".join(said)
        return JobUpdate(describe=found)


# Video and music (docs/design/video-audio.md, 4). The request (prompt, narration, lyrics, the image) is kept in the
# files of the job, not in its params, which the API shows.

REQUEST = "input/request.json"
IMAGE = "input/image"


# The models of each type, as the signed manifest of what it generates names them (the merges; docs/design/
# content-marking.md, 2.2): its softwareAgent.
MODELS = {"speech": "Kokoro-82M", "video": "Wan2.2 TI2V-5B", "music": "HeartMuLa-oss-3B"}


def made_by(model: str, ours: str) -> str:
    """The name of a model: that which the platform says, or the one of queve."""
    return conf.platform("MEDIA_MODELS").get(model, ours)


def media_comment(models: str) -> str:
    """The metadata of synthetic content of every video and music (art. 50 of the AI Act)."""
    return t("Content generated with artificial intelligence ({0}) in {1}.", models, conf.platform("SERVICE_DISPLAY_NAME"))


def narration_seconds(characters: int) -> float:
    """About 14 characters per second of speech in Spanish, for the estimates."""
    return characters / 14


def clip_seconds(model: str) -> float:
    """How long a clip of a model of video of the core lasts: its frames at its rate."""
    p = conf.platform("JOBS_LONG_MODELS")[model]["params"]
    return p["frames"] / p["fps"]


def video_total_seconds(model: str, narration_characters: int) -> float:
    """How long the final clip lasts: the clip, or the narration if it is longer (its last frame stays on screen), up
    to MEDIA_VIDEO_MAX_SECONDS."""
    voice = narration_seconds(narration_characters) + 0.6 if narration_characters else 0
    return min(max(clip_seconds(model), voice), conf.number("MEDIA_VIDEO_MAX_SECONDS"))


def video_parts(params: dict, request: dict, image: bytes | None, music_tags: str) -> list[dict]:
    """The parts of the engines of a video (and its voice and its music), from its parameters and its request: the
    steps of the core, which name their model and their seed (queve gives them the rest of their model)."""
    model = params["model"]
    payload = {"prompt": request["prompt"]}
    if image is not None:
        payload["image"] = base64.b64encode(image).decode()
    specs = [{"kind": "video.run", "resource": "video", "input": json.dumps(payload, ensure_ascii=False),
              "units": {"seconds": round(clip_seconds(model), 3)}, "params": {"model": model, "seed": params["seed"]}}]
    narration = (request.get("narration") or "").strip()
    if narration:
        specs.append({"kind": "speech.run", "resource": "tts", "input": narration, "units": len(narration),
                      "params": {"voice": params["voice"]}})
    if params.get("music"):
        seconds = math.ceil(video_total_seconds(model, len(narration)))
        specs.append({"kind": "music.run", "resource": "music", "units": {"seconds": seconds},
                      "input": json.dumps({"tags": music_tags, "lyrics": ""}, ensure_ascii=False),
                      "params": {"model": MUSIC, "seconds": seconds, "seed": params["seed"]}})
    return specs


# The model of music of the core.
MUSIC = "music"


def music_parts(params: dict, request: dict, tags: str) -> list[dict]:
    seconds = int(params["seconds"])
    return [{"kind": "music.run", "resource": "music", "units": {"seconds": seconds},
             "input": json.dumps({"tags": tags, "lyrics": request.get("lyrics", "")}, ensure_ascii=False),
             "params": {"model": MUSIC, "seconds": seconds, "seed": params["seed"]}}]


def verdict(output) -> dict:
    """The answer of the review: what it proposes, or the job refused with its reason (only the review is charged)."""
    data = json.loads(output.read())
    if not data.get("allowed"):
        reason = (data.get("reason") or "").strip() or t("it does not meet the conditions of use of the service.")
        raise QueveError(422, t("The request was not carried out: {0} Check the conditions of use of the service. "
                                "Only the review was charged.", reason), "request_refused")
    return data


class VideoMontage(Media):
    """The montage of a video (its page): its clip, its narration and its music, mixed and marked."""

    name = "video_montage"
    allow_very_low = False

    def on_split(self, call) -> list[Part]:
        data = verdict(call.output)
        job = call.job["id"]
        request = json.loads(call.jobs.read(job, REQUEST))
        tags = data.get("music") or request.get("style") or conf.text("MEDIA_MUSIC_DEFAULT_STYLE")
        image = call.jobs.read(job, IMAGE) if call.job["params"].get("image") else None
        return as_files(call, video_parts(call.job["params"], request, image, tags), "engines")

    def finish(self, call) -> Part:
        names = {"video.run": "video.mp4", "speech.run": "narration.flac", "music.run": "music.wav"}
        pieces = [(names[part["kind"]], output) for part, output in call.jobs.outputs(call.job["id"])
                  if part["kind"] in names]
        with _zipped(pieces) as z:
            bundle = call.jobs.write(call.job["id"], "parts/merge.zip", z)
        clip, music = call.job["params"]["model"], call.job["params"].get("music")
        models = t("{0} and {1}", made_by(clip, "Wan2.2"), made_by(MUSIC, "HeartMuLa")) if music else made_by(clip, "Wan2.2")
        model = made_by(clip, MODELS["video"]) + (f", {made_by(MUSIC, MODELS['music'])}" if music else "")
        return Part("video.merge", "cpu", input_path=bundle, units=1,
                    params={"mark": str(conf.platform("JOBS_MEDIA_MARK")), "comment": media_comment(models), "model": model})

    def on_merge(self, call) -> JobUpdate:
        job = call.job["id"]
        with call.output.local() as path, zipfile.ZipFile(path) as z:
            return JobUpdate(results={"mp4": call.jobs.write(job, "result/video.mp4", z.open("video.mp4")),
                                      "jpg": call.jobs.write(job, "result/poster.jpg", z.open("poster.jpg"))})

    def describe(self, call) -> JobUpdate:
        """What the page of the finished job plays: the clip and its poster."""
        found = {}
        if "preview" in call.aspects and "mp4" in (call.job.get("results") or {}):
            found["preview"] = {"video": "mp4", "poster": "jpg"}
        return JobUpdate(describe=found)


class MusicMontage(Media):
    """The montage of a music (its page): its review, its piece, and its format with the metadata of synthetic
    content."""

    name = "music_montage"
    allow_very_low = False

    def on_split(self, call) -> list[Part]:
        data = verdict(call.output)
        request = json.loads(call.jobs.read(call.job["id"], REQUEST))
        return as_files(call, music_parts(call.job["params"], request, data.get("music") or request["style"]),
                        "engines")

    def finish(self, call) -> Part:
        run = call.jobs.parts(call.job["id"], kind="music.run")[0]
        return Part("music.merge", "cpu", input_path=run["output"], units=1,
                    params={"format": call.job["params"].get("format", "mp3"), "comment": media_comment(made_by(MUSIC, "HeartMuLa")),
                            "model": made_by(MUSIC, MODELS["music"])})

    def on_merge(self, call) -> JobUpdate:
        fmt = call.job["params"].get("format", "mp3")
        return JobUpdate(results={fmt: call.jobs.write(call.job["id"], f"result/music.{fmt}", call.output)})

    def describe(self, call) -> JobUpdate:
        found = {}
        results = call.job.get("results") or {}
        if "preview" in call.aspects and results:
            found["preview"] = {"audio": next(iter(results))}
        return JobUpdate(describe=found)


# In the order of the manifest, which is that of their pages in the tab «Jobs» of a project.
TYPES = {cls.name: cls for cls in (Speech, Transcription, VideoMontage, MusicMontage)}
