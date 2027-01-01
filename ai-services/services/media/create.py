"""Ordering the jobs of the general services of media (docs/design/custom-services.md, 2; video-audio.md, 4) on the SDK
2: what each one checks, its first parts and its files, which it orders by the public API as its process on behalf of
the person (ctx.api.jobs.create: queve reserves what its parts measure, at the prices of their resources). Called by
`order` of each type (kinds.py), which queve asks for a job of the API of the jobs (POST /api/queve/v1/jobs) and for
its estimate, and by the page of each service (api.py). A refusal goes to the person as it is: QueveError, with the
status and the code of the API of the jobs.

    plan(type, fields, files) -> Plan       what a job would be: its title, its params, its parts (or its division)
                                             and its inputs; `estimate`, all its parts for its estimate
    order(ctx, type, fields, files, estimate_only) -> the job (the public API) or, estimating, its parts
"""

from __future__ import annotations

import json
import math
import secrets
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from queve_common.jobs import paragraphs
from queve_service import QueveError, features
from queve_service.files import QueveFile
from queve_service.hooks import Part

from . import audio, conf, kinds
from .texts import t


def refused(message: str, code: str, status: int = 400) -> QueveError:
    return QueveError(status, message, code)


def truthy(value) -> bool:
    """A field of a form or of JSON that says yes."""
    return value is True or str(value).strip().lower() in ("1", "true", "yes", "on", "sí", "si")


def part(kind: str, resource: str, *, units=0, params: dict | None = None, input=None, input_path: str = "") -> dict:
    """A part as the public API takes it: its input, its bytes or a text (a file of the multipart), or a file of the
    job (`input_path`), and its size in the unit of the price of its resource (`units`)."""
    return {"kind": kind, "resource": resource, "params": params or {}, "units": units,
            **({"input": input} if input is not None else {}), **({"input_path": input_path} if input_path else {})}


def estimated(found: dict) -> Part:
    """A part for an estimate: without its input (queve prices only what it measures), with the model of a part of an
    engine of the core, whose price it has (without it, that of the dearest model of its resource)."""
    model = (found.get("params") or {}).get("model")
    return Part(found["kind"], found["resource"], units=found.get("units") or 0,
                params={"model": model} if model else {})


@dataclass
class Plan:
    title: str
    params: dict
    parts: list[dict] = field(default_factory=list)
    split: dict | None = None
    inputs: dict = field(default_factory=dict)
    # Every part, for the estimate of the job: also those that its division will add (the pieces of a transcription,
    # the engines of a video).
    estimate: list[dict] = field(default_factory=list)
    # The models of the core that it orders on behalf of the person (the clip and the music of a montage): queve checks
    # that the project offers them and their limits of use.
    models: list[str] = field(default_factory=list)


# -- The files ------------------------------------------------------------------------------------------------------

def _name(upload) -> str:
    return str(getattr(upload, "name", "") or "")


def _size(upload) -> int:
    return len(upload) if isinstance(upload, (bytes, bytearray)) else int(getattr(upload, "size", 0) or 0)


def _read(upload, most: int | None = None) -> bytes:
    """The bytes of an upload: a file of queve by its reference (QueveFile: the API of the jobs), a file of Django
    (the page), or bytes."""
    if isinstance(upload, (bytes, bytearray)):
        return bytes(upload[:most] if most is not None else upload)
    if isinstance(upload, QueveFile):
        if most is None:
            return upload.read()
        with upload.open() as f:
            return f.read(most)
    upload.seek(0)
    return upload.read() if most is None else upload.read(most)


