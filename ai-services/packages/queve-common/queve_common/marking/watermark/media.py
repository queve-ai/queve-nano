"""The watermarks in their formats (docs/design/content-marking.md, 3.2): each content is decoded, watermarked and
written again in its same format, with Pillow (images) and PyAV (audio and video: ffmpeg in a library, with no program in
the image). What is without loss stays so but for the mark; what has a loss is encoded once more, at a rate above that at
which it came."""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import numpy as np

from . import RATE, NotReadable, tools

# Fewer wrong bits than these say that the mark is that of queve; in a content without it, half of them are wrong (the
# least seen, 42 of 100, 5 of 16 and 51 of 128: docs/backlog/content-marking.md, 4.2).
IMAGE_WRONG, SPEECH_WRONG, MUSIC_WRONG = 20, 2, 20
SPEECH_SCORE = 0.5                  # and this part of the speech, marked
SPEECH_SURE = 0.3                   # and in a speech cut at any point, this sure of its bits (tools.speech_read)
# A frame of each STEP gives the mark of the next ones; and how many frames say whether a clip has it.
STEP, CHECKED_FRAMES = 4, 16
SECOND = RATE - RATE % tools.FRAME  # about a second of speech, in whole frames of AudioSeal
WINDOW = 3 * SECOND                 # what is read of a speech to find its mark
# Where a frame of the mark may start in a speech cut at any point. The message is read there and also three samples
# before and after, so that a third of the samples of a frame is enough.
PHASES = [p for p in range(tools.FRAME) if p % 9 in (3, 4, 5)]

FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
# Each audio: its container, its codec, its rate in bits per second for each channel and the options of the container.
# Ogg gives a page each 20 ms, for the speech that goes out as it is made (stream.py).
CODECS = {"audio/mpeg": ("mp3", "libmp3lame", 96_000, {}), "audio/flac": ("flac", "flac", None, {}),
          "audio/wav": ("wav", "pcm_s16le", None, {}), "audio/ogg": ("ogg", "libopus", 48_000, {"page_duration": "20000"}),
          "audio/aac": ("adts", "aac", 96_000, {})}
OPUS_RATE = 48_000


def _folder() -> tempfile.TemporaryDirectory:
    """In the working folder of an executor, if there is one: that of the system may be read-only."""
    return tempfile.TemporaryDirectory(dir=os.environ.get("WORK_DIR") or None)


def apply(data: bytes, mime: str, medium: str, rate: int = RATE) -> bytes:
    if medium == "image":
        return _image(data, mime)
    if medium == "video":
        return _video(data)
    if medium == "music":
        return _music(data, mime)
    samples, rate = decode(data, mime, rate)
    return encode(samples + speech_mark(samples, rate), rate, mime)


def find(data: bytes, mime: str, medium: str, rate: int = RATE, anywhere: bool = False) -> bool:
    if medium == "image":
        return wrong_bits(tools.image_read(seen_image(_open(data)))) <= IMAGE_WRONG
    if medium == "video":
        return wrong_bits(_read_video(data)) <= IMAGE_WRONG
    if medium == "music":
        with _wav(data, mime) as path:
            return tools.music_read(path) <= MUSIC_WRONG
    samples, rate = decode(data, mime, rate)
    return find_speech(resample(samples.mean(axis=1), rate, RATE), anywhere)


# -- Images ------------------------------------------------------------------------------------------------------------

def _open(data: bytes):
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (OSError, ValueError, SyntaxError) as e:
        raise NotReadable(f"it is not an image: {e}") from e
    return image


def square_of(width: int, height: int) -> tuple[int, int, int]:
    """The square in the middle, that of the variant P of TrustMark: (left, top, side)."""
    side = min(width, height)
    return (width - side) // 2, (height - side) // 2, side


def seen_image(image, size: int = tools.IMAGE_CHECK_SIZE) -> np.ndarray:
    """An image as TrustMark sees it: its square, at `size`, from -1 to 1."""
    from PIL import Image

    left, top, side = square_of(*image.size)
    small = image.convert("RGB").resize((size, size), Image.BILINEAR, box=(left, top, left + side, top + side))
    return np.asarray(small, dtype=np.float32) / 127.5 - 1


