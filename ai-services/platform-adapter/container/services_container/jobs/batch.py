"""The part that asks a model (batch.run): its input, one request in each line, as in the Batch API; its output, the answer of each one in
its line, as the executor of queve writes it (worker/executors/calls/steps.py), which is what the hooks of the services read.

They are normal requests, a few at once, and not a batch of queve-nano: that one may wait for hours to start, is only known by asking
again and again, and keeps what the person wrote unsealed for days (docs/design/platform-adapter.md, 9.3).

The answer of each line is kept, sealed, as soon as it comes. So a restart repeats only what had not been answered: a request that was in
the middle is asked again, and its platform may have charged both."""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
from collections.abc import Callable, Iterator

from django.db import connection
from django.db.models import F
from queve_common.spool import Spool

from .. import texts
from .models import Part
from .paying import Ended, Later, Models, Payer
from .store import Store, blocks_of

log = logging.getLogger("queve.services")

# Without an answer, each line is tried again, more and more slowly, for so long.
FIRST, LONGEST, PATIENCE = 2.0, 60.0, 6 * 3600
MEMORY = 4 * 1024 * 1024
AUDIO_FORMATS = {"audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/ogg": "opus", "audio/opus": "opus",
                 "audio/flac": "flac", "audio/aac": "aac"}


class Stopped(Exception):
    """Nothing else is asked: the job was cancelled, or the process ends."""


class Lines:
    """The requests of the input of a part, read when each one is asked."""

    def __init__(self, source):
        self._spool = Spool(MEMORY)
        for block in blocks_of(source):
            self._spool.write(block)
        self.starts: list[int] = []
        at = 0
        while at < self._spool.size:
            raw, end = self._line_at(at)
            follows = sum(int(f["size"]) for f in json.loads(raw).get("files") or ()) if raw.strip() else 0
            if raw.strip():
                self.starts.append(at)
            at = end + 1 + follows

    def _line_at(self, start: int) -> tuple[bytes, int]:
        end = self._spool.find(b"\n", start)
        end = self._spool.size if end < 0 else end
        return self._spool.read_at(start, end - start), end

    def line(self, n: int) -> tuple[dict, list]:
        """A request and its files, as httpx sends them: their content follows its line."""
        raw, end = self._line_at(self.starts[n])
        found, at, files = json.loads(raw), end + 1, []
        for f in found.get("files") or ():
            files.append((f["field"], (f["name"], self._spool.section(at, at + int(f["size"])), f["content_type"])))
            at += int(f["size"])
        return found, files

    def close(self) -> None:
        self._spool.close()


def body_of(route: str, content_type: str, data: bytes):
    """The answer of a model as JSON: its own, or that of a voice in base64 with its format."""
    kind = content_type.split(";")[0].strip().lower()
    if kind.endswith("json") or data[:1] in (b"{", b"["):
        try:
            return json.loads(data or b"null")
        except ValueError:
            return {"error": {"message": data.decode(errors="replace")[:500]}}
    if route == "audio/speech" or kind.startswith("audio/"):
        return {"audio": {"data": base64.b64encode(data).decode(), "format": AUDIO_FORMATS.get(kind, kind[6:] or "mp3")}}
    if kind.startswith("text/"):
        return {"text": data.decode(errors="replace")}
    return {"data": base64.b64encode(data).decode(), "content_type": kind}


def record_of(part_id: int, n: int, line: dict, status: int, body) -> dict:
    error = None
    if status >= 400:
        said = body.get("error") if isinstance(body, dict) else None
        error = {"code": "request_failed", "message": (said.get("message") if isinstance(said, dict) else None) or f"HTTP {status}"}
    return {"id": f"batch_req_{part_id}_{n}", "custom_id": line["custom_id"],
            "response": {"status_code": status, "request_id": f"req_{part_id}_{n}", "body": body}, "error": error}


