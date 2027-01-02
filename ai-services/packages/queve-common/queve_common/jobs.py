"""The SDK of the types of job (docs/design/custom-services.md, 2.4): the logic of each type is in its service, and the
Distribution only hands out parts. When a part ends, or a job times out or ends, the Distribution says so with an
event (part.completed, part.failed, job.merging, job.timed_out, job.finished); the service gets it and calls handle(),
which runs the hook of the type and applies what it answers (new parts, the merge, the end) through the Distribution.

- **A type** is a class with the six hooks of always (JobHooks): on_split, on_part_done, finish, on_merge, notice and,
  besides, what each part costs, which is not a hook but its manifest ([[job_type.cost]]).
- **The patterns** come made: Single (one part, its result kept by `done`), MapMerge (every part, then `merge`) and
  SplitMapMerge (a part that splits, by `split`; then as MapMerge). A type declares its pattern in its manifest
  (`pattern`), and uses "hooks" when it leads its job itself («Documentos»).
- **Once per event:** each answer goes with the key of its event, which the Distribution remembers (first_answer): the
  same event twice does nothing the second time.
- **The Distribution** is an object with the methods of `Distribution` below: in the portal, jobs/services/distribution.py over
  its database; in the tests, one in memory.

Only the standard library: the jobs, the parts and their outputs are what the Distribution gives.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, ContextManager, Iterator, Protocol

from .texts import texts_of

t = texts_of(__file__)

log = logging.getLogger("queve.jobs")

PART_COMPLETED = "part.completed"
PART_FAILED = "part.failed"
JOB_MERGING = "job.merging"
JOB_TIMED_OUT = "job.timed_out"
JOB_FINISHED = "job.finished"
EVENTS = (PART_COMPLETED, PART_FAILED, JOB_MERGING, JOB_TIMED_OUT, JOB_FINISHED)

# The states of a job, as the Distribution tells them to the runner.
ACTIVE, MERGING, CANCELLING, FINAL = "active", "merging", "cancelling", "final"


@dataclass
class PartSpec:
    kind: str                     # what the worker runs: "<type>.<step>"
    resource: str                 # model alias, or "cpu"
    params: dict = field(default_factory=dict)
    input: bytes | str | None = None   # content of the input file of the part
    input_path: str = ""          # or an existing file of the job (a key of the bucket of the jobs)
    # Its size, in the units of the prices of its resource: a number, or by concept ({"input_tokens": 900,
    # "output_tokens": 200}: the names of [[job_type.cost]]), which queve reserves each at its price.
    units: float | dict = 0
    # Of a model of queve, by any of its names, if `resource` is not that name: the name that was asked for
    # (portal/jobs/queue/new_parts.py, placed). A service says it in `resource`.
    model: str = ""


class Unreached(Exception):
    """The service of the type did not take the call of a hook: it is starting (the services host while it starts:
    portal/jobs/services/service_types.py). The event is tried again; the job does not fail."""


class Refused(Exception):
    """A split part says that the job must not go on (the review of a request of video or music): the job fails with
    this message for the person."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class JobHooks:
    """The hooks of a type of job, which its service runs (handle)."""

    pattern = "hooks"

    def on_split(self, job, part, output: bytes) -> list[PartSpec]:
        """The part that splits the input has ended: the parts that follow (none: the job merges at once)."""
        raise NotImplementedError

    def on_part_done(self, job, part) -> list[PartSpec] | None:
        """A run part has ended well: progress beyond the parts (the requests of a batch), and the parts that follow
        from it, if any."""
        return None

    def finish(self, job) -> PartSpec | None:
        """Every run part has ended: merge here and return None, or return a merge part."""
        raise NotImplementedError

    def on_merge(self, job, part, output: bytes) -> None:
        """The merge part has ended: keep its result."""
        raise NotImplementedError

    def notice(self, job) -> str:
        """The notice when the job ends well, if this type says more than the usual one."""
        return ""

    def outputs(self, job, kind: str | None = None) -> list[tuple[Any, bytes]]:
        """The parts that ended well (of `kind`, or every run part) with their outputs, in order: the patterns read
        them."""
        raise NotImplementedError


