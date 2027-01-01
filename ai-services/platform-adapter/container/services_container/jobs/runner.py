"""The threads that run the parts of the jobs, in the process of the container. What a job is, and where it is, is always in the
database: a process that starts takes up what the former one left (resume), and nothing is lost with it.

**The order:** first what somebody waits for; then, of the person with the fewest parts running, and of their jobs with the fewest, the
oldest: a long job does not leave waiting the other people, nor the other jobs of the same person. **What fails for a reason that is not its own** (a model or an executor that does not answer) is tried again
later, more and more slowly, for some hours."""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from django.db import connection
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from queve_common.texts import Texts

from .. import texts
from .batch import FIRST, LONGEST, PATIENCE, Batch, Stopped
from .models import Job, Part
from .paying import Ended, Later

if TYPE_CHECKING:
    from .work import Work

t = Texts(Path(__file__).resolve().parents[1])

log = logging.getLogger("queve.services")

EVERY = 2.0                     # seconds between two looks, if nothing wakes it
TIDY = 600
TRIES = 3                       # of a step that fails: a file that breaks its converter does it each time
ON_A_TOOL = 2                   # parts at once on each tool (SERVICES_TOOLS): a conversion takes processors, minutes and memory
OF_BATCHES = 1                  # of them, at most, those of jobs that nobody follows where they were asked: the rest is for what somebody uploads
FAILURES = 5                    # of a service that does not take what its job says, one after another
LEAVING = 25                    # seconds that the process waits, when it ends, for what the models are answering


