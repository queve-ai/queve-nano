"""The audio of the double of the speech (Speaches): the text said as tones, and the tones read back as text.

Each character is one slot of SLOT seconds with two tones at once (one of LOW and one of HIGH, as the keys of a phone),
each word apart by a short silence and each sentence by a long one (what the cut of the transcription in the worker
looks for, as in a real voice). The tones survive what queve does to an audio (MP3, FLAC, 16 kHz, cut in pieces and
joined), so the transcription of what the double said, or of a piece of it, gives its text back; another audio (a
recording of the microphone) gives a sentence that says how long it is. ffmpeg encodes and decodes the formats; the
tones and their reading are pure Python.
"""

from __future__ import annotations

import io
import math
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

RATE = 16000
ENGINE_RATE = 24000             # that of Kokoro: of a PCM, which does not say its own, unless another one is asked for
SLOT = 0.05                     # seconds of each character
WORD_GAP = 0.15                 # the silence between words
SENTENCE_GAP = 0.7              # the silence between sentences: longer than the 0.5 s of the cut of the worker
AMPLITUDE = 0.2                 # of each of the two tones, of the full scale
LOW = [700 + 100 * i for i in range(8)]
HIGH = [1800 + 150 * i for i in range(8)]
CHARACTERS = "abcdefghijklmnopqrstuvwxyzáéíóúüñ0123456789.,;:¿?¡!-()%/'\"€@+=*"   # 64 at most
assert len(CHARACTERS) <= len(LOW) * len(HIGH)
FORMATS = {"mp3": "audio/mpeg", "flac": "audio/flac", "wav": "audio/wav", "pcm": "audio/pcm", "opus": "audio/ogg",
           "aac": "audio/aac"}
ENCODERS = {"mp3": ["-f", "mp3", "-c:a", "libmp3lame", "-b:a", "64k"], "flac": ["-f", "flac"],
            "opus": ["-f", "ogg", "-c:a", "libopus", "-b:a", "48k"], "aac": ["-f", "adts", "-c:a", "aac"]}


class NotAudio(Exception):
    pass


def available() -> bool:
    return bool(shutil.which("ffmpeg"))


# -- Saying a text ----------------------------------------------------------------------------------------------------

def samples(text: str, rate: int = RATE) -> list[int]:
    """The text as 16-bit samples at `rate`: its characters in tones, its spaces and its sentences in silence."""
    out: list[int] = []
    n = int(rate * SLOT)
    for sentence in [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]:
        for word in sentence.split():
            for character in word.lower():
                index = CHARACTERS.find(character)
                if index < 0:
                    continue
                low, high = LOW[index // len(HIGH)], HIGH[index % len(HIGH)]
                start = len(out)
                out += [int(32767 * AMPLITUDE * (math.sin(2 * math.pi * low * (start + t) / rate)
                                                 + math.sin(2 * math.pi * high * (start + t) / rate)))
                        for t in range(n)]
            out += [0] * int(rate * WORD_GAP)
        out += [0] * int(rate * (SENTENCE_GAP - WORD_GAP))
    return out or [0] * rate


def wav(values: list[int], rate: int = RATE) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(v.to_bytes(2, "little", signed=True) for v in values))
    return buffer.getvalue()


def speak(text: str, kind: str, rate: int | None = None) -> bytes:
    """The text said in `kind` (one of FORMATS), at the rate that was asked for (sample_rate, as Speaches takes it)."""
    rate = rate or (ENGINE_RATE if kind == "pcm" else RATE)
    values = samples(text, rate)
    if kind == "pcm":
        return b"".join(v.to_bytes(2, "little", signed=True) for v in values)
    if kind == "wav":
        return wav(values, rate)
    # To a file, not to a pipe: ffmpeg goes back to write the length (the STREAMINFO of FLAC), and without it
    # ffprobe gives no duration (queve_common.executors.audio, duration).
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / f"speech.{kind}"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "wav", "-i", "pipe:0", *ENCODERS[kind],
                        str(target)], input=wav(values, rate), capture_output=True, check=True)
        return target.read_bytes()