def _spread(mark: np.ndarray, side: int) -> np.ndarray:
    """The mark of a picture at the size of its square, in steps of 8 bits, softened in its border so that it is not
    seen where it ends (that of the library: 1 % of the side, up to 50 points)."""
    from PIL import Image

    large = np.stack([np.asarray(Image.fromarray(mark[..., c]).resize((side, side), Image.BILINEAR)) for c in range(3)],
                     axis=-1) * 127.5
    border = min(max(int(side * 0.01), 1), 50)
    ramp = np.minimum(np.minimum(np.arange(1, side + 1), np.arange(side, 0, -1)) / border, 1).astype(np.float32)
    return large * ramp[:, None, None] * ramp[None, :, None]


def wrong_bits(said: np.ndarray) -> int:
    return int(((said > 0) != (tools.IMAGE_BITS > 0)).sum())


def _image(data: bytes, mime: str) -> bytes:
    from PIL import Image

    image = _open(data)
    if image.format != FORMATS[mime]:
        raise NotReadable(f"it is not {mime}, but {image.format}")
    alpha = image.convert("RGBA").getchannel("A") if image.has_transparency_data else None
    pixels = np.array(image.convert("RGB"), dtype=np.float32)
    left, top, side = square_of(*image.size)
    mark = _spread(tools.image_mark(seen_image(image, tools.IMAGE_SIZE)), side)
    pixels[top:top + side, left:left + side] += mark
    marked = Image.fromarray(np.clip(np.rint(pixels), 0, 255).astype(np.uint8))
    if alpha is not None and mime != "image/jpeg":
        marked.putalpha(alpha)
    out = io.BytesIO()
    # Level 1 of zlib: half the time of the usual one (6), for a file some 5 % larger.
    options = {"compress_level": 1} if mime == "image/png" else {"quality": 95}
    if mime == "image/jpeg":
        options["subsampling"] = 0
    if image.info.get("icc_profile"):
        options["icc_profile"] = image.info["icc_profile"]
    marked.save(out, FORMATS[mime], **options)
    return out.getvalue()


# -- Video -------------------------------------------------------------------------------------------------------------

def _video(data: bytes) -> bytes:
    """The clip with TrustMark in its frames: the mark is made of one of each STEP and added to the brightness and the
    colour of the next ones, as the decoder gives them; H.264 again, close to without loss (CRF 17); the sound, as it is."""
    import av

    try:
        # A file, not the memory: ffmpeg reads it again to put its index at the start.
        with _folder() as folder, av.open(io.BytesIO(data)) as source:
            out = Path(folder, "marked.mp4")
            target = av.open(str(out), "w", format="mp4", options={"movflags": "+faststart"})
            picture = source.streams.video[0]
            picture.codec_context.thread_type = "AUTO"
            video = target.add_stream("libx264", rate=picture.average_rate, options={"crf": "17", "preset": "medium"})
            codec, before = video.codec_context, picture.codec_context
            codec.width, codec.height, codec.pix_fmt = before.width, before.height, "yuv420p"
            codec.time_base = picture.time_base
            # How its colours are read: without it, a clip in full range would be shown with others.
            for name in ("color_range", "colorspace", "color_primaries", "color_trc"):
                setattr(codec, name, getattr(before, name))
            sounds = {s.index: target.add_stream_from_template(s) for s in source.streams.audio}
            seen, mark = 0, None
            for packet in source.demux(picture, *source.streams.audio):
                if packet.stream.type == "audio":
                    if packet.dts is not None:
                        packet.stream = sounds[packet.stream.index]
                        target.mux(packet)
                    continue
                for frame in packet.decode():
                    if seen % STEP == 0:
                        mark = _planes(_spread(tools.image_mark(seen_image(frame.to_image(), tools.IMAGE_SIZE)),
                                               min(frame.width, frame.height)), frame.width, frame.height)
                    seen += 1
                    planes = frame.to_ndarray(format="yuv420p").astype(np.int16) + mark
                    marked = av.VideoFrame.from_ndarray(np.clip(planes, 0, 255).astype(np.uint8), format="yuv420p")
                    marked.pts, marked.time_base = frame.pts, frame.time_base
                    marked.colorspace, marked.color_range = frame.colorspace, frame.color_range
                    target.mux(video.encode(marked))
            if not seen:
                raise NotReadable("the clip has no frames")
            target.mux(video.encode(None))
            target.close()
            return out.read_bytes()
    except (av.error.InvalidDataError, av.error.EOFError, IndexError) as e:
        raise NotReadable(f"the clip cannot be read: {e}") from e