class Runner:
    def __init__(self, work: Work):
        self._work = work
        self._wake, self._leaving = threading.Event(), threading.Event()
        self._lock = threading.Lock()
        self._running: dict[int, threading.Thread] = {}         # the parts, by their number
        self._telling: dict[tuple[str, int | None], threading.Thread] = {}
        self._looking: dict[int, threading.Thread] = {}         # at the batches of the platform (away.py)
        self._failures: Counter = Counter()
        self._tries: Counter = Counter()
        self._again: dict[tuple[str, int | None], float] = {}
        self._loop: threading.Thread | None = None

    def start(self) -> None:
        self._loop = threading.Thread(target=self._run, name="jobs", daemon=True)
        self._loop.start()

    def wake(self) -> None:
        self._wake.set()

    def leave(self) -> None:
        """Nothing else starts from now on. Without waiting: it is called from the handler of a signal."""
        self._leaving.set()
        self._wake.set()

    def stop(self) -> None:
        """What the models are answering is waited for a while: it is already being paid."""
        self.leave()
        until = time.monotonic() + LEAVING
        with self._lock:
            threads = [*self._running.values(), *self._telling.values(), *self._looking.values()]
        for thread in threads:
            thread.join(max(until - time.monotonic(), 0))

    def busy(self, **whose) -> int:
        """How many parts run, or are told to their service, of the jobs of a project or of a person: what may still write."""
        with self._lock:
            parts, jobs = list(self._running), [job for job, _ in self._telling]
        return Part.objects.filter(pk__in=parts, **{f"job__{name}": value for name, value in whose.items()}).count() + \
            Job.objects.filter(pk__in=jobs, **whose).count()

    # -- The loop --------------------------------------------------------------------------------------------------------------

    def _run(self) -> None:
        tidied = 0.0
        while not self._leaving.is_set():
            try:
                if not tidied:
                    self.resume()
                if time.monotonic() - tidied > TIDY or not tidied:
                    tidied = time.monotonic()
                    self._work.tidy()
                self._look()
            except Exception:  # noqa: BLE001 - the next look tries again
                log.exception("the queue of the jobs")
            finally:
                connection.close()
            self._wake.wait(EVERY)
            self._wake.clear()

    def resume(self) -> None:
        """What was running when the former process ended runs again: a batch, from its first request without an answer. What
        the platform does apart goes on there meanwhile."""
        self._work.executors.cancel()
        for job in Job.objects.filter(status__in=Job.ACTIVE).exclude(type__in=self._work.types):
            self._work.end(job, Job.Status.FAILED, texts.SERVICE_GONE, "service_gone")
        Part.objects.filter(status=Part.Status.LEASED, sent=None).update(status=Part.Status.QUEUED)

    def _look(self) -> None:
        for job, part in self._untold()[:max(self._work.settings.parts - len(self._telling), 0)]:
            self._spawn(self._telling, (job, part), self._tell, job, part)
        for sent in self._work.away.due(set(self._looking), self._work.settings.parts - len(self._looking)):
            self._spawn(self._looking, sent, self._work.away.look, sent)
        while len(self._running) < self._work.settings.parts and (part := self._next()) is not None:
            away = self._work.away.takes(part)
            if away:
                self._work.away.send(part)
            if away or Part.objects.filter(pk=part.pk, status=Part.Status.QUEUED).update(status=Part.Status.LEASED):
                Job.objects.filter(pk=part.job_id).update(started_at=Coalesce(F("started_at"), timezone.now()))
                Job.objects.filter(pk=part.job_id, status=Job.Status.QUEUED).update(status=Job.Status.RUNNING)
                if away:
                    self.wake()                         # to look at its batch now
                else:
                    self._spawn(self._running, part.pk, self._part, part)

    def _untold(self) -> list[tuple[str, int | None]]:
        """What a service has not been told yet: parts that ended, and jobs with nothing to wait for."""
        found: list[tuple[str, int | None]] = list(Part.objects.filter(
            status__in=(Part.Status.DONE, Part.Status.FAILED), told=False, job__status__in=Job.ACTIVE).values_list("job_id", "pk"))
        with_parts = {job for job, _ in found}
        going = Part.objects.filter(job=OuterRef("pk")).filter(
            Q(status__in=Part.WAITING) | Q(status__in=(Part.Status.DONE, Part.Status.FAILED), told=False))
        for job in Job.objects.filter(~Exists(going), status__in=Job.ACTIVE, held=False):
            if job.pk not in with_parts:
                Job.objects.filter(pk=job.pk, status__in=Job.ACTIVE).update(status=Job.Status.MERGING)
                found.append((job.pk, None))
        now = time.monotonic()
        return [key for key in found if key not in self._telling and self._again.get(key, 0) < now]

    def _next(self) -> Part | None:
        waiting = Part.objects.filter(status=Part.Status.QUEUED, job__status__in=Job.ACTIVE).exclude(not_before__gt=timezone.now())
        here = Part.objects.filter(status=Part.Status.LEASED, sent=None)
        running = Counter(here.values_list("job__subject", flat=True))
        followed = [kind.name for kind in self._work.types.values() if kind.silent]
        on_tools = Part.objects.filter(status=Part.Status.LEASED, resource__in=self._work.settings.tools or {})
        full = Counter(on_tools.values_list("resource", flat=True))
        of_batches = Counter(on_tools.exclude(job__type__in=followed).values_list("resource", flat=True))
        waiting = waiting.exclude(resource__in=[name for name, parts in full.items() if parts >= ON_A_TOOL])
        waiting = waiting.exclude(~Q(job__type__in=followed), resource__in=[name for name, parts in of_batches.items() if parts >= OF_BATCHES])
        # What nobody can do now is not tried, which would wear out its patience: it waits for its machine. What goes in a batch waits there.
        stopped = self._work.stopped(set(waiting.values_list("resource", flat=True).distinct()))
        if stopped:
            there = [part.pk for part in waiting.filter(resource__in=stopped) if self._work.away.takes(part)]
            waiting = waiting.filter(~Q(resource__in=stopped) | Q(pk__in=there))
        people = list(waiting.values("job__subject", "job__now").distinct())
        if not people:
            return None
        first = min(people, key=lambda p: (not p["job__now"], running[p["job__subject"]]))
        same = [p["job__subject"] for p in people if (p["job__now"], running[p["job__subject"]]) == (first["job__now"], running[first["job__subject"]])]
        busy = here.filter(job=OuterRef("job")).order_by().values("job").annotate(parts=Count("pk")).values("parts")
        return waiting.filter(job__now=first["job__now"], job__subject__in=same[:500]).select_related("job") \
            .order_by(Coalesce(Subquery(busy), 0), "job__created_at", "seq").first()

    def _spawn(self, among: dict, key, target, *args) -> None:
        def run() -> None:
            try:
                target(*args)
            except Exception:  # noqa: BLE001 - said, and what it was doing is still in the database
                log.exception("a thread of the jobs")
            finally:
                connection.close()
                with self._lock:
                    among.pop(key, None)
                self.wake()

        thread = threading.Thread(target=run, daemon=True)
        with self._lock:
            among[key] = thread
        thread.start()

    # -- A part ------------------------------------------------------------------------------------------------------------------

    def _part(self, part: Part) -> None:
        def stopped() -> bool:
            return self._leaving.is_set() or not Job.objects.filter(pk=part.job_id, status__in=Job.ACTIVE).exists()

        work = self._work
        try:
            if part.kind == "batch.run":
                output, usage = Batch(part, work.store, work.models, work.payer(part.job), stopped, work.settings.requests).run()
            else:
                output, usage = work.executors.run(part, stopped)
        except Stopped:
            return                          # cancelled, or taken up again by the next process
        except Ended as e:
            work.part_ended(part, Part.Status.FAILED, error=e.message, code=e.code)
        except Later as e:
            self._later(part, e)
            return
        except Exception as e:  # noqa: BLE001 - its job says it
            log.exception("a part of %s", part.kind)
            work.part_ended(part, Part.Status.FAILED, error=t("It could not be done ({0}).", type(e).__name__))
        else:
            work.part_ended(part, Part.Status.DONE, output=output, usage=usage)

    def _later(self, part: Part, e: Later) -> None:
        if self._leaving.is_set():
            return
        if e.error:
            self._tries[part.pk] += 1
            if self._tries[part.pk] >= TRIES:
                del self._tries[part.pk]
                self._work.part_ended(part, Part.Status.FAILED, error=e.error)
                return
        now = timezone.now()
        since = part.failing_since or now
        if (now - since).total_seconds() > PATIENCE:
            self._work.part_ended(part, Part.Status.FAILED, error=texts.WORK_UNANSWERED, code="unavailable")
            return
        wait = max(e.seconds, min(max((now - since).total_seconds(), FIRST), LONGEST))
        Part.objects.filter(pk=part.pk, status=Part.Status.LEASED).update(status=Part.Status.QUEUED, failing_since=since,
                                                                          not_before=now + timedelta(seconds=wait))

    def _tell(self, job: str, part: int | None) -> None:
        key = (job, part)
        try:
            self._work.tell(job, part)
            self._failures.pop(key, None)
            self._again.pop(key, None)
        except Exception:  # noqa: BLE001 - the service, again in a while; and if it goes on so, its job says it
            log.exception("a job was not taken by its service")
            self._failures[key] += 1
            self._again[key] = time.monotonic() + 2 ** self._failures[key]
            if self._failures[key] >= FAILURES:
                self._work.end(Job.objects.get(pk=job), Job.Status.FAILED, texts.SERVICE_FAILED, "service_failed")
                self._failures.pop(key)
                self._again.pop(key)
