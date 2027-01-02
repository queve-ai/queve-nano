"""HeartMuLa-oss-3B in Q8_0 with audio.cpp (docs/design/video-audio.md, 3.3): one run of its command line for each piece,
so that nothing of it stays in the GPU between pieces. Its own server is not used: it has no key, takes no
cancellation and keeps the model loaded. The tags and the lyrics go in a file, never in the arguments, which any
process of the machine may read.

HeartMuLa needs some lyrics: an instrumental gets section marks without words (HEARTMULA_INSTRUMENTAL_LYRICS)."""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import wave
from array import array
from pathlib import Path

from queve_common.engines import EngineError

# Far above the longest piece (120 s in less than a minute on a classroom GPU): a run that hangs does not hold the slot.
TIMEOUT = 1800
# The highest sample of what is silence, of 32767.
SILENCE = 3


def _ended(*_) -> None:
    sys.exit(143)


class AudioCppMusic:
    task = "music"

    def __init__(self, settings):
        self.options, self.model = settings.options, Path(settings.models.get("heartmula") or "")
        if not self.model.is_file():
            raise RuntimeError(f"the weights of HeartMuLa are not at {str(self.model)!r} (ENGINE_MODEL_HEARTMULA)")
        found = self.run("--list-devices", "--json")
        if not any(d.get("backend") == "cuda" for d in json.loads(found[found.index("{"):])["devices"]):
            raise RuntimeError("audio.cpp sees no GPU with CUDA")

    def run(self, *args: str) -> str:
        """audiocpp_cli with those arguments: what it writes, or its error. A cancellation (SIGTERM to this process,
        queve_common.engines.runner) ends it too, and waits for its end."""
        cli = Path(self.options["audiocpp_cli"])
        signal.signal(signal.SIGTERM, _ended)
        done = subprocess.run([str(cli), *args], cwd=cli.parent, capture_output=True, text=True, errors="replace",
                              timeout=TIMEOUT)
        if done.returncode == 0:
            return done.stdout
        said = (done.stderr.strip().splitlines() or [""])[-1][:300]
        if "failed to allocate" in done.stderr or "out of memory" in done.stderr:
            raise MemoryError(f"out of memory: {said}")
        raise RuntimeError(f"audio.cpp ended with {done.returncode}: {said}")

    def generate(self, request: dict, out_dir: Path, progress) -> dict:
        lyrics = request.get("lyrics", "").strip() or self.options["heartmula_instrumental_lyrics"]
        asked = out_dir / "request.json"
        asked.write_text(json.dumps([{"id": "music", "lyrics": lyrics, "duration_sec": request["seconds"], "seed": request["seed"],
                                      "options": {"tags": request["tags"].strip(), "temperature": self.options["heartmula_temperature"],
                                                  "top_k": self.options["heartmula_topk"],
                                                  "guidance_scale": self.options["heartmula_cfg_scale"]}}]), encoding="utf-8")
        self.run("--task", "gen", "--family", "heartmula", "--model", str(self.model), "--backend", "cuda",
                 "--request-sequence", str(asked), "--out-dir", str(out_dir))
        out = out_dir / "music.wav"
        if not out.exists():
            raise RuntimeError("audio.cpp wrote no music")
        with wave.open(str(out)) as piece:
            frames, rate, width = piece.getnframes(), piece.getframerate(), piece.getsampwidth()
            samples = array("h", piece.readframes(frames)) if width == 2 else array("h")
        if width != 2:
            raise RuntimeError(f"audio.cpp wrote samples of {width} bytes, not of 2")
        if not samples or max(max(samples), -min(samples)) <= SILENCE:
            raise EngineError("nan", "the model produced silence")
        return {"file": out.name, "seconds": round(frames / rate, 3), "seed": request["seed"]}
