"""For the tests of the pieces that mark (the executors of the media, the GPU services, the marking proxy): a signer of
tests, made once per session, in the environment as a deployment gives it (queve_common.marking); and the doubles of the
tools of the watermark, so that the tests need neither the weights nor audiowmark (the real ones: scripts/watermark.sh,
and the layer unit, in worker/tests/test_watermark_tools.py)."""

from __future__ import annotations

import os
from pathlib import Path

from . import reset


def use_test_signer(folder: Path) -> Path:
    """A chain of tests in `folder` (made if it is not there), in the environment of this process; the root, the
    anchor with which the tests check what is marked. Without the watermark: with it, use_test_watermark after it."""
    from .certs import make_test_chain

    if not (folder / "chain.pem").is_file():
        make_test_chain(folder)
    os.environ.update(CONTENT_MARKING_ENABLED="true", CONTENT_SIGNING_DIR=str(folder), CONTENT_WATERMARK_ENABLED="false")
    for name in ("CONTENT_SIGNING_CHAIN", "CONTENT_SIGNING_KEY", "CONTENT_SIGNING_TSA_URL", "CONTENT_SIGNING_TSA_SECONDS",
                 "CONTENT_SIGNING_TSA_ROOTS"):
        os.environ.pop(name, None)
    reset()
    return folder / "root.pem"


def use_test_authority(folder: Path):
    """A time-stamping authority of tests (tsa_double.py; it needs openssl), listening in this process and asked for the
    stamp of every signature from now on; its server."""
    import base64
    import threading

    from . import tsa_double

    server = tsa_double.Server(("127.0.0.1", 0), tsa_double.make(folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(CONTENT_SIGNING_TSA_URL=f"http://127.0.0.1:{server.server_port}/",
                      CONTENT_SIGNING_TSA_ROOTS=base64.b64encode((folder / "root.pem").read_bytes()).decode())
    reset()
    return server


# -- The doubles of the tools of the watermark ----------------------------------------------------------------------------
#
# Marks that are easy to put and to find, through the same formats as the real ones: a chequered pattern in a picture and
# a tone in an audio. They stand being encoded again, not being cut.

PATTERN = 0.05                      # how much the pattern changes a point, of the range from -1 to 1
SPEECH_TONE, MUSIC_TONE = 3500, 5000
TONE = 0.02


def _chequers(size: int):
    import numpy as np

    cells = np.arange(size) * 32 // size % 2 * 2 - 1
    return (cells[:, None] * cells[None]).astype(np.float32) * PATTERN


def _tone(samples, rate: int, frequency: int) -> float:
    """How loud a frequency is in some samples: the height of its wave."""
    import numpy as np

    if not len(samples):
        return 0.0
    turns = np.exp(-2j * np.pi * frequency * np.arange(len(samples)) / rate)
    return float(2 * abs((samples * turns).mean()))


def use_test_watermark(folder: Path) -> None:
    """The watermark on in this process, with the doubles of its tools, whose files (empty) are left in `folder`."""
    import numpy as np

    from . import watermark
    from .watermark import media, tools

    folder.mkdir(parents=True, exist_ok=True)
    for file in watermark.FILES.values():
        (folder / file).touch()
    os.environ.update(CONTENT_WATERMARK_ENABLED="true", WATERMARK_DIR=str(folder),
                      WATERMARK_TOOLS=" ".join(watermark.FILES))

    def image_mark(picture):
        watermark.path_of("image")
        return np.repeat(_chequers(len(picture))[..., None], 3, axis=2)

    def image_read(picture):
        found = float((picture.mean(axis=2) * _chequers(len(picture))).mean()) / PATTERN ** 2
        return (tools.IMAGE_BITS * 2 - 1) * (1 if found > 0.4 else -1)

    def speech_mark(samples, state):
        at = np.arange(len(samples)) + state["at"]
        return (TONE * np.sin(2 * np.pi * SPEECH_TONE * at / watermark.RATE)).astype(np.float32), {
            "at": state["at"] + len(samples)}

    def speech_start():
        watermark.path_of("speech")
        return {"at": 0}

    def speech_read(samples):
        there = _tone(samples, watermark.RATE, SPEECH_TONE) > TONE / 2
        return (1.0, 0, 1.0) if there else (0.0, 8, 0.0)

    def music_mark(source, target):
        watermark.path_of("music")
        samples, rate = media.decode(source.read_bytes(), "audio/wav")
        tone = TONE * np.sin(2 * np.pi * MUSIC_TONE * np.arange(len(samples)) / rate)
        target.write_bytes(media.encode(samples + tone[:, None].astype(np.float32), rate, "audio/wav"))

    def music_read(source):
        samples, rate = media.decode(source.read_bytes(), "audio/wav")
        return 0 if _tone(samples.mean(axis=1), rate, MUSIC_TONE) > TONE / 2 else 60

    for double in (image_mark, image_read, speech_mark, speech_start, speech_read, music_mark, music_read):
        setattr(tools, double.__name__, double)
