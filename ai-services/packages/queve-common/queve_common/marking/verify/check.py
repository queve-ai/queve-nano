"""The check of one file, in a process of its own that the server kills with all it started when its time is over:

    python -m queve_common.marking.verify.check <file> <type>

It writes a line of JSON for each half as it has it, so that the signature is known although the watermark takes too long:
{"manifest": {…}} and {"watermark": "found"}, or {"refused": "<code>"}. What it reads is hostile: c2pa-rs, Pillow and
ffmpeg run only here, with the limits of limit(), and nothing of what they say goes to the log."""

from __future__ import annotations

import json
import os
import resource
import sys
from pathlib import Path

from . import (FORMATS, MAX_DURATION, MAX_FRAME_PIXELS, MAX_IMAGE_PIXELS, WITHOUT_MANIFEST, Refused, max_seconds,
               reader_settings)

AI_SOURCES = ("trainedAlgorithmicMedia", "compositeWithTrainedAlgorithmicMedia")
READ_FRAMES = 16                    # the frames of a video that say whether it has the mark
WHOLE_VIDEO = 20                    # seconds: up to here its frames are decoded in a row; of a longer one, some
MAX_DECODED = 1500                  # frames decoded in a row, and packets read for one frame, whatever the file says
WINDOW = 60                         # the seconds of an audio, the loudest ones, in which the mark is looked for
MAX_CHANNELS, MAX_RATE = 8, 192_000
# Where an image that was cropped may have been in the original, whose square carries the mark: how much larger that was
# than what is left, and the places along each side. 27 readings, a second or two, for what keeps 70 % of each side.
CROP_SCALES, CROP_PLACES = (1.25, 1.43, 1.6), 3
VIDEO_CODECS = ("h264", "hevc", "vp8", "vp9", "av1", "mpeg4")


def limit() -> None:
    """What this process may use, whatever a file makes its libraries do: little priority, no large files nor dumps, and
    the first to go if the memory of the container ends."""
    os.nice(19 - os.nice(0))
    cpu = max_seconds() * 4
    for what, most in ((resource.RLIMIT_CPU, cpu), (resource.RLIMIT_FSIZE, 64 << 20), (resource.RLIMIT_NOFILE, 128),
                       (resource.RLIMIT_CORE, 0), (resource.RLIMIT_DATA, 1536 << 20)):
        resource.setrlimit(what, (most, most))
    try:
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass


def say(**what) -> None:
    print(json.dumps(what), flush=True)


# -- The manifest -------------------------------------------------------------------------------------------------------

def manifest_of(path: Path, mime: str) -> dict:
    """What c2pa-rs says of the active manifest of a file, as it says it (verify.answer cleans it): its state, the list
    of trust in which its signer is, what failed, and what it declares."""
    if mime in WITHOUT_MANIFEST:
        return {"state": "none"}
    import c2pa

    context = c2pa.Context.from_dict(reader_settings())
    try:
        with path.open("rb") as file:
            reader = c2pa.Reader(mime, file, context=context)
            said, detail, state = json.loads(reader.json()), json.loads(reader.detailed_json()), reader.get_validation_state()
    except c2pa.C2paError.ManifestNotFound:
        return {"state": "none"}
    except c2pa.C2paError as e:
        # A manifest in another web, which is not asked for: there is none in the file.
        return {"state": "none", "remote": True} if str(e).startswith("Remote") else {"state": "not_checked"}
    active = (said.get("manifests") or {}).get(said.get("active_manifest")) or {}
    results = detail.get("validation_results") or {}
    codes = {kind: [i.get("code") for i in (results.get("activeManifest") or {}).get(kind) or []]
             for kind in ("success", "failure")}
    actions = [a for assertion in active.get("assertions") or [] if str(assertion.get("label", "")).startswith("c2pa.actions")
               for a in (assertion.get("data") or {}).get("actions") or [] if isinstance(a, dict)]
    created = next((a for a in actions if a.get("action") == "c2pa.created"), {})
    agent = created.get("softwareAgent")
    agent = agent if isinstance(agent, dict) else {"name": agent}
    generator = next(iter(active.get("claim_generator_info") or []), {}) or {"name": active.get("claim_generator")}
    signature = active.get("signature_info") or {}
    return {
        "state": state if state in ("Trusted", "Valid") else "Invalid",
        "list": results.get("trustListUri"), "failures": codes["failure"],
        "serial": signature.get("cert_serial_number"),
        "signer": signature.get("common_name"), "organization": signature.get("issuer"),
        # When it was signed, only if who says it is a time-stamping authority of the list.
        "signed_at": signature.get("time") if "timeStamp.trusted" in codes["success"] else None,
        "generator": generator.get("name"), "generator_version": generator.get("version"),
        "model": agent.get("name"), "model_version": agent.get("version"), "created_at": created.get("when"),
        "ai_generated": any(str(a.get("digitalSourceType", "")).rsplit("/", 1)[-1] in AI_SOURCES for a in actions),
        "declares_watermark": any(str(a.get("action", "")).startswith("c2pa.watermarked") for a in actions),
    }