# -- Reading it back --------------------------------------------------------------------------------------------------

def decode(data: bytes) -> list[float]:
    """Any audio that ffmpeg reads, as samples at RATE between -1 and 1; NotAudio if it is not one."""
    done = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", "pipe:0", "-vn", "-ac", "1", "-ar", str(RATE),
                           "-f", "s16le", "pipe:1"], input=data, capture_output=True)
    if done.returncode != 0 or not done.stdout:
        raise NotAudio(done.stderr.decode(errors="replace")[-300:])
    raw = done.stdout
    return [int.from_bytes(raw[i:i + 2], "little", signed=True) / 32768 for i in range(0, len(raw) - 1, 2)]


def _power(values: list[float], start: int, length: int, frequency: float) -> float:
    coefficient = 2 * math.cos(2 * math.pi * frequency / RATE)
    s1 = s2 = 0.0
    for x in values[start:start + length]:
        s1, s2 = x + coefficient * s1 - s2, s1
    return s1 * s1 + s2 * s2 - coefficient * s1 * s2


def runs(values: list[float], block: int = 160, threshold: float = 0.02) -> list[tuple[int, int]]:
    """The stretches with sound: (first sample, last sample), by blocks of 10 ms."""
    found, start, quiet = [], None, 0
    for i in range(0, len(values), block):
        chunk = values[i:i + block]
        loud = math.sqrt(sum(x * x for x in chunk) / len(chunk)) > threshold
        if loud:
            if start is None:
                start = i
            quiet, end = 0, i + len(chunk)
        elif start is not None:
            quiet += 1
            if quiet > 3:
                found.append((start, end))
                start = None
    if start is not None:
        found.append((start, end))
    return found


def read(values: list[float]) -> list[tuple[float, float, str]]:
    """The words in the tones, with when each one starts and ends: [(start, end, word)]."""
    n, window = int(RATE * SLOT), 512
    words, clear_count, total = [], 0, 0
    for start, end in runs(values):
        count = max(1, round((end - start) / n))
        step = (end - start) / count
        word = ""
        for k in range(count):
            middle = int(start + step * (k + 0.5)) - window // 2
            lows = [_power(values, middle, window, f) for f in LOW]
            highs = [_power(values, middle, window, f) for f in HIGH]
            low, high = max(range(len(LOW)), key=lows.__getitem__), max(range(len(HIGH)), key=highs.__getitem__)
            clear = (lows[low] > 4 * sorted(lows)[-2]) and (highs[high] > 4 * sorted(highs)[-2])
            index = low * len(HIGH) + high
            total += 1
            if clear and index < len(CHARACTERS):
                clear_count += 1
                word += CHARACTERS[index]
        if word:
            words.append((start / RATE, end / RATE, word))
    # Mostly tones of the double, or another audio (a voice, a tone, noise): then nothing.
    return words if total and clear_count >= 0.8 * total else []


def transcribe(data: bytes) -> tuple[str, float, list[tuple[float, float, str]]]:
    """(its text, its seconds, its sentences with their times): the text that the double said in it, or a sentence
    that says how long it is."""
    values = decode(data)
    seconds = len(values) / RATE
    words = read(values)
    if not words:
        return f"[simulado] {seconds:.0f} segundos de audio.", seconds, [(0.0, seconds, "")]
    sentences, current = [], []
    for word in words:
        current.append(word)
        if word[2][-1:] in ".!?":
            sentences.append(current)
            current = []
    if current:
        sentences.append(current)
    timed = [(s[0][0], s[-1][1], " ".join(w[2] for w in s)) for s in sentences]
    timed = [(start, end, text[:1].upper() + text[1:]) for start, end, text in timed]
    timed[0] = (0.0, *timed[0][1:])
    return " ".join(t[2] for t in timed), seconds, timed
