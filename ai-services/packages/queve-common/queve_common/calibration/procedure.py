"""The calibration of a load, from a clean GPU to what it can do (docs/design/runner-placement.md, 3.1):

    0. the GPU clean     nothing in its GPUs before it starts
    1. the start         the engine ready within its time; the peak of memory, the memory once ready, the RAM left
    2. the KV cache      its tokens and the context of a request
    3. the smoke test    right answers, with the options that it is served with
    4. the speed         one user; the first token with the inputs of a RAG and of a document; the ladder with the SLO

in that order, stopping at the first that fails. **Whole**, or only a **confirmation** if the known table has what this GPU
does with this load (`expected`): the ladder only up to what is known and one step more. If what comes out is further than
the tolerance from what is known, the ladder is done once more, the lowest of the two counts, and it says so (`drift`).
The **stability** is apart (GR14): hours of chat and RAG at the generations that the load was accepted with.

run(spec, rig, stop) never raises. What it needs of the machine is the `rig` that it is given:

    clean() -> str              why the GPUs of the load are not free; "" if they are
    start(halt) -> Endpoint     starts the engine and waits until it is ready; Failed with why
    alive() -> bool             whether the engine is still running
    sample() -> Sample          the memory in use now
    log() -> str                the log of the engine
    stop() -> str               stops the engine and waits until the GPUs are free: why they are not, "" if they are
    disk_mb_s() -> float|None   how fast the weights are read (optional)

**It is bounded:** by the time of the spec, by `stop`, and by the RAM of the machine: below its floor, the engine is stopped at
once, before the kernel kills something of others (it did, on a machine with unified memory). **And it leaves the GPU as it
found it:** unless the load is accepted and it is told to keep it (`keep`), the engine is stopped and the GPU, checked."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ..texts import Texts
from . import engine, ladder, smoke
from .client import Endpoint, Halt, Halted, Prompts, Reply, ask
from .ladder import Slo

t = Texts(Path(__file__).resolve().parents[1])

ACCEPTED, REJECTED, INTERRUPTED = "accepted", "rejected", "interrupted"
FULL, CONFIRM, STABILITY = "full", "confirm", "stability"
MAX_EVIDENCE = 4_000
# The stability is judged by stretches: one that does not meet the SLO ends it.
STRETCH_SECONDS = 600


class Failed(Exception):
    """The engine does not start, or does not get ready: why."""


@dataclass(frozen=True)
class Sample:
    gpu_gb: float | None = None        # in use in its GPUs, by this load (they were free)
    host_free_gb: float | None = None  # the RAM that the machine has left


@dataclass(frozen=True)
class Spec:
    """What to calibrate and how: queve says it with the plan (portal/jobs/runners/calibrations.py, spec_of)."""
    mode: str = FULL
    server: str = "vllm"               # vllm, llamacpp…: who tells its tests
    options: dict = field(default_factory=dict)
    tools: bool = False                # whether the load is served with tools
    about: dict = field(default_factory=dict)       # modelo, formato, motor, gpus: of its measures
    slo: Slo = field(default_factory=Slo)
    expected: dict = field(default_factory=dict)    # what is known: generations, tok_s
    tolerance: float = 0.25
    step_seconds: float = 60
    output_tokens: int = 256
    limit_seconds: float = 2_700       # from the clean GPU to the end
    gpu_memory_gb: float | None = None # that of its GPUs: the peak has to leave gpu_margin_gb of it
    gpu_margin_gb: float = 0.5
    host_free_gb: float = 1            # the RAM that the machine must keep
    generations: int = 0               # stability: at a time
    stability_seconds: float = 0
    keep: bool = False                 # accepted: leave the engine running

    @classmethod
    def of(cls, data: dict) -> "Spec":
        """From JSON; what is not known is left out."""
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__ and v is not None}
        if "slo" in known:
            known["slo"] = Slo(**{k: v for k, v in known["slo"].items() if k in Slo.__dataclass_fields__})
        return cls(**known)


class _Watch:
    """Looks at the memory while the calibration lasts, and stops the engine when it has to end: what is blocked in a read
    of the engine would not notice by itself."""

    def __init__(self, rig, halt: Halt, floor_gb: float, every: float):
        self.rig, self.halt, self.floor, self.every = rig, halt, floor_gb, every
        self.peak: float | None = None
        self.last: float | None = None
        self.host_free: float | None = None
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._run, name="calibration-watch", daemon=True)

    def look(self) -> None:
        seen = self.rig.sample()
        if seen.gpu_gb is not None:
            self.last = seen.gpu_gb
            self.peak = max(self.peak or 0, seen.gpu_gb)
        if seen.host_free_gb is not None:
            self.host_free = min(seen.host_free_gb, self.host_free if self.host_free is not None else seen.host_free_gb)
            if seen.host_free_gb < self.floor:
                self.halt.abort(t("the machine has {0} GB of RAM left, less than the {1} that it has to keep",
                                  f"{seen.host_free_gb:.1f}", f"{self.floor:g}"))

    def _run(self) -> None:
        while not self.done.wait(self.every):
            self.look()
            if self.halt.over():
                self.rig.stop()
                return

    def __enter__(self):
        self.look()
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.done.set()
        self.thread.join()


class _Refused(Exception):
    pass


class _Run:
    def __init__(self, spec: Spec, rig, halt: Halt):
        self.spec, self.rig, self.halt = spec, rig, halt
        self.stage = "gpu"
        self.found: dict = {"steps": [], "measures": [], "generations": 0}
        self.evidence: list[dict] = []

    # What it leaves written

    def measure(self, service: str, metric: str, value, unit: str, condition: str = "") -> None:
        if value is None:
            return
        about = {"modelo": "", "formato": "", "motor": self.spec.server, "gpus": 1, **self.spec.about}
        self.found["measures"].append({
            "modelo": about["modelo"], "servicio": service, "metrica": metric, "valor": round(value, 3), "unidad": unit,
            "formato": about["formato"], "motor": about["motor"], "gpus": about["gpus"], "condicion": condition[:200],
            "fecha": date.today().isoformat()})

    def keep(self, profile: str, users: int, reply: Reply) -> None:
        if len(self.evidence) < MAX_EVIDENCE:
            speed = reply.tok_s
            self.evidence.append({
                "flujo": profile, "peldano": users, "t_inicio": round(reply.started, 3),
                "ttft_s": round(reply.first_token_s, 3) if reply.first_token_s is not None else None,
                "duracion_s": round(reply.seconds, 3), "tokens_entrada": reply.prompt_tokens, "tokens_salida": reply.tokens,
                "tok_s": round(speed, 2) if speed else None, "error": reply.error or None})

    # The tests

    def run(self, watch: _Watch) -> None:
        spec, halt = self.spec, self.halt
        self.stage = "start"
        began = time.monotonic()
        endpoint = self.rig.start(halt)
        halt.check()
        watch.look()
        self.found["start_seconds"] = round(time.monotonic() - began, 1)
        self.measure("arranque", "arranque_s", self.found["start_seconds"], "s", t("until its ready route answers"))
        self._memory(watch)
        if spec.server in smoke.LLM_SERVERS:
            context, kv = engine.describe(spec.server, endpoint, spec.options, self.rig.log())
            self.found.update(context=context or None, kv_tokens=kv or None)
            self.measure("chat", "kv_tokens", kv or None, "tokens", t("a window of {0}", context) if context else "")
        self.stage = "smoke"
        if why := smoke.test(spec.server, spec.options, endpoint, halt, spec.tools):
            halt.check()
            raise _Refused(t("the smoke test failed: {0}", why))
        if spec.server in smoke.LLM_SERVERS and spec.options.get("runner") != "pooling":
            self._speed(endpoint)
        halt.check()
        watch.look()
        self.stage = "memory"
        self._memory(watch)          # the peak may come with the load
        self.found["steady_gb"] = round(watch.last, 2) if watch.last is not None else None
        if not self.rig.alive():
            raise _Refused(t("the engine ended during the calibration"))

    def _memory(self, watch: _Watch) -> None:
        spec = self.spec
        if watch.peak is not None:
            self.found["peak_gb"] = round(watch.peak, 2)
            if spec.gpu_memory_gb and watch.peak + spec.gpu_margin_gb > spec.gpu_memory_gb:
                raise _Refused(t("it takes {0} GB of the {1} of the GPU: it does not leave its margin",
                                 f"{watch.peak:.1f}", f"{spec.gpu_memory_gb:.1f}"))
        if watch.host_free is not None:
            self.found["host_free_gb"] = round(watch.host_free, 1)

    def _speed(self, endpoint: Endpoint) -> None:
        spec, halt = self.spec, self.halt
        self.stage = "speed"
        try:
            prompts = Prompts.measured(endpoint, halt)
        except (OSError, ValueError) as e:
            halt.check()
            raise _Refused(t("it does not answer a simple request: {0}", e)) from None
        context = self.found.get("context") or 0
        ask(endpoint, prompts.of(ladder.CHAT_TOKENS), 16, halt)       # the first ones compile: they do not count
        halt.check()

        def step(users: int, seconds: float = spec.step_seconds, rag_every: int = 0) -> dict:
            if not self.rig.alive():
                raise _Refused(t("the engine ended during the calibration"))
            row = ladder.step(endpoint, prompts, users, seconds, spec.output_tokens, spec.slo, halt, self.keep, rag_every)
            self.found["steps"].append(row)
            return row

        rag_fits = context >= ladder.RAG_TOKENS + spec.output_tokens
        if spec.mode == STABILITY:
            self.stage = "stability"
            self._stability(step, 3 if rag_fits and spec.generations >= 3 else 0)
            return
        if rag_fits:
            self._first_token(endpoint, prompts, "rag", "ttft_rag_1", ladder.RAG_TOKENS)
        if spec.mode == FULL and context >= ladder.DOCUMENT_TOKENS + spec.output_tokens:
            self._first_token(endpoint, prompts, "documentos", "ttft_documento_1", ladder.DOCUMENT_TOKENS)
        self.stage = "ladder"
        known = int(spec.expected.get("generations") or 0)

        def once() -> tuple[int, list[dict]]:
            if spec.mode == CONFIRM and known:
                return ladder.confirm(known, step)
            return ladder.climb(ladder.STEPS, step)

        best, rows = once()
        far = self._far(best, rows)
        if far and best:
            again, more = once()
            if again <= best:
                best, rows = again, more
            still = self._far(best, rows)
            self.found.update(repeated=True, drift=still)
        if not best:
            raise _Refused(t("it does not meet the SLO even with one generation: {0}", rows[-1].get('reason', '')))
        self.found["generations"] = best
        one, top = rows[0], max((r for r in rows if r["ok"]), key=lambda r: r["users"])
        condition = t("inputs of ~{0} tokens, {1} of output, without pauses", ladder.CHAT_TOKENS, spec.output_tokens)
        self.measure("chat", "tok_s_1", one.get("tok_s_p50"), "tok/s", condition)
        self.measure("chat", "ttft_1", one.get("first_token_p90"), "s", condition)
        self.measure("chat", "usuarios_slo", best, "usuarios",
                     condition + (t("; not tried with more than {0}", best) if rows[-1]["ok"] else ""))
        self.measure("chat", "tok_s_total", top.get("total_tok_s"), "tok/s", t("with {0} at once", top['users']))

    def _first_token(self, endpoint: Endpoint, prompts: Prompts, service: str, metric: str, tokens: int) -> None:
        reply = ask(endpoint, prompts.of(tokens), 16, self.halt)
        self.halt.check()
        self.keep(service, 1, reply)
        if reply.error:
            raise _Refused(t("it fails with an input of {0} tokens: {1}", tokens, reply.error))
        self.measure(service, metric, reply.first_token_s, "s", t("a request of {0} tokens", reply.prompt_tokens or tokens))

    def _far(self, best: int, rows: list[dict]) -> str:
        """What is further from what is known than the tolerance, for better or for worse; "" if nothing is."""
        known, speed = self.spec.expected.get("generations"), self.spec.expected.get("tok_s")
        if known and best < known:
            return t("{0} generations at once, and {1} are known", best, f"{known:g}")
        now = rows[0].get("tok_s_p50") if rows else None
        if speed and now and abs(now - speed) > self.spec.tolerance * speed:
            return t("{0} tok/s with one user, and {1} are known", f"{now:g}", f"{speed:g}")
        return ""

    def _stability(self, step, rag_every: int) -> None:
        spec = self.spec
        ends = time.monotonic() + spec.stability_seconds
        done = 0
        while time.monotonic() < ends:
            row = step(max(spec.generations, 1), min(STRETCH_SECONDS, max(ends - time.monotonic(), 0.1)), rag_every)
            if not row["ok"]:
                raise _Refused(t("it stopped meeting it in stretch {0}: {1}", done + 1, row['reason']))
            done += 1
        self.found["generations"] = spec.generations
        self.measure("chat", "estabilidad_h", spec.stability_seconds / 3600, "h",
                     t("{0} generations at once", spec.generations) + (t(", one in three of RAG") if rag_every else ""))


def run(spec: Spec, rig, stop: threading.Event | None = None, sample_seconds: float = 0.5) -> dict:
    """The calibration, whole: what it found (JSON), with its outcome (accepted, rejected with its stage and its reason, or
    interrupted) and whether the GPU was left clean."""
    halt = Halt(stop, spec.limit_seconds + (spec.stability_seconds if spec.mode == STABILITY else 0))
    this = _Run(spec, rig, halt)
    began = time.monotonic()
    outcome, reason, started = REJECTED, "", False
    try:
        if why := rig.clean():
            raise _Refused(why)
        if (read := getattr(rig, "disk_mb_s", None)) is not None:
            this.measure("arranque", "lectura_disco_mb_s", read(), "MB/s", t("sequential read of the weights or of the bundle"))
        halt.check()
        with _Watch(rig, halt, spec.host_free_gb, sample_seconds) as watch:
            started = True
            try:
                this.run(watch)
            finally:
                this.found.setdefault("peak_gb", round(watch.peak, 2) if watch.peak is not None else None)
        halt.check()
        this.measure("arranque", "memoria_pico_gb", this.found.get("peak_gb"), "GB", t("when loading and under load"))
        this.measure("chat", "memoria_gb", this.found.get("steady_gb"), "GB", t("with the model loaded"))
        outcome, this.stage = ACCEPTED, ""
    except (_Refused, Failed, Halted) as e:
        reason = str(e)
    except Exception as e:  # noqa: BLE001  (whatever it is, it ends with its reason and the GPU clean)
        reason = f"{type(e).__name__}: {e}"
    if outcome == REJECTED and halt.over():
        # What failed did so because it was being stopped: that is the reason.
        outcome, reason = (INTERRUPTED if halt.interrupted and not halt.reason else REJECTED,
                           halt.reason or (t("interrupted") if halt.interrupted else t("it did not end in time")))
    left = ""
    if started and not (outcome == ACCEPTED and spec.keep):
        left = rig.stop()
    return {"outcome": outcome, "mode": spec.mode, "stage": this.stage, "reason": reason[:300],
            "seconds": round(time.monotonic() - began, 1), "clean": not left, **({"left": left} if left else {}),
            **this.found, "evidence": this.evidence}