# -- The watermark --------------------------------------------------------------------------------------------------------

def watermarked(path: Path, mime: str) -> bool:
    if FORMATS[mime] is None:
        return _image(path, mime)
    with _open(path, FORMATS[mime]) as source:
        if source.duration and source.duration > MAX_DURATION * 1_000_000:
            raise Refused("too_long")
        # The cover of a song is a picture in a stream of video.
        pictures = [s for s in source.streams.video if not s.disposition & s.disposition.attached_pic]
        if pictures and mime.startswith("video/"):
            return _video(source, pictures[0])
        if source.streams.audio:
            return _audio(source, source.streams.audio[0])
    raise Refused("unreadable")


def _image(path: Path, mime: str) -> bool:
    from PIL import Image

    from ..watermark import media, tools

    Image.MAX_IMAGE_PIXELS = None           # its own limit, half a warning and half an error, for that of below
    try:
        with Image.open(path, formats=[media.FORMATS[mime]]) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise Refused("too_large")
            image.load()
            return (media.wrong_bits(tools.image_read(media.seen_image(image))) <= media.IMAGE_WRONG
                    or _cropped(image.convert("RGB")))
    except (OSError, ValueError, SyntaxError) as e:
        raise Refused("unreadable") from e


def _cropped(image) -> bool:
    """Whether an image has the mark if it is taken for a piece of a larger one: put in each place where it may have been,
    with grey around."""
    import numpy as np
    from PIL import Image

    from ..watermark import media, tools

    size = tools.IMAGE_CHECK_SIZE
    for scale in CROP_SCALES:
        ratio = size / (max(image.size) * scale)
        piece = image.resize([max(round(side * ratio), 1) for side in image.size], Image.BILINEAR)
        for x in range(CROP_PLACES):
            for y in range(CROP_PLACES):
                whole = Image.new("RGB", (size, size), (128, 128, 128))
                whole.paste(piece, (round((size - piece.width) * x / (CROP_PLACES - 1)),
                                    round((size - piece.height) * y / (CROP_PLACES - 1))))
                said = tools.image_read(np.asarray(whole, dtype=np.float32) / 127.5 - 1)
                if media.wrong_bits(said) <= media.IMAGE_WRONG:
                    return True
    return False


def _no_other_file(*_args, **_kwargs):
    raise OSError("a file does not open another one")


def _open(path: Path, demuxer: str):
    """A file for ffmpeg (PyAV): only with the demuxer of its type, and without opening anything else, neither another file
    nor an address (`enable_drefs` and `protocol_whitelist` of ffmpeg, and PyAV itself, which would do it)."""
    import av

    options = {"protocol_whitelist": "none", "format_whitelist": demuxer}
    if demuxer == "mov":
        options |= {"enable_drefs": "0", "use_absolute_path": "0"}
    try:
        file = path.open("rb")
        return av.open(file, format=demuxer, options=options, io_open=_no_other_file)
    except (av.FFmpegError, ValueError) as e:
        raise Refused("unreadable") from e