class Single(JobHooks):
    """One part (a conversion, a PDF): `done` keeps its result when it ends."""

    pattern = "single"

    def done(self, job, part, output: bytes) -> None:
        raise NotImplementedError

    def finish(self, job) -> None:
        for part, output in self.outputs(job):
            self.done(job, part, output)
        return None


class MapMerge(JobHooks):
    """Every part runs, and `merge` joins them: here (None) or with a merge part (its PartSpec)."""

    pattern = "map-merge"

    def merge(self, job) -> PartSpec | None:
        raise NotImplementedError

    def finish(self, job) -> PartSpec | None:
        return self.merge(job)


class SplitMapMerge(MapMerge):
    """A part splits the input (`split` gives the parts from its output), then as MapMerge."""

    pattern = "split-map-merge"

    def split(self, job, part, output: bytes) -> list[PartSpec]:
        raise NotImplementedError

    def on_split(self, job, part, output: bytes) -> list[PartSpec]:
        return self.split(job, part, output)


SHORT = 20          # characters: with one or two words alone, the voice makes sounds up (docs/design/speech-and-images.md, 5.3)


def _sentence_end(text: str, limit: int) -> int:
    """Where its last sentence that ends before `limit` ends; 0 or less if none does."""
    return max(text.rfind(mark, 0, limit) for mark in (". ", "? ", "! ")) + 1


def _pieces(text: str, limit: int, short: int) -> Iterator[tuple[str, str]]:
    """Its paragraphs, those longer than `limit` in several pieces, and what goes before each one: another paragraph, or its own."""
    title = 0                                       # the length of a paragraph so short that the start of the next one goes with it
    for para in re.split(r"\n\s*\n", text.strip()):
        para, before, room = " ".join(para.split()), "\n\n", limit - title
        while len(para) > room:
            cut = _sentence_end(para, room)
            cut = cut if cut > room // 3 else para.rfind(" ", 0, room)
            cut = cut if cut > 0 else room
            yield para[:cut].strip(), before
            para, before, room = para[cut:].strip(), " ", limit
        if para:
            yield para, before
        title = len(para) + 2 if len(para) < short else 0


def _with_its_end(group: str, last: str, limit: int, short: int) -> list[str]:
    """A group and a very short piece that does not fit in it: the last sentence of the group, or its last words, go with the piece."""
    cut = max(_sentence_end(group, len(group)), group.rfind("\n\n"))
    cut = cut if cut > 0 and len(group) - cut >= short else group.rfind(" ", 0, len(group) - short)
    if cut <= 0 or len(group) - cut + len(last) > limit:
        return [group, last.strip()]
    return [group[:cut].strip(), group[cut:].strip() + last]


