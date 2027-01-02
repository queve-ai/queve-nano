"""The model runs in a child process, one request at a time (docs/design/video-audio.md, 3.2).

The reference code of the models cannot be interrupted in the middle of a clip, so cancelling a
request ends the child process: the GPU is free at once, and a new child loads the model again
(a minute or two) before the next request. If the child dies (out of memory of the host, a crash
of the driver), the request in progress fails as retryable and the next one gets a new child.

With settings.unload, the child also ends after each request, before the request is seen as finished: only the end of
the process gives back all its memory (of the GPU and of the machine), and whoever has the next turn needs it.
"""

from __future__ import annotations

import importlib
import logging
import multiprocessing as mp
import queue
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .base import EngineError, is_oom

log = logging.getLogger("engine.runner")


def load(backend: str, settings):
    """The backend "<module>:<class>" (one of the Spec of its service), with its model loaded."""
    module, cls = backend.split(":")
    return getattr(importlib.import_module(module), cls)(settings)


@dataclass
class Task:
    id: str
    request: dict
    out_dir: Path
    status: str = "queued"          # queued, running, done, failed, cancelled
    progress: float = 0.0
    error: str = ""
    error_kind: str = ""            # invalid, nan, oom, crash, load, internal
    info: dict = field(default_factory=dict)
    created: float = field(default_factory=time.time)
    finished: float | None = None

    @property
    def final(self) -> bool:
        return self.status in ("done", "failed", "cancelled")

    def public(self) -> dict:
        return {"id": self.id, "status": self.status, "progress": round(self.progress, 3),
                "error": self.error or None, "error_kind": self.error_kind or None, "info": self.info}


def _empty_cache() -> None:
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001 - no torch in the simulated backends
        pass


def child_main(backend: str, settings, tasks: mp.Queue, events: mp.Queue) -> None:
    """The child: load the model, then run the requests that arrive, one after the other."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s child %(levelname)s %(message)s")
    try:
        model = load(backend, settings)
    except BaseException as e:  # noqa: BLE001 - reported to the parent, which decides
        # The traceback in the log, for whoever reads it (the benchmarks cut their wait on a load exception).
        log.exception("the model could not be loaded")
        events.put(("load_failed", f"{type(e).__name__}: {e}"[:1000]))
        return
    events.put(("ready",))
    while True:
        item = tasks.get()
        task_id = item["id"]

        def progress(x: float, _id=task_id) -> None:
            events.put(("progress", _id, float(x)))

        events.put(("running", task_id))
        try:
            info = model.generate(item["request"], Path(item["out_dir"]), progress)
            events.put(("done", task_id, info))
        except SystemExit:            # asked to end (a backend with a process of its own handles SIGTERM)
            raise
        except EngineError as e:
            events.put(("failed", task_id, e.kind, str(e)[:1000]))
        except BaseException as e:  # noqa: BLE001
            log.exception("request %s failed", task_id)
            events.put(("failed", task_id, "oom" if is_oom(e) else "internal", f"{type(e).__name__}: {e}"[:1000]))
            if is_oom(e):
                _empty_cache()


class Runner:
    def __init__(self, backend: str, settings):
        self.backend, self.settings = backend, settings
        self.ctx = mp.get_context("spawn")
        self.lock = threading.RLock()
        self.process: mp.Process | None = None
        self.tasks_q: mp.Queue | None = None
        self.events_q: mp.Queue | None = None
        self.ready = False
        self.load_error = ""
        self.current: Task | None = None
        self.generation = 0
        self.stopping = threading.Event()
        self.watcher = threading.Thread(target=self._watch, daemon=True)
        self.watcher.start()

    # The child

    def start(self) -> None:
        with self.lock:
            if self.process is not None and self.process.is_alive():
                return
            self.generation += 1
            self.tasks_q, self.events_q = self.ctx.Queue(), self.ctx.Queue()
            self.ready, self.load_error = False, ""
            self.process = self.ctx.Process(target=child_main, name=f"model-{self.generation}",
                                            args=(self.backend, self.settings, self.tasks_q, self.events_q),
                                            daemon=True)
            self.process.start()
            log.info("child %s started (%s)", self.process.pid, self.backend)

    def _kill(self) -> None:
        """End the child at once (cancellation): the model is lost and loaded again later."""
        with self.lock:
            p = self.process
            self.process, self.ready = None, False
            self.generation += 1
        if p is not None and p.is_alive():
            p.terminate()
            p.join(10)
            if p.is_alive():
                p.kill()
                p.join(5)
            log.info("child %s ended", p.pid)

    # Requests

    def submit(self, task: Task) -> None:
        with self.lock:
            self.start()
            self.current = task
            self.tasks_q.put({"id": task.id, "request": task.request, "out_dir": str(task.out_dir)})

    def cancel(self, task: Task) -> None:
        with self.lock:
            if task.final:
                return
            task.status, task.finished = "cancelled", time.time()
            if self.current is task:
                self.current = None
                self._kill()
                self._stay_loaded()

    def _stay_loaded(self) -> None:
        """After a child that ended by itself or by a cancellation: another one, if the engine keeps its model loaded."""
        if self.settings.preload and not self.settings.unload and not self.load_error:
            self.start()

    def loading(self) -> bool:
        """A child is loading the model: started, alive, not ready and without a load error."""
        with self.lock:
            return (self.process is not None and self.process.is_alive() and not self.ready
                    and not self.load_error)

    def busy(self) -> Task | None:
        with self.lock:
            return self.current if self.current is not None and not self.current.final else None

    # Events of the child

    def _watch(self) -> None:
        while not self.stopping.is_set():
            with self.lock:
                events, generation, process = self.events_q, self.generation, self.process
            if events is None:
                time.sleep(0.2)
                continue
            try:
                event = events.get(timeout=0.5)
            except queue.Empty:
                event = None
            except (EOFError, OSError, ValueError):   # the queue of a child that was ended
                event = None
            with self.lock:
                if generation != self.generation:
                    continue          # an event of a child that is no longer there
                if event is not None:
                    self._apply(event)
                elif process is not None and not process.is_alive():
                    self._child_died(process)

    def _apply(self, event: tuple) -> None:
        kind, task = event[0], self.current
        if kind == "ready":
            self.ready = True
            if self.settings.unload and task is None:      # it can load its model: enough
                self._kill()
        elif kind == "load_failed":
            self.load_error = event[1]
            log.error("the model could not be loaded: %s", event[1])
            if task is not None and not task.final:
                self._finish(task, "failed", "load", f"the model could not be loaded: {event[1]}")
        elif task is None or task.id != event[1] or task.final:
            return
        elif kind == "running":
            task.status = "running"
        elif kind == "progress":
            task.progress = max(task.progress, min(event[2], 1.0))
        elif kind == "done":
            task.info, task.progress = event[2], 1.0
            self._finish(task, "done")
        elif kind == "failed":
            self._finish(task, "failed", event[2], event[3])

    def _finish(self, task: Task, status: str, kind: str = "", error: str = "") -> None:
        if self.settings.unload:
            self._kill()
        task.status, task.error_kind, task.error, task.finished = status, kind, error, time.time()
        if self.current is task:
            self.current = None

    def _child_died(self, process) -> None:
        log.error("child %s died (exit code %s)", process.pid, process.exitcode)
        self.process, self.ready = None, False
        task = self.current
        if task is not None and not task.final:
            self._finish(task, "failed", "crash", f"the model process ended (exit code {process.exitcode})")
        self._stay_loaded()

    def close(self) -> None:
        self.stopping.set()
        self._kill()
