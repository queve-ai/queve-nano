"""The jobs of the container: what they are made of, and what happens to them. The threads that run them are in runner.py, and the
routes that order them, in api.py."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from queve_common import jobs as sdk
from queve_common.texts import Texts
from queve_service.errors import QueveError

import adapter as adapters
from directory import DELETED
from vault import Box

from .. import offers, payers, tokens
from . import calls, distribution, types
from .away import Away
from .executors import Executors, nobody
from .models import File, Job, Part, Sent
from .paying import Later, Models, Payer
from .runner import Runner
from .store import Store, check_name

t = Texts(Path(__file__).resolve().parents[1])

log = logging.getLogger("queve.services")

BATCH = "batch.run"
# How long a job that has ended is still listed, once its files are gone.
FORGOTTEN = timedelta(days=30)
# What ends a job without being its own: nothing left to spend, nobody to pay, or models that do not answer in hours. It can go on later.
GOES_ON = ("quota_exceeded", "key_ended", "unavailable")


# What a person makes for their team: see of_the_team.
TEAM_SERVICES, TEAM_TYPES = ("media",), ("documents",)


@dataclass(frozen=True)
class Settings:
    requests: int = 4               # to the models, at once, for all the jobs
    parts: int = 8                  # that run at once
    days: int = 7                   # that the result of a job, and a file, are kept
    file_mb: int = 500
    room_mb: int = 5000             # of each person in each project
    executors: tuple[str, ...] = ()
    tools: Mapping[str, str] | None = None
    internal_url: str = ""
    batches_url: str = ""           # of queve-nano (away.py)
    marking: bool = False
    options: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


def load(environ: Mapping[str, str]) -> Settings:
    """SERVICES_JOBS_REQUESTS, SERVICES_FILES_DAYS, SERVICES_FILE_MB, SERVICES_ROOM_MB, SERVICES_EXECUTORS, SERVICES_TOOLS,
    SERVICES_INTERNAL_URL, ADAPTER_BATCHES_URL, SERVICES_MODEL_OPTIONS and SERVICES_MARKING (env.example)."""
    def number(name: str, default: int) -> int:
        value = environ.get(name, "").strip() or str(default)
        if not value.isdigit() or int(value) < 1:
            raise adapters.Misconfigured(f"{name}: a number, from 1 on")
        return int(value)

    def address(name: str, value: str) -> str:
        if urlsplit(value).scheme not in ("http", "https") or not urlsplit(value).hostname:
            raise adapters.Misconfigured(f"{name}: http://<name>:<port>")
        return value.rstrip("/")

    executors = tuple(address("SERVICES_EXECUTORS", url.strip()) for url in environ.get("SERVICES_EXECUTORS", "").split(",") if url.strip())
    tools = {name.strip(): address("SERVICES_TOOLS", url.strip()) for name, _, url in
             (item.partition("=") for item in environ.get("SERVICES_TOOLS", "").split(",") if item.strip())}
    internal = environ.get("SERVICES_INTERNAL_URL", "").strip()
    if executors and not internal:
        raise adapters.Misconfigured("SERVICES_INTERNAL_URL: missing, with SERVICES_EXECUTORS")
    batches = environ.get("ADAPTER_BATCHES_URL", "").strip()
    default = Settings()
    requests = number("SERVICES_JOBS_REQUESTS", default.requests)
    return Settings(requests=requests, parts=2 * requests, days=number("SERVICES_FILES_DAYS", default.days),
                    file_mb=number("SERVICES_FILE_MB", default.file_mb), room_mb=number("SERVICES_ROOM_MB", default.room_mb),
                    executors=executors, tools=tools, internal_url=address("SERVICES_INTERNAL_URL", internal) if internal else "",
                    batches_url=address("ADAPTER_BATCHES_URL", batches) if batches else "", options=offers.options(environ),
                    marking=environ.get("SERVICES_MARKING", "").strip().lower() == "true")


class Work:
    def __init__(self, adapter: adapters.Adapter, who_pays: payers.Payers, settings: Settings, *, gives_way: bool):
        self.adapter, self.payers, self.settings = adapter, who_pays, settings
        self.types = {**types.of(adapter.config.services), **calls.TYPES}
        self.store = Store(adapter.config.data / "files", adapter.vault, settings.file_mb, settings.room_mb)
        self.models = Models(adapter, settings.requests, gives_way, settings.options)
        self.executors = Executors(list(settings.executors), settings.tools or {}, settings.internal_url, adapter.vault, self.store,
                                   adapter.config.models)
        # The resources of some parts that no machine can do now (availability.py): the platform says it.
        self.stopped: Callable[[set[str]], set[str]] = lambda resources: set()
        self.away = Away(self, settings.batches_url, settings.options)
        self._box, self._locks = Box(adapter.config.secret, "job-keys"), tokens.Locks()
        self.runner = Runner(self)

    # -- A job and its parts ---------------------------------------------------------------------------------------------------

    def check(self, spec: sdk.PartSpec) -> None:
        """That there is who runs a part, before it waits for ever."""
        if spec.input_path:
            check_name(spec.input_path)
        if spec.kind == BATCH or self.away.takes(spec):
            return
        try:
            found = self.executors.runs(spec.kind)
        except Later:
            return                  # one that does not answer now: it is looked for again when its turn comes
        if not found:
            raise QueveError(501, nobody(spec.kind), "step_absent")

    def allowed(self, who, models: Iterable[str]) -> None:
        """That a project may use those models, by their names here or there, before anything waits for them."""
        found = {self.adapter.config.models.get(name, name) for name in models}
        if who.models is not None and (lacking := sorted(found - who.models)):
            raise QueveError(403, t("The project «{0}» does not allow the use of {1}.",
                                    who.project_name, ', '.join(f'«{m}»' for m in lacking)), "model_not_allowed",
                             type="permission_error")

    def marks(self) -> bool:
        """Whether what is generated leaves with its marks: it is wanted, and the executors that are here can put them."""
        return self.settings.marking and self.executors.marks()

    def add_parts(self, job: Job, specs: Iterable[sdk.PartSpec]) -> None:
        """With their input already in the job (`input_path`)."""
        last = Part.objects.filter(job=job).aggregate(last=Max("seq"))["last"] or 0
        Part.objects.bulk_create([Part(job=job, seq=seq, kind=s.kind, resource=s.resource, params=s.params, units=s.units, input=s.input_path)
                                  for seq, s in enumerate(specs, last + 1)])

    def new(self, type_: types.Type, who, via: str, **fields) -> Job:
        """A job that is not kept yet, of a person in the project that pays it."""
        job = Job(id=f"{type_.id_prefix}{secrets.token_hex(12)}", type=type_.name, service=type_.service, project=who.project,
                  subject=who.subject, via=via, **fields)
        if via == "key":
            job.key = self.sealed(who.key, job.id)
        job.team = self.of_the_team(job, who)
        return job

    def waiting(self, job: Job) -> bool:
        """Whether a job does not go on because no machine has the model of what is left."""
        if job.status not in Job.ACTIVE:
            return False
        left = set(job.parts.filter(status__in=Part.WAITING).values_list("resource", flat=True))
        return bool(left) and bool(self.stopped(left))

    @staticmethod
    def of_the_team(job: Job, who) -> bool:
        """Whether the owners and the editors of its project see it: what one of them makes in a page for the project (a picture, a voice, a
        batch of documents), and not the inner work of an expert or a notebook, nor what a consumer orders. The documents say it themselves,
        after looking at the role: what somebody attaches in their chat is converted by the same type of job, and is only theirs."""
        if job.type in TEAM_TYPES:
            return job.params.get("team") is True
        return job.via == "context" and who.owner and not who.personal and job.service in TEAM_SERVICES

    def sealed(self, key: str, about: str) -> bytes:
        return self._box.seal(key.encode(), about)

    def opened(self, sealed: bytes, about: str) -> str:
        return self._box.open(sealed, about).decode()

    def payer(self, job: Job) -> Payer:
        return Payer(job, self.opened(bytes(job.key), job.id) if job.key else "", self.payers)

    def end(self, job: Job, status: str, error: str = "", code: str = "") -> bool:
        """A job that ends, if it had not: whether it has been now. What waits of it does not run."""
        now = timezone.now()
        with transaction.atomic():
            done = Job.objects.filter(pk=job.pk, status__in=Job.ACTIVE).update(
                status=status, error=error, error_code=code, finished_at=now, expires_at=now + timedelta(days=self.settings.days), key=None)
            if done:
                # What the platform does apart for it is stopped there now (away.py).
                Sent.objects.filter(job=job).update(not_before=None)
                Part.objects.filter(job=job, status__in=Part.WAITING).update(status=Part.Status.CANCELLED)
                if job.via == "context" and not Job.objects.filter(
                        subject=job.subject, project=job.project, via="context", status__in=Job.ACTIVE).exists():
                    self.payers.work_done(job.subject, job.project)
        return bool(done)

    def goes_on(self, job: Job) -> bool:
        """Whether a job that ended for what is not its own can go on from where it was: what it has made is still here. Not one of
        those of which its service says itself how they go: it has already said that it failed, and there it is asked again."""
        type_ = self.types.get(job.type)
        return type_ is not None and not type_.silent and job.status == Job.Status.FAILED and job.error_code in GOES_ON and job.expires_at is not None and job.expires_at > timezone.now()

    def go_on(self, job: Job) -> None:
        """It goes on, by its person, who is here: what had been done is not done nor paid again."""
        if self.runner.busy(pk=job.pk):
            raise QueveError(409, t("That job is still stopping: try in a few seconds."), "busy")
        self.not_spent(self.payers.for_work(job.subject, job.project))
        self.payers.lasting(job.subject, job.project)
        with transaction.atomic():
            splits = Part.objects.filter(job=job, kind__endswith=".split").exclude(status=Part.Status.DONE).exists()
            # Of a program, whose key is no longer here: whoever is here pays it, who is the same person.
            back = Job.objects.filter(pk=job.pk, status=Job.Status.FAILED, error_code__in=GOES_ON, expires_at__gt=timezone.now()).update(
                status=Job.Status.SPLITTING if splits else Job.Status.QUEUED, error="", error_code="", finished_at=None, expires_at=None, via="context")
            if back:
                Part.objects.filter(job=job, status__in=(Part.Status.FAILED, Part.Status.CANCELLED), told=False).update(
                    status=Part.Status.QUEUED, sent=None, error="", failing_since=None, not_before=None)
        self.runner.wake()

    @staticmethod
    def spent(who) -> bool:
        """Whether it is known that nothing is left to a person in a project."""
        return bool(who.limit) and who.limit.get("limit_remaining") is not None and who.limit["limit_remaining"] <= 0

    def not_spent(self, who) -> None:
        """Before anything is ordered: it would only fail later."""
        if self.spent(who):
            raise QueveError(422, adapters.exhausted(who.limit), "quota_exceeded", type="budget_exceeded")

    def cancel(self, job: Job) -> None:
        """At once: what had been asked to a model ends, since it is already being paid, and nothing is done with it."""
        running = list(Part.objects.filter(job=job).filter(status=Part.Status.LEASED, sent=None).exclude(kind=BATCH).values_list("pk", flat=True))
        if self.end(job, Job.Status.CANCELLED):
            for part in running:
                self.executors.cancel(part)

    def part_ended(self, part: Part, status: str, *, output: str = "", usage: dict | None = None, error: str = "", code: str = "") -> None:
        """A part that has run. One that fails takes the job with it, unless its type goes on with the others: what is of the job
        (its key, what is left to spend) ends it all the same, and not a tool that only that part asks for."""
        with transaction.atomic():
            kept = Part.objects.filter(pk=part.pk, status=Part.Status.LEASED).update(status=status, output=output, usage=usage or {}, error=error)
            alone = part.kind.endswith((".split", ".merge")) or self.types[part.job.type].fatal_part_failure or code not in ("", "step_absent")
            if kept and status == Part.Status.FAILED and alone:
                self.end(part.job, Job.Status.FAILED, error, code)

    def tell(self, job_id: str, part_id: int | None = None) -> None:
        """Its service, that a part has ended (or that there is nothing to wait for), and what it answers, done."""
        with self._locks.of(job_id):
            job = Job.objects.filter(pk=job_id, status__in=Job.ACTIVE).first()
            part = Part.objects.filter(pk=part_id).first() if part_id is not None else None
            if job is not None and (part is None or not part.told):
                distribution.Event(self, job, part).tell()

    # -- What ends with its project, or with its person --------------------------------------------------------------------------

    def stop(self, **whose) -> int:
        """The jobs of a project (`project`) or of a person (`subject`) are cancelled: how many parts are still running."""
        for job in Job.objects.filter(status__in=Job.ACTIVE, **whose):
            self.cancel(job)
        return self.runner.busy(**whose)

    def delete(self, **whose) -> None:
        """All that there is of them, once nothing runs (stop). What the platform still has of a project is deleted there afterwards
        (away.py); that of a person who is gone, nobody can."""
        if "subject" in whose:
            Sent.objects.filter(**whose).delete()
        Job.objects.filter(**whose).delete()
        File.objects.filter(**whose).delete()
        self.store.forget(**whose)

    # -- What expires ------------------------------------------------------------------------------------------------------------

    def tidy(self) -> None:
        now = timezone.now()
        # Held by a service that never started it: it failed while it prepared it.
        for job in Job.objects.filter(held=True, status__in=Job.ACTIVE, created_at__lt=now - timedelta(days=1)):
            self.discard(job)
        for job in Job.objects.filter(expires_at__lt=now).exclude(status=Job.Status.EXPIRED):
            Job.objects.filter(pk=job.pk).update(status=Job.Status.EXPIRED, results={})
            self.store.delete(self.store.of_job(job))
        Job.objects.filter(status=Job.Status.EXPIRED, expires_at__lt=now - FORGOTTEN).delete()
        for file in File.objects.filter(expires_at__lt=now):
            self.delete_file(file)
        # What a request that was in the middle left of a project that has been deleted since.
        for project in {*self.store.projects(), *Job.objects.values_list("project", flat=True).distinct()}:
            if self.adapter.directory.state(project) == DELETED and not self.stop(project=project):
                self.delete(project=project)
                self.adapter.directory.forget(project)

    def discard(self, job: Job) -> None:
        folder = self.store.of_job(job)         # before: a row that is deleted loses its id
        job.delete()
        self.store.delete(folder)

    def delete_file(self, file: File) -> None:
        File.objects.filter(pk=file.pk).delete()
        self.store.delete_file(self.store.of_file(file))