def paragraphs(text: str, limit: int) -> list[str]:
    """Paragraphs grouped up to `limit` characters; a longer paragraph is cut at sentence ends. A very short piece does not go
    alone if it can go with what is beside it."""
    short = min(SHORT, limit // 10)
    groups: list[str] = []
    for piece, before in _pieces(text, limit, short):
        if groups and len(groups[-1]) + len(piece) + 2 <= limit:
            groups[-1] += "\n\n" + piece
        elif groups and len(piece) < short:
            groups[-1:] = _with_its_end(groups[-1], before + piece, limit, short)
        else:
            groups.append(piece)
    return groups


PATTERNS = {cls.pattern: cls for cls in (Single, MapMerge, SplitMapMerge, JobHooks)}


class Distribution(Protocol):
    """What the runner asks of the Distribution, about one job, while it holds it (locked)."""

    def locked(self, job_id: str) -> ContextManager[Any]: ...            # the job, held; None if it is not there
    def first_answer(self, job, key: str) -> bool: ...                    # remember the key: False if it was there
    def part(self, job, part_id) -> Any: ...
    def output(self, part) -> bytes: ...
    def state(self, job) -> str: ...                                      # ACTIVE, MERGING, CANCELLING or FINAL
    def pending(self, job) -> bool: ...                                   # parts queued or in progress
    def has_done(self, job) -> bool: ...                                  # run parts that ended well
    def add_parts(self, job, specs: list[PartSpec]) -> None: ...
    def split_done(self, job) -> None: ...                                # the parts of the split are queued
    def merging(self, job) -> None: ...
    def complete(self, job) -> None: ...                                  # keep what the hooks wrote; completed
    def fail(self, job, message: str) -> None: ...
    def timed_out(self, job, delivered: bool) -> None: ...                # with what was done, or nothing
    def notify(self, job, text: Callable[[], str]) -> None: ...           # the notice; text(), that of the type


def handle(event: str, data: dict, key: str, types: Callable[[str], JobHooks], distribution: Distribution) -> None:
    """Run the hook of the type of the job for `event` (data: job, type and, of a part, part) and apply what it
    answers, once per `key`."""
    d = distribution
    with d.locked(data["job"]) as job:
        if job is None or not d.first_answer(job, key):
            return
        hooks = types(data["type"])
        if event == JOB_FINISHED:
            d.notify(job, lambda: hooks.notice(job))
        elif event == JOB_TIMED_OUT:
            if d.state(job) != FINAL:
                _timed_out(job, hooks, d)
        elif event == PART_COMPLETED:
            _part_completed(job, d.part(job, data["part"]), hooks, d)
        elif event == PART_FAILED:
            if d.state(job) == ACTIVE and not d.pending(job):
                d.merging(job)
                _finish(job, hooks, d)
        elif event == JOB_MERGING:
            if d.state(job) == MERGING and not d.pending(job):
                _finish(job, hooks, d)


def _part_completed(job, part, hooks: JobHooks, d: Distribution) -> None:
    state = d.state(job)
    if state == FINAL:
        return
    if part.kind.endswith(".split"):
        if state != ACTIVE:
            return
        try:
            specs = hooks.on_split(job, part, d.output(part))
        except Refused as e:          # the review of the request said no: nothing else runs
            d.fail(job, e.message)
            return
        d.add_parts(job, specs)
        d.split_done(job)
        if not specs:
            _finish(job, hooks, d)
        return
    if part.kind.endswith(".merge"):
        if state in (ACTIVE, MERGING):
            hooks.on_merge(job, part, d.output(part))
            d.complete(job)
        return
    specs = hooks.on_part_done(job, part)
    if specs:
        d.add_parts(job, specs)
    if state == ACTIVE and not d.pending(job):
        d.merging(job)
        _finish(job, hooks, d)


def _finish(job, hooks: JobHooks, d: Distribution) -> None:
    """Every run part has ended: merge here, or queue the merge part."""
    try:
        spec = hooks.finish(job)
    except Unreached:
        raise
    except Exception as e:  # noqa: BLE001 - a merge that cannot be done fails the job, not the service
        log.exception("the merge of job %s failed", getattr(job, "pk", job))
        d.fail(job, t("The result could not be put together ({0}).", type(e).__name__))
        return
    if spec is None:
        d.complete(job)
    else:
        d.add_parts(job, [spec])


def _timed_out(job, hooks: JobHooks, d: Distribution) -> None:
    """A job that timed out, once nothing of it is in progress: what was done, merged as when it ends, or nothing if
    nothing was done or its result needs a merge part."""
    delivered = False
    if d.has_done(job):
        try:
            delivered = hooks.finish(job) is None
        except Unreached:
            raise
        except Exception:  # noqa: BLE001 - what was done cannot be merged: nothing is delivered
            log.exception("the merge of job %s, which timed out, failed", getattr(job, "pk", job))
    d.timed_out(job, delivered)
