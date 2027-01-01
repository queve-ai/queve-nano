"""What a job does when one of its parts ends: queve_common.jobs decides it, as in queve, and asks here the hooks of its type, which are in
this process (queve_service.hooks), and what it keeps of the job.

One event of a job at a time. Its hooks may take long, and read and write files of the job, so there is no transaction open meanwhile:
what they answer is kept in memory and written at once at the end, together with that its service already knows it. If the process dies in
between, the event is told again, as the contract says that may happen. And if the job was cancelled meanwhile, nothing is written."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING

from django.db import transaction
from queve_common import jobs as sdk
from queve_service import web
from queve_service.connection import DELIVERY, TOKEN
from queve_service.errors import QueveError

from . import calls
from .models import Job, Part
from .store import check_name

if TYPE_CHECKING:
    from .work import Work

log = logging.getLogger("queve.services")


def call(service: str, path: str, body: dict, delivery: str = "") -> tuple[int, dict]:
    """A call back to a service of this process: what its receiver answers."""
    receiver = web.receiver(service)
    receiver.connection = web.connection(service)
    headers = {TOKEN: receiver.connection.credential, DELIVERY: delivery or str(uuid.uuid4())}
    return receiver.handle("POST", path, headers, json.dumps(body).encode())


def job_call(job: Job) -> dict:
    return {"id": job.id, "type": job.type, "project": job.project, "subject": job.subject, "status": job.status, "params": job.params,
            "state": job.state, "results": job.results, "timed_out": False}


def part_json(part: Part) -> dict:
    return {"id": part.pk, "seq": part.seq, "kind": part.kind, "resource": part.resource, "status": part.status, "params": part.params,
            "units": part.units, "input": part.input, "output": part.output, "usage": part.usage, "error": part.error}


def specs(found: Sequence[dict] | None) -> list[sdk.PartSpec]:
    return [sdk.PartSpec(kind=str(p["kind"]), resource=str(p["resource"]), params=dict(p.get("params") or {}),
                         input_path=str(p.get("input_path") or ""), units=p.get("units") or 0) for p in found or ()]


def describe(job: Job, aspect: str) -> dict | str | None:
    """What the type of a job says of it, if it says something."""
    status, answer = call(job.service, f"/jobs/{job.type}/describe", {"job": job_call(job), "aspects": [aspect]})
    return (answer.get("describe") or {}).get(aspect) if status == 200 else None


class Hooks(sdk.JobHooks):
    """The hooks of the type of a job: calls back to its service, which change the job with what they answer."""

    def __init__(self, pattern: str):
        self.pattern, self.refused = pattern, ""

    def _call(self, hook: str, job: Job, part: Part | None = None) -> dict | None:
        """What it answers, or None if the type does not have it."""
        body = {"job": job_call(job), **({"part": part_json(part)} if part is not None else {})}
        status, answer = call(job.service, f"/jobs/{job.type}/{hook}", body, f"{job.id}/{hook}/{part.pk if part is not None else ''}")
        if status == 404:
            return None
        if status != 200:
            raise RuntimeError(f"the hook {hook} of {job.type} answered {status}")
        if "refused" in answer:
            self.refused = str((answer["refused"].get("error") or {}).get("message") or "Rechazado.")
            raise sdk.Refused(self.refused)
        for name in ("params", "state", "results"):
            if name in answer:
                setattr(job, name, dict(answer[name]))
        return answer

    def on_split(self, job, part, output) -> list[sdk.PartSpec]:
        answer = self._call("on_split", job, part)
        if answer is None:
            raise TypeError(f"the type {job.type} splits, and has no on_split")
        return specs(answer.get("parts"))

    def on_part_done(self, job, part) -> list[sdk.PartSpec] | None:
        return specs((self._call("on_part_done", job, part) or {}).get("parts")) or None

    def finish(self, job) -> sdk.PartSpec | None:
        answer = self._call("finish", job)
        if answer is None:
            if self.pattern != "hooks":
                self._call("on_merge", job)
            return None
        found = specs(answer.get("parts"))
        return found[0] if found else None

    def on_merge(self, job, part, output) -> None:
        self._call("on_merge", job, part)


class Event:
    """queve_common.jobs.Distribution for one event of one job: that `part` ended, or that every part had already ended."""

    def __init__(self, work: Work, job: Job, part: Part | None):
        self._work, self._job, self._part = work, job, part
        type_ = work.types[job.type]
        self._hooks: Hooks | calls.Hooks = Hooks(type_.pattern) if type_.service else calls.Hooks(work)
        self._more: list[sdk.PartSpec] = []
        self._end: tuple[str, str, str] | None = None

    def tell(self) -> None:
        event = sdk.JOB_MERGING if self._part is None else sdk.PART_COMPLETED if self._part.status == Part.Status.DONE else sdk.PART_FAILED
        try:
            sdk.handle(event, {"job": self._job.pk, "type": self._job.type, "part": self._part and self._part.pk}, "", lambda _: self._hooks, self)
        except sdk.Refused as e:
            self.fail(self._job, e.message)
        self._keep()

    def _keep(self) -> None:
        with transaction.atomic():
            if self._part is not None:
                Part.objects.filter(pk=self._part.pk).update(told=True)
            job = self._job
            kept = Job.objects.filter(pk=job.pk, status__in=Job.ACTIVE).update(params=job.params, state=job.state, results=job.results,
                                                                               status=job.status)
            if kept and self._more:
                self._work.add_parts(job, self._more)
            if kept and self._end:
                self._work.end(job, *self._end)
        self._work.runner.wake()

    # -- What queve_common.jobs asks -----------------------------------------------------------------------------------------

    @contextmanager
    def locked(self, job_id: str) -> Iterator[Job]:
        yield self._job

    def first_answer(self, job, key: str) -> bool:
        return True                 # looked at before (Work.tell)

    def part(self, job, part_id) -> Part | None:
        return self._part

    def output(self, part) -> bytes:
        return b""                  # its service reads it, by its name

    def state(self, job) -> str:
        if self._end:
            return sdk.FINAL
        return sdk.MERGING if job.status == Job.Status.MERGING else sdk.ACTIVE

    def pending(self, job) -> bool:
        """Parts that have not ended, or whose end its service does not know yet."""
        others = job.parts.exclude(pk=self._part.pk) if self._part is not None else job.parts
        return bool(self._more) or others.filter(status__in=Part.WAITING).exists() or \
            others.filter(status__in=(Part.Status.DONE, Part.Status.FAILED), told=False).exists()

    def has_done(self, job) -> bool:
        return job.parts.filter(status=Part.Status.DONE).exists()

    def add_parts(self, job, specs: list[sdk.PartSpec]) -> None:
        try:
            for spec in specs:
                self._work.check(spec)
        except QueveError as e:
            self.fail(job, e.message, e.code)
            return
        self._more += specs

    def split_done(self, job) -> None:
        job.status = Job.Status.QUEUED

    def merging(self, job) -> None:
        job.status = Job.Status.MERGING

    def complete(self, job) -> None:
        for name in job.results.values():
            check_name(name)
        self._end = self._end or (Job.Status.COMPLETED, "", "")

    def fail(self, job, message: str, code: str = "") -> None:
        self._end = self._end or (Job.Status.FAILED, self._hooks.refused or message, code)

    def timed_out(self, job, delivered: bool) -> None:
        raise NotImplementedError           # a job here ends when its parts do, or fail (runner.py)

    def notify(self, job, text: Callable[[], str]) -> None:
        raise NotImplementedError