def _video(source, stream) -> bool:
    """The sum of what READ_FRAMES frames spread over a clip say, as watermark.media does with those of queve; of a long
    one, those of the key frames, each with its jump: what is decoded does not grow with its length."""
    import av

    from ..watermark import media, tools

    codec = stream.codec_context
    if codec.name not in VIDEO_CODECS and codec.codec.canonical_name not in VIDEO_CODECS:
        raise Refused("unsupported")
    if codec.width * codec.height > MAX_FRAME_PIXELS:
        raise Refused("too_large")
    codec.options = {**codec.options, "max_pixels": str(MAX_FRAME_PIXELS)}
    codec.thread_type, codec.thread_count = "AUTO", tools.threads()
    seconds = source.duration / 1_000_000 if source.duration else 0
    said = []

    def frames():
        for read, packet in enumerate(source.demux(stream)):
            if read > MAX_DECODED:
                return
            yield from packet.decode()

    try:
        if seconds > WHOLE_VIDEO:
            for i in range(READ_FRAMES):
                source.seek(int(seconds * 1_000_000 * i / READ_FRAMES))
                frame = next(frames(), None)
                if frame is not None:
                    said.append(tools.image_read(media.seen_image(_whole(frame))))
        else:
            every = max(stream.frames, 0) // READ_FRAMES or 4
            for i, frame in enumerate(frames()):
                if i % every == 0:
                    said.append(tools.image_read(media.seen_image(_whole(frame))))
                if len(said) == READ_FRAMES + 1:
                    break
    except (av.FFmpegError, ValueError) as e:
        if not said:
            raise Refused("unreadable") from e
    if not said:
        raise Refused("unreadable")
    return media.wrong_bits(sum(said)) <= media.IMAGE_WRONG


def _whole(frame):
    # The size may change from one frame to another.
    if frame.width * frame.height > MAX_FRAME_PIXELS:
        raise Refused("too_large")
    return frame.to_image()


def _audio(source, stream) -> bool:
    """Whether the loudest WINDOW of an audio has the mark of the speech or that of the music. The windows are cut at whole
    seconds from its start, where a frame of the mark of the speech also starts."""
    import tempfile

    import numpy as np

    from .. import watermark
    from ..watermark import media, tools

    loudest = _loudest(source, stream)
    samples, rate = loudest
    if not np.any(samples):
        return False                # a silence carries no mark
    voice = media.resample(samples.mean(axis=1), rate, watermark.RATE)
    if media.find_speech(voice, anywhere=True):
        return True
    with tempfile.TemporaryDirectory(dir=os.environ.get("WORK_DIR") or None) as folder:
        wav = Path(folder, "source.wav")
        wav.write_bytes(media.encode(samples, rate, "audio/wav"))
        return tools.music_read(wav) <= media.MUSIC_WRONG


def _loudest(source, stream):
    import av
    import numpy as np

    rate = stream.codec_context.sample_rate
    if not 0 < rate <= MAX_RATE or not 0 < stream.codec_context.channels <= MAX_CHANNELS:
        raise Refused("unsupported")
    size, best, energy, read = WINDOW * rate, None, -1.0, 0
    waiting, pieces = 0, []

    def close(window) -> None:
        nonlocal best, energy
        level = float(np.square(window, dtype=np.float64).sum())
        if level > energy:
            best, energy = window, level

    planes = av.AudioResampler(format="fltp")
    try:
        for frame in source.decode(stream):
            for piece in planes.resample(frame):
                if piece.sample_rate != rate:
                    raise Refused("unsupported")
                pieces.append(np.nan_to_num(piece.to_ndarray()[:2]))
                waiting += pieces[-1].shape[1]
                read += pieces[-1].shape[1]
                if read > MAX_DURATION * rate:
                    raise Refused("too_long")
                while waiting >= size:
                    joined = np.concatenate(pieces, axis=1)
                    close(joined[:, :size].T)
                    pieces, waiting = [joined[:, size:]], waiting - size
    except (av.FFmpegError, ValueError) as e:
        if not read:
            raise Refused("unreadable") from e
    if waiting:
        close(np.concatenate(pieces, axis=1).T)
    if best is None:
        raise Refused("unreadable")
    return best, rate


def main(argv: list[str]) -> int:
    path, mime = Path(argv[0]), argv[1]
    limit()
    try:
        found = manifest_of(path, mime)
        say(manifest=found)
        try:
            say(watermark="found" if watermarked(path, mime) else "not_found")
        except Refused as e:
            # What cannot be read by any of the two halves is not a file of its type.
            if e.code == "unreadable" and found["state"] not in ("none", "not_checked"):
                say(watermark="not_checked")
            else:
                raise
    except Refused as e:
        say(refused=e.code)
    return 0


if __name__ == "__main__":
    # Neither a trace, which may bring something of the file, nor what the libraries write (server.py).
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:  # noqa: BLE001 - said by its name; the server tells apart what is known from what is not
        say(failed=type(e).__name__)
        sys.exit(1)
