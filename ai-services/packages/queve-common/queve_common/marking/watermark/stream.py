"""A speech watermarked as its engine says it (docs/design/content-marking.md, 2.1): its samples come in pieces and the file
that was asked for goes out in pieces too, some 13 ms behind plus what its codec keeps."""

from __future__ import annotations

import io

import numpy as np

from . import RATE
from .media import Encoder, Speech


class Taken(io.RawIOBase):
    """Where a container writes what goes out as it is ready; it cannot go back."""

    def __init__(self):
        self.data = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:
        self.data += data
        return len(data)

    def take(self) -> bytes:
        ready, self.data = bytes(self.data), bytearray()
        return ready


class SpeechFile:
    """A speech in the format asked for, from the samples of its engine (16 bits, one channel, 24 kHz): what is ready
    after each piece (feed) and the rest at the end (close). MP3, FLAC and WAV write their length at the start: they give
    everything at the end."""

    def __init__(self, mime: str, rate: int | None = None):
        self.voice, self.odd = Speech(), b""
        self.whole = mime in ("audio/mpeg", "audio/flac", "audio/wav")
        self.sink = io.BytesIO() if self.whole else Taken()
        self.encoder = self.resampler = None
        if mime != "audio/pcm":
            self.encoder = Encoder(mime, RATE, sink=self.sink, out_rate=rate)
        elif rate not in (None, RATE):
            import av

            self.resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
        self.sent = 0

    def feed(self, data: bytes) -> bytes:
        data = self.odd + data
        self.odd = data[len(data) - len(data) % 2:]
        samples = np.frombuffer(data[:len(data) - len(data) % 2], "<i2").astype(np.float32) / 32768
        return self._out(self.voice.feed(samples))

    def close(self) -> bytes:
        ready = self._out(self.voice.close())
        if self.encoder:
            self.encoder.close()
            return self.sink.getvalue() if self.whole else self.sink.take()
        if self.resampler:
            ready += self._resampled(None)
        return ready

    def _out(self, samples: np.ndarray) -> bytes:
        if self.encoder:
            self.encoder.feed(samples[:, None])
            return b"" if self.whole else self.sink.take()
        whole = np.clip(np.rint(samples * 32768), -32768, 32767).astype("<i2")
        if not self.resampler or not len(whole):
            return whole.tobytes()
        import av

        frame = av.AudioFrame.from_ndarray(whole[None], format="s16", layout="mono")
        frame.sample_rate, frame.pts = RATE, self.sent
        self.sent += len(whole)
        return self._resampled(frame)

    def _resampled(self, frame) -> bytes:
        return b"".join(f.to_ndarray().astype("<i2").tobytes() for f in self.resampler.resample(frame))
