"""The tools of the watermarks (docs/design/content-marking.md, 3.2), as they are: TrustMark and AudioSeal with ONNX Runtime,
and audiowmark as a program. What they get and give are arrays; the formats, in media.py."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

import numpy as np

from . import path_of

# What each one says of queve, in the bits that it has.
# TrustMark: the 100 bits of its packet with the 40 of «queve» in ASCII, its code for 8 wrong bits (BCH_SUPER) and its
# version, as its own library writes them (datalayer.py): any reader of TrustMark P reads «queve» in it.
IMAGE_BITS = np.array([int(b) for b in "0111000101110101011001010111011001100101"
                       "00100011100111101011111011001111000001101101000010010010" "0000"], dtype=np.float32)
# AudioSeal: 16 bits, «QV». audiowmark: 128, sixteen letters.
SPEECH_BITS = np.array([int(b) for b in format(int.from_bytes(b"QV", "big"), "016b")], dtype=np.int64)
MUSIC_BITS = b"queve-content-ai".hex()

IMAGE_SIZE, IMAGE_CHECK_SIZE = 256, 224
# The strength of the variant P in its library.
IMAGE_STRENGTH = 1.25
FRAME = 320             # the samples of a frame of AudioSeal

_lock = threading.Lock()
_sessions: dict = {}


def threads() -> int:
    return int(os.environ.get("WATERMARK_THREADS") or min(4, os.cpu_count() or 1))


def session(tool: str):
    with _lock:
        if tool not in _sessions:
            path = path_of(tool)
            import onnxruntime

            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = threads()
            # The threads wait for work asleep: the machine is shared with the rest of queve.
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            _sessions[tool] = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        return _sessions[tool]


def _states(model) -> dict:
    return {i.name: np.zeros(i.shape, np.float32) for i in model.get_inputs() if i.name.startswith("state")}


# -- TrustMark: images -------------------------------------------------------------------------------------------------

def image_mark(picture: np.ndarray) -> np.ndarray:
    """What to add to a picture [256, 256, 3], from -1 to 1, for it to carry the mark."""
    model = session("image")
    cover = picture.transpose(2, 0, 1)[None].astype(np.float32)
    names = [i.name for i in model.get_inputs()]
    made = np.clip(model.run(None, dict(zip(names, (cover, IMAGE_BITS[None]))))[0], -1, 1) - cover
    made -= made.mean(axis=(2, 3), keepdims=True)           # no change of colour
    return made[0].transpose(1, 2, 0) * IMAGE_STRENGTH


def image_read(picture: np.ndarray) -> np.ndarray:
    """What a picture [224, 224, 3], from -1 to 1, says in each bit: positive, 1; negative, 0."""
    model = session("image-check")
    return model.run(None, {model.get_inputs()[0].name: picture.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]


# -- AudioSeal: speech -------------------------------------------------------------------------------------------------

def speech_start() -> dict:
    return _states(session("speech"))


def speech_mark(samples: np.ndarray, state: dict) -> tuple[np.ndarray, dict]:
    """What to add to some samples at 24 kHz (whole frames of FRAME) after those of the state; and the next state."""
    model = session("speech")
    made, *left = model.run(None, {"audio": samples[None, None].astype(np.float32), "message": SPEECH_BITS, **state})
    return made[0, 0], dict(zip(state, left))


def speech_read(samples: np.ndarray) -> tuple[float, int, float]:
    """The part of some samples that is marked, from 0 to 1; how many bits of its message are not those of queve; and how
    sure it is of them, some 0.05 when the samples do not start where a frame of the mark does, and more than 0.5 if so."""
    model = session("speech-check")
    samples = np.pad(samples, (0, -len(samples) % FRAME)).astype(np.float32)
    said = model.run(["result"], {"audio": samples[None, None], **_states(model)})[0][0]
    bits = said[2:].mean(axis=1)
    return float((said[1] > said[0]).mean()), int(((bits > 0) != (SPEECH_BITS > 0)).sum()), float(np.abs(bits).mean())


# -- audiowmark: music -------------------------------------------------------------------------------------------------

def _audiowmark(*args: str) -> str:
    done = subprocess.run([str(path_of("music")), *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"audiowmark {args[0]}: {done.stderr.strip()[-300:]}")
    return done.stdout


def music_mark(source: Path, target: Path) -> None:
    """A WAV with the mark, in another one of its same rate, channels and depth."""
    _audiowmark("add", str(source), str(target), MUSIC_BITS)


def music_read(source: Path) -> int:
    """How many bits of the best message that a WAV carries are not those of queve, of 128; some 50 in one without mark."""
    said = [line.split()[2] for line in _audiowmark("get", str(source)).splitlines() if line.startswith("pattern")]
    return min(((int(m, 16) ^ int(MUSIC_BITS, 16)).bit_count() for m in said), default=128)