def _check_size(upload, limit: int) -> None:
    if upload is None:
        raise refused(t("The file is missing."), "missing_file")
    if _size(upload) > limit:
        raise refused(t("The file is over the maximum of {0} MB.", limit // (1024 * 1024)), "too_large", 413)


def _duration(upload) -> float:
    """The duration of an uploaded audio: from the file of Django where it is (a large upload), from a local copy of a
    file of queve (its reference, by the API of the jobs), or from a copy."""
    temporary = getattr(upload, "temporary_file_path", None)
    if temporary is not None:
        return audio.audio_duration(Path(temporary()))
    if isinstance(upload, QueveFile):
        with upload.local() as path:
            return audio.audio_duration(path)
    with tempfile.NamedTemporaryFile(prefix="queve-audio-") as f:
        if isinstance(upload, (bytes, bytearray)):
            f.write(upload)
        else:
            upload.seek(0)
            for chunk in upload.chunks():
                f.write(chunk)
        f.flush()
        return audio.audio_duration(Path(f.name))


# -- Transcription and speech -------------------------------------------------------------------------------------

def transcription(fields: dict, files: dict) -> Plan:
    """Audio or video: its audio is transcribed in pieces of about 10 minutes (a part of the CPU splits it at its
    silences). The upload goes to the files of the job as it is: by the API of the jobs, its reference (QueveFile),
    which queve links into the job without its bytes coming through the service again."""
    upload = files.get("file")
    _check_size(upload, conf.platform("FILE_MAX_BYTES"))
    language = str(fields.get("language") or "").strip().lower()[:8]
    try:
        # Measured on the upload, which is still on disk or in memory: not from the store.
        duration = _duration(upload)
    except audio.MediaError as e:
        raise refused(str(e), "invalid_media") from e
    most = conf.number("MEDIA_MAX_AUDIO_HOURS") * 3600
    if duration > most:
        raise refused(t("The audio is longer than {0} hours, the maximum of a job.", most // 3600), "audio_too_long")
    each = conf.number("MEDIA_TRANSCRIPTION_PART_SECONDS")
    return Plan(title=_name(upload) or t("Transcription"),
                params={**({"language": language} if language else {}), "duration": round(duration, 1)},
                split=part("transcription.split", "cpu", input_path="input/source", units=duration,
                           params={"part_seconds": each}),
                inputs={"input/source": upload}, estimate=transcription_estimate(duration))


def transcription_estimate(seconds: float) -> list[dict]:
    each = conf.number("MEDIA_TRANSCRIPTION_PART_SECONDS")
    pieces = max(math.ceil(seconds / each), 1)
    return [part("transcription.split", "cpu", units=seconds)] + [
        part("transcription.run", "stt", units=min(each, max(seconds - i * each, 0)) or seconds)
        for i in range(pieces)]


def _text_of(upload, text: str) -> tuple[str, str]:
    """The text of a speech job: the text field or a UTF-8 text file. Returns (text, title): the name of the file, or what
    it is; never the text, which the lists, the notices and the mails would show."""
    if upload is not None:
        _check_size(upload, conf.number("MEDIA_MAX_SPEECH_CHARACTERS") * 4)
        try:
            return _read(upload).decode("utf-8"), _name(upload) or t("Speech")
        except UnicodeDecodeError as e:
            raise refused(t("The file must be text in UTF-8 (.txt or .md)."), "invalid_text") from e
    return text or "", t("Speech")


SPEECH_FORMATS = {"mp3", "opus", "wav"}


def speech(fields: dict, files: dict) -> Plan:
    text, title = _text_of(files.get("file"), str(fields.get("text") or ""))
    if not text.strip():
        raise refused(t("The text is missing."), "missing_text")
    most = conf.number("MEDIA_MAX_SPEECH_CHARACTERS")
    if len(text) > most:
        raise refused(t("The text is over the maximum of {0} characters.", most), "text_too_long")
    fmt = str(fields.get("format") or "mp3")
    if fmt not in SPEECH_FORMATS:
        raise refused(t("Audio formats: {0}.", ", ".join(sorted(SPEECH_FORMATS))), "invalid_format")
    voice = (str(fields.get("voice") or "") or conf.platform("JOBS_TTS_DEFAULT_VOICE"))[:40]
    pieces = paragraphs(text, conf.platform("JOBS_SPEECH_PART_CHARACTERS"))
    parts = [part("speech.run", "tts", input=p, units=len(p), params={"voice": voice}) for p in pieces]
    # The notice of the visible label, said at the start of the first piece (docs/design/content-marking.md, 2.6).
    labelled = {"visible_label": True} if truthy(fields.get("visible_label")) else {}
    parts[0]["params"].update(labelled)
    return Plan(title=title, params={"voice": voice, "format": fmt, "characters": sum(len(p) for p in pieces), **labelled},
                parts=parts, estimate=parts + [part("speech.merge", "cpu")])


def speech_estimate(characters: float) -> list[dict]:
    each = conf.platform("JOBS_SPEECH_PART_CHARACTERS")
    pieces = max(math.ceil(characters / each), 1)
    return [part("speech.run", "tts", units=min(each, max(characters - i * each, 0)) or characters)
            for i in range(pieces)] + [part("speech.merge", "cpu")]


# -- The montages of video and music (docs/design/video-audio.md, 4) -----------
# On the models of the core: what each one admits (conf.admits), and, besides the quota, their limits of use, which
# queve checks by the models that the montage names (`models` of the job).

def _seed(seed) -> int:
    if seed in (None, ""):
        return secrets.randbelow(2**31)
    try:
        value = int(seed)
    except (TypeError, ValueError) as e:
        raise refused(t("The seed must be a whole number."), "invalid_seed") from e
    if not 0 <= value < 2**31:
        raise refused(t("The seed must be between 0 and 2147483647."), "invalid_seed")
    return value


def _image_bytes(upload, model: str) -> bytes:
    allowed = conf.admits(model)
    if not allowed.get("image_input"):
        raise refused(t("In this service the videos do not take a starting image."), "image_not_allowed", 403)
    _check_size(upload, int(allowed.get("max_image_mb") or 10) * 1024 * 1024)
    data = _read(upload)
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise refused(t("The image must be PNG or JPEG."), "invalid_image")
    return data


def review_model() -> str:
    """The LLM that reviews a request of video or music: its setting, or the model of the chat of queve."""
    return conf.text("MEDIA_REVIEW_MODEL")


def _first(kind: str, title: str, params: dict, review: dict, inputs: dict, parts: list[dict], model: str,
           engines: list[str]) -> Plan:
    """A montage of video or music: its first part is the review of the request (on an LLM of the service), or straight
    the parts of the engines when the review is off. `engines`, the models of the core that it orders (their limits of
    use)."""
    merge = [part(f"{kind}.merge", "cpu")]
    if conf.yes("MEDIA_REVIEW"):
        # Its size: the request in tokens (about 3 characters each, with the instructions of the review) and its
        # verdict, a short JSON.
        text = json.dumps(review, ensure_ascii=False)
        split = part(f"{kind}.split", model, input=text,
                     units={"input_tokens": len(text) // 3 + REVIEW_TOKENS, "output_tokens": VERDICT_TOKENS})
        return Plan(title=title, params=params, split=split, inputs=inputs, estimate=[split] + parts + merge,
                    models=engines)
    return Plan(title=title, params=params, parts=parts, inputs=inputs, estimate=parts + merge, models=engines)


# What a review takes besides the request (its instructions), and its verdict.
REVIEW_TOKENS, VERDICT_TOKENS = 400, 200


def _review(kind: str, model: str) -> list[dict]:
    """The review of a request for an estimate (without the request): its instructions and its verdict."""
    if not conf.yes("MEDIA_REVIEW"):
        return []
    return [part(f"{kind}.split", model, units={"input_tokens": REVIEW_TOKENS + 100, "output_tokens": VERDICT_TOKENS})]


def video_estimate(clip_model: str, narration_characters: int, music: bool, model: str) -> list[dict]:
    """The parts of a video for its estimate (also for that of the page)."""
    params = {"model": clip_model, "seed": 0, "voice": "", "music": music}
    parts = kinds.video_parts(params, {"prompt": "", "narration": "x" * narration_characters}, None, "")
    return _review("video", model) + parts + [part("video.merge", "cpu")]


def clip_model(fields: dict) -> str:
    """The model of the clip that the request names (`model`; `profile`, as the page called it), or the one by default
    (MEDIA_VIDEO_DEFAULT_MODEL, or the first of the family)."""
    found = conf.long_models("video")
    given = str(fields.get("model") or fields.get("profile") or "")
    if not given:
        given = conf.text("MEDIA_VIDEO_DEFAULT_MODEL")
        return given if given in found else next(iter(found), given)
    if given not in found:
        raise refused(t("Qualities: {0}.", ", ".join(found)), "invalid_profile")
    return given


def video(fields: dict, files: dict, model: str) -> Plan:
    """A clip of about 5 seconds of Wan2.2 (text to video, or image to video), with an optional narration (the voice of
    the service) and background music (HeartMuLa), mixed and marked as generated with AI."""
    prompt = str(fields.get("prompt") or "").strip()
    if not prompt:
        raise refused(t("The description of the video is missing."), "missing_prompt")
    model_name = clip_model(fields)
    most = int(conf.admits(model_name).get("max_prompt") or 0)
    if most and len(prompt) > most:
        raise refused(t("The description is over the maximum of {0} characters.", most), "prompt_too_long")
    narration = " ".join(str(fields.get("narration") or "").split())
    if len(narration) > conf.number("MEDIA_VIDEO_MAX_NARRATION"):
        raise refused(t("The narration is over the maximum of {0} characters.", conf.number("MEDIA_VIDEO_MAX_NARRATION")),
                      "narration_too_long")
    music = truthy(fields.get("music"))
    music_style = str(fields.get("music_style") or "").strip()[:300]
    if music and not features.enabled("jobs_music"):
        raise refused(t("The background music is not available in this service."), "music_not_available", 404)
    image_data = None
    if files.get("image") is not None:
        image_data = _image_bytes(files["image"], model_name)
        if not truthy(fields.get("image_consent")):
            raise refused(t("To use an image, confirm that it is yours or that you have the permission of the people who "
                            "appear in it."), "image_consent_required")
    seed = _seed(fields.get("seed"))
    voice = (str(fields.get("voice") or "") or conf.platform("JOBS_TTS_DEFAULT_VOICE"))[:40]
    params = {"model": model_name, "seed": seed, "voice": voice, "narration_characters": len(narration),
              "music": music, "image": image_data is not None,
              "seconds": round(kinds.video_total_seconds(model_name, len(narration)), 1)}
    request = {"prompt": prompt, "narration": narration, "style": music_style}
    inputs = {kinds.REQUEST: json.dumps(request, ensure_ascii=False).encode()}
    if image_data is not None:
        inputs[kinds.IMAGE] = image_data
    parts = kinds.video_parts(params, request, image_data, music_style or conf.text("MEDIA_MUSIC_DEFAULT_STYLE"))
    return _first("video", t("Video"), params, {"kind": "video", **request, "music": music}, inputs, parts, model,
                  [model_name] + ([kinds.MUSIC] if music else []))


def music(fields: dict, files: dict, model: str) -> Plan:
    """Music of HeartMuLa from a style (genre, mood, instruments) and, optionally, lyrics; instrumental without them."""
    allowed = conf.admits(kinds.MUSIC)
    style = str(fields.get("style") or "").strip()
    if not style:
        raise refused(t("The style of the music is missing (genre, mood, instruments…)."), "missing_style")
    longest_style = int(allowed.get("max_prompt") or 300)
    if len(style) > longest_style:
        raise refused(t("The style is over the maximum of {0} characters.", longest_style), "style_too_long")
    lyrics = str(fields.get("lyrics") or "").strip()
    most = int(allowed.get("max_lyrics") or 0)
    if most and len(lyrics) > most:
        raise refused(t("The lyrics are over the maximum of {0} characters.", most), "lyrics_too_long")
    try:
        seconds = int(fields.get("seconds") or 30)
    except (TypeError, ValueError) as e:
        raise refused(t("The length must be a number of seconds."), "invalid_seconds") from e
    shortest, longest = music_limits()
    if not shortest <= seconds <= longest:
        raise refused(t("The length must be between {0} and {1} seconds.", shortest, longest), "invalid_seconds")
    fmt = str(fields.get("format") or "mp3")
    if fmt not in SPEECH_FORMATS:
        raise refused(t("Audio formats: {0}.", ", ".join(sorted(SPEECH_FORMATS))), "invalid_format")
    seed = _seed(fields.get("seed"))
    params = {"seconds": seconds, "format": fmt, "seed": seed, "lyrics": bool(lyrics)}
    request = {"style": style, "lyrics": lyrics}
    return _first("music", t("Music"), params, {"kind": "music", "prompt": style, "lyrics": lyrics},
                  {kinds.REQUEST: json.dumps(request, ensure_ascii=False).encode()},
                  kinds.music_parts(params, request, style), model, [kinds.MUSIC])


def music_limits() -> tuple[int, int]:
    """The shortest and the longest music that the model of the core admits."""
    allowed = conf.admits(kinds.MUSIC)
    return int(allowed.get("min_seconds") or 1), int(allowed.get("max_seconds") or 120)


def music_estimate(seconds: float, model: str) -> list[dict]:
    shortest, longest = music_limits()
    seconds = min(max(int(seconds or 0), shortest), longest)
    return _review("music", model) + [part("music.run", "music", units={"seconds": seconds},
                                           params={"model": kinds.MUSIC}), part("music.merge", "cpu")]


# -- Ordering ---------------------------------------------------------------------------------------------------------

VIDEO, MUSIC = "video_montage", "music_montage"


def plan(ctx, type_: str, fields: dict, files: dict) -> Plan:
    model = (review_model() or ctx.models.default("chat")) if type_ in (VIDEO, MUSIC) else ""
    if type_ == "transcription":
        return transcription(fields, files)
    if type_ == "speech":
        return speech(fields, files)
    if type_ == VIDEO:
        return video(fields, files, model)
    if type_ == MUSIC:
        return music(fields, files, model)
    raise refused(t("Unknown type of job: «{0}».", type_), "unsupported_type")


def quick_estimate(ctx, type_: str, fields: dict) -> list[dict] | None:
    """The estimate of the page of a service (GET /api/queve/v1/jobs/estimate?type=…&quantity=…): its parts for
    `quantity` (images, characters, seconds) and the other fields of its form; None if it does not say a quantity."""
    if "quantity" not in fields:
        return None
    try:
        quantity = float(fields.get("quantity") or 0)
    except (TypeError, ValueError):
        quantity = 0
    if type_ == "speech":
        return speech_estimate(quantity)
    if type_ == "transcription":
        return transcription_estimate(quantity)
    model = review_model() or ctx.models.default("chat")
    if type_ == MUSIC:
        return music_estimate(quantity, model)
    if type_ == VIDEO:
        try:
            clip = clip_model(fields)
        except QueveError:
            clip = clip_model({})
        try:
            narration = min(max(int(fields.get("narration") or 0), 0), conf.number("MEDIA_VIDEO_MAX_NARRATION"))
        except ValueError:
            narration = 0
        music_on = str(fields.get("music")) in ("1", "true", "on") and features.enabled("jobs_music")
        return video_estimate(clip, narration, music_on, model)
    return None


def order(ctx, type_: str, fields: dict, files: dict, estimate_only: bool = False, *, allow_very_low: bool = True):
    """A job of a type of media for the person of `ctx`: ordered by the public API (its JSON, with `message`), or, with
    `estimate_only`, the parts that it would order, which queve prices."""
    if estimate_only:
        found = quick_estimate(ctx, type_, fields)
        if found is None:
            found = plan(ctx, type_, fields, files).estimate
        return [estimated(p) for p in found]
    found = plan(ctx, type_, fields, files)
    for data in found.inputs.values():
        if hasattr(data, "seek"):           # an upload of the page, read to check it: sent by pieces from its start
            data.seek(0)
    # Its estimate, all its parts: what a division adds (the pieces of a transcription, the engines of a video after
    # its review) is not measured when it is ordered, and queve reserves the larger (the SDK sends it without inputs).
    return ctx.api.jobs.create(type_, title=found.title, params=found.params,
                               **({"parts": found.parts} if found.split is None else {"split": found.split}),
                               inputs=found.inputs or None, allow_very_low=allow_very_low,
                               estimate=[estimated(p) for p in found.estimate] or None,
                               **({"models": found.models} if found.models else {}))