class Batch:
    """A part of batch.run while it runs."""

    def __init__(self, part: Part, store: Store, models: Models, payer: Payer, stopped: Callable[[], bool], at_once: int):
        self.part, self.job = part, part.job
        self._store, self._models, self._payer, self._stopped, self._at_once = store, models, payer, stopped, at_once
        self._folder = folder_of(store, part)
        self._failure: Exception | None = None
        self._end = threading.Event()

    def run(self) -> tuple[str, dict]:
        """Its output and what it used. Ended, if the job cannot go on; Stopped, if it is not to."""
        with self._store.open(f"{self._store.of_job(self.job)}/{self.part.input}") as source:
            lines = Lines(source)
        try:
            answered = {int(name) for name in self._store.names(self._folder)}
            todo = iter([n for n in range(len(lines.starts)) if n not in answered])
            Part.objects.filter(pk=self.part.pk).update(lines=len(lines.starts), lines_done=len(answered))
            lock = threading.Lock()

            def work() -> None:
                try:
                    while not self._end.is_set():
                        with lock:
                            n = next(todo, None)
                        if n is None:
                            return
                        self._line(lines, n)
                except Exception as e:  # noqa: BLE001 - said by the thread of the part, below
                    self._failure = self._failure or e
                    self._end.set()
                finally:
                    connection.close()

            threads = [threading.Thread(target=work, daemon=True) for _ in range(min(self._at_once, max(len(lines.starts) - len(answered), 0)))]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            if self._failure:
                raise self._failure
            return joined(self._store, self.part, len(lines.starts))
        finally:
            lines.close()

    def _go_on(self) -> None:
        if self._end.is_set() or self._stopped():
            raise Stopped

    def _line(self, lines: Lines, n: int) -> None:
        line, files = lines.line(n)
        route = str(line.get("url", "")).removeprefix("/v1/")
        since, wait = time.monotonic(), FIRST
        while True:
            body = self._models.body(route, line.get("body") or {}, self.job.now)
            sent = {"data": {k: v if isinstance(v, str | list) else json.dumps(v) for k, v in body.items()}, "files": files} if files else {"json": body}
            try:
                with self._models.turn(self._go_on), self._models.ask(self._payer, route, **sent) as found:
                    status, answer = found.status_code, body_of(route, found.headers.get("Content-Type", ""), found.read())
                break
            except Later as e:
                if time.monotonic() - since > PATIENCE:
                    raise Ended(texts.WORK_UNANSWERED, "unavailable") from None
                self._sleep(max(e.seconds, wait))
                wait = min(wait * 2, LONGEST)
            for _, (_, content, _) in files:
                content.seek(0)
        record = json.dumps(record_of(self.part.pk, n, line, status, answer), ensure_ascii=False).encode() + b"\n"
        self._store.write(self.job, f"{self._folder}/{n}", [record], counted=False)
        Part.objects.filter(pk=self.part.pk).update(lines_done=F("lines_done") + 1)

    def _sleep(self, seconds: float) -> None:
        until = time.monotonic() + seconds
        while (left := until - time.monotonic()) > 0:
            self._go_on()
            self._end.wait(min(left, 1))


def folder_of(store: Store, part: Part) -> str:
    """Where the answers of a part are kept until it is whole."""
    return f"{store.of_job(part.job)}/lines/{part.pk}"


def joined(store: Store, part: Part, count: int) -> tuple[str, dict]:
    """The answers in the order of their requests, in one file, and the sum of what they used."""
    usage, folder = {"input_tokens": 0, "output_tokens": 0, "completed": 0, "failed": 0}, folder_of(store, part)

    def records() -> Iterator[bytes]:
        for n in range(count):
            record = store.read(f"{folder}/{n}")
            found = json.loads(record)
            usage["failed" if found["error"] else "completed"] += 1
            body = found["response"]["body"]
            said = body.get("usage") if isinstance(body, dict) else None
            if isinstance(said, dict):
                usage["input_tokens"] += int(said.get("prompt_tokens") or said.get("input_tokens") or said.get("total_tokens") or 0)
                usage["output_tokens"] += int(said.get("completion_tokens") or said.get("output_tokens") or 0)
            yield record

    name = output_of(part)
    store.write(part.job, f"{store.of_job(part.job)}/{name}", records())
    store.delete(folder)
    return name, usage


def output_of(part: Part) -> str:
    return f"parts/{part.seq:05d}.out"