def _planes(mark: np.ndarray, width: int, height: int) -> np.ndarray:
    """The mark of a frame, in RGB in its square, as what it adds to the three planes of yuv420p (BT.601), as PyAV gives
    them: the brightness and, at half the size, the two of colour, one after the other."""
    left, top, side = square_of(width, height)
    whole = np.zeros((height, width, 3), np.float32)
    whole[top:top + side, left:left + side] = mark
    y, u, v = (whole @ np.array(row, np.float32)
               for row in ((0.257, 0.504, 0.098), (-0.148, -0.291, 0.439), (0.439, -0.368, -0.071)))
    small = [c.reshape(height // 2, 2, width // 2, 2).mean(axis=(1, 3)).reshape(-1, width) for c in (u, v)]
    return np.rint(np.concatenate([y, *small])).astype(np.int16)


def _read_video(data: bytes) -> np.ndarray:
    """The sum of what CHECKED_FRAMES frames of a clip say, spread over it."""
    import av

    try:
        with av.open(io.BytesIO(data)) as source:
            stream = source.streams.video[0]
            stream.codec_context.thread_type = "AUTO"
            every = max((stream.frames or CHECKED_FRAMES) // CHECKED_FRAMES, 1)
            said = [tools.image_read(seen_image(frame.to_image())) for i, frame in enumerate(source.decode(stream))
                    if i % every == 0]
    except (av.error.InvalidDataError, av.error.EOFError, IndexError) as e:
        raise NotReadable(f"the clip cannot be read: {e}") from e
    if not said:
        raise NotReadable("the clip has no frames")
    return np.sum(said, axis=0)


# -- Audio -------------------------------------------------------------------------------------------------------------

def decode(data: bytes, mime: str, rate: int = RATE) -> tuple[np.ndarray, int]:
    """An audio as samples from -1 to 1, [n, channels], and its rate. A PCM, in 16 bits and one channel, at `rate`."""
    if mime == "audio/pcm":
        return np.frombuffer(data[:len(data) - len(data) % 2], "<i2").astype(np.float32)[:, None] / 32768, rate
    import av

    try:
        with av.open(io.BytesIO(data)) as source:
            stream = source.streams.audio[0]
            planes = av.AudioResampler(format="fltp")
            pieces = [f.to_ndarray() for frame in source.decode(stream) for f in planes.resample(frame)]
            found, rate = source.format.name, stream.codec_context.sample_rate
    except (av.FFmpegError, IndexError) as e:
        raise NotReadable(f"it is not an audio: {e}") from e
    # The names of a container: "aac" for ADTS, and its codec if it is not that of its type (Vorbis in Ogg).
    container = {"adts": "aac"}.get(CODECS[mime][0], CODECS[mime][0])
    if container not in found.split(",") or not pieces:
        raise NotReadable(f"it is not {mime}, but {found}")
    return np.concatenate(pieces, axis=1).T, rate


class Encoder:
    """An audio written in a format, in `sink`, from samples given in pieces; at the rate of its samples, or another one."""

    def __init__(self, mime: str, rate: int, channels: int = 1, sink=None, out_rate: int | None = None):
        import av

        container, codec, bits, options = CODECS[mime]
        self.file = sink if sink is not None else io.BytesIO()
        self.target = av.open(self.file, "w", format=container, options={"flush_packets": "1", **options},
                              buffer_size=1024)
        self.layout = "mono" if channels == 1 else "stereo"
        self.stream = self.target.add_stream(codec, rate=OPUS_RATE if codec == "libopus" else out_rate or rate,
                                             layout=self.layout)
        if bits:
            self.stream.codec_context.bit_rate = bits * channels
        self.rate = rate
        self.sent = 0

    def feed(self, samples: np.ndarray) -> None:
        import av

        if not len(samples):
            return
        whole = np.clip(np.rint(samples * 32768), -32768, 32767).astype("<i2")
        frame = av.AudioFrame.from_ndarray(whole.reshape(1, -1), format="s16", layout=self.layout)
        frame.sample_rate, frame.pts = self.rate, self.sent
        self.sent += len(samples)
        self.target.mux(self.stream.encode(frame))

    def close(self) -> None:
        self.target.mux(self.stream.encode(None))
        self.target.close()


def encode(samples: np.ndarray, rate: int, mime: str) -> bytes:
    if mime == "audio/pcm":
        return np.clip(np.rint(samples[:, 0] * 32768), -32768, 32767).astype("<i2").tobytes()
    encoder = Encoder(mime, rate, samples.shape[1])
    encoder.feed(samples)
    encoder.close()
    return encoder.file.getvalue()


def resample(samples: np.ndarray, rate: int, to: int) -> np.ndarray:
    """One channel at another rate, by its spectrum: without moving it a single sample."""
    if rate == to or not len(samples):
        return samples
    length = max(round(len(samples) * to / rate), 1)
    spectrum = np.fft.rfft(samples)[:length // 2 + 1]
    spectrum = np.pad(spectrum, (0, length // 2 + 1 - len(spectrum)))
    return (np.fft.irfft(spectrum, length) * (length / len(samples))).astype(np.float32)


class Speech:
    """The watermark of a speech at 24 kHz given in pieces of any length: each one, marked as it is ready, some 13 ms
    behind at most (a frame of AudioSeal), and the last ones at the end."""

    def __init__(self):
        self.state = tools.speech_start()
        self.waiting = np.empty(0, np.float32)

    def feed(self, samples: np.ndarray) -> np.ndarray:
        samples = np.concatenate([self.waiting, samples])
        ready = len(samples) - len(samples) % tools.FRAME
        self.waiting = samples[ready:]
        return self._mark(samples[:ready])

    def close(self) -> np.ndarray:
        left = len(self.waiting)
        return self._mark(np.pad(self.waiting, (0, -left % tools.FRAME)))[:left]

    def _mark(self, samples: np.ndarray) -> np.ndarray:
        done = [samples[:0]]
        for at in range(0, len(samples), SECOND):
            piece = samples[at:at + SECOND]
            mark, self.state = tools.speech_mark(piece, self.state)
            done.append(piece + mark)
        return np.concatenate(done)


def speech_mark(samples: np.ndarray, rate: int) -> np.ndarray:
    """What to add to a speech, [n, channels], at its rate: made at 24 kHz of the mean of its channels, for all."""
    voice = resample(samples.mean(axis=1), rate, RATE)
    marker = Speech()
    mark = np.concatenate([marker.feed(voice), marker.close()]) - voice
    mark = resample(mark, RATE, rate)
    return np.pad(mark, (0, max(len(samples) - len(mark), 0)))[:len(samples), None]


def find_speech(voice: np.ndarray, anywhere: bool = False) -> bool:
    """Whether a speech at 24 kHz is marked, in its loudest WINDOW. The mark is read from the start of one of its frames:
    where it was put, or, in an audio cut at any point (`anywhere`), where it is found in a second of it, some seconds of
    work; not in one without any mark, which three readings say."""
    steps = range(0, max(len(voice) - WINDOW, 0) + 1, tools.FRAME * 10)
    loud = np.concatenate([[0], np.cumsum(np.square(voice, dtype=np.float64))])
    at = max(steps, key=lambda s: loud[min(s + WINDOW, len(voice))] - loud[s])

    def marked(phase: int, length: int = WINDOW, sure: float = 0) -> bool:
        score, wrong, certain = tools.speech_read(voice[at + phase:at + phase + length])
        return score >= SPEECH_SCORE and wrong <= SPEECH_WRONG and certain >= sure

    if marked(0):
        return True
    if not anywhere or len(voice) < 2 * tools.FRAME:
        return False
    if max(tools.speech_read(voice[at + p:at + p + WINDOW])[0] for p in (0, 80, 160)) < SPEECH_SCORE / 2:
        return False
    return any(marked(p, SECOND, SPEECH_SURE) and marked(p, sure=SPEECH_SURE) for p in PHASES)


class _wav:
    """An audio in a WAV of a temporary folder, for audiowmark, whatever its format."""

    def __init__(self, data: bytes, mime: str):
        self.data, self.mime = data, mime

    def __enter__(self) -> Path:
        self.folder = _folder()
        path = Path(self.folder.name) / "source.wav"
        path.write_bytes(self.data if self.mime == "audio/wav" else encode(*decode(self.data, self.mime), "audio/wav"))
        return path

    def __exit__(self, *exc) -> None:
        self.folder.cleanup()


def _music(data: bytes, mime: str) -> bytes:
    if mime == "audio/wav":
        decode(data, mime)                      # that it is one, before audiowmark says so in its own way
    with _wav(data, mime) as source:
        target = source.with_name("marked.wav")
        tools.music_mark(source, target)
        marked = target.read_bytes()
    return marked if mime == "audio/wav" else encode(*decode(marked, "audio/wav"), mime)
