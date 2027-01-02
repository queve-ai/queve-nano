"""The routes of the jobs and of the files (config/api/queve-v1.yaml, queve-internal-v1.yaml), as an extension of the adapter:

    POST /api/queve/v1/jobs                       ordered by a person (a page, a program), its service prepares it; or by a service
    GET  /api/queve/v1/jobs?type=&id=&after=      those of the person in the project; those of the service, by their `id`
    GET  /api/queve/v1/jobs/{id}, /result; POST …/cancel
    POST …/start, …/discard; GET …/parts, …/files; GET and PUT …/files/{name}            only the service of its type
    /api/openai/v1/files, /{id}, /{id}/content    the files that a person leaves
    /api/openai/v1/images/generations, /audio/speech, /batches…, and GET /api/queve/v1/jobs/{id}/response       (calls.py)
    GET  /internal/v1/files/{id}/content          one that came in an order, for its service

**Who asks.** A program, with the key of a person: what is theirs in the project of the key. A page, with its token of context: of that, only
what is of its service. A service of this process: with the delegated token of a person, on their behalf; without it, whatever is of its
types. Nobody sees that what is of others exists. There are no prices (`prices@1`): a cost is always null, never a zero."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote

import httpx
from django.db import IntegrityError, transaction
from django.utils import timezone
from queve_common import jobs as sdk
from queve_common.texts import Texts
from queve_service.errors import QueveError

import adapter as adapters
import sources
from directory import DELETED, DELETING
from reads import link_ends
from vault import CONTEXT, TOKEN

from .. import offers
from . import calls, distribution
from .body import Body, blocks
from .models import File, Job, Part, file_id
from .store import MB, check_name
from .types import Type
from .work import Work

t = Texts(Path(__file__).resolve().parents[1])

OPENAI = "/api/openai/v1"
BATCHES = f"{OPENAI}/batches"
JOBS, FILES, LENT = "/api/queve/v1/jobs", "/api/openai/v1/files", "/internal/v1/files"
OWN = {"parts", "split", "hold", "immediate", "estimate", "inputs", "metadata"}       # what only a service says of a job
MAX_IDS = 100
TYPES = {"txt": "text/plain; charset=utf-8", "srt": "application/x-subrip; charset=utf-8", "vtt": "text/vtt; charset=utf-8",
         "json": "application/json", "mp3": "audio/mpeg", "opus": "audio/ogg", "wav": "audio/wav", "zip": "application/zip",
         "mp4": "video/mp4", "jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "flac": "audio/flac", "jsonl": "application/jsonl",
         "md": "text/markdown; charset=utf-8", "bib": "application/x-bibtex; charset=utf-8",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "tex": "application/x-tex; charset=utf-8"}


@dataclass(frozen=True)
class Asked:
    """Who asks. `service`: the only one whose jobs they see ("" for a program). `who` is None for a service on its own."""

    via: str
    service: str = ""
    process: bool = False
    who: sources.Who | None = None

    @property
    def person(self) -> sources.Who:
        if self.who is None:
            raise QueveError(401, t("A job belongs to a person: their delegated token or their key in Authorization, or «on_behalf» "
                                    "with the project and the person."), "missing_api_key", type="authentication_error")
        return self.who

    @property
    def alone(self) -> bool:
        return self.process and self.who is None


def ts(moment) -> int | None:
    return int(moment.timestamp()) if moment else None


def _progress(job: Job) -> dict:
    ended = (Part.Status.DONE, Part.Status.FAILED)
    parts = list(Part.objects.filter(job=job).exclude(status=Part.Status.CANCELLED).values_list("status", "lines", "lines_done"))
    far = sum(1 if status in ended else answered / lines if lines else 0 for status, lines, answered in parts)
    percent = 100 if job.status == Job.Status.COMPLETED else min(int(100 * far / len(parts)), 99) if parts else 0
    return {"parts_total": len(parts), "parts_done": sum(status in ended for status, _, _ in parts), "percent": percent}


def not_found(job: str) -> QueveError:
    return QueveError(404, t("The job {0} does not exist.", job[:60]), "not_found")


class Api:
    as_jobs = frozenset(calls.LABELS)

    @property
    def capabilities(self) -> list[str]:
        return ["jobs@1", "files@1", *(["marking@1"] if self._work.marks() else [])]

    def __init__(self, work: Work):
        self._work, self._adapter = work, work.adapter
        self._routes: list[tuple[str, re.Pattern, Callable[..., httpx.Response]]] = [(method, re.compile(pattern), view) for method, pattern, view in (
            ("POST", JOBS, self.create), ("GET", JOBS, self.those), ("GET", f"{JOBS}/([^/]+)", self.get), ("POST", f"{JOBS}/([^/]+)/cancel", self.cancel),
            ("GET", f"{JOBS}/([^/]+)/result", self.result), ("POST", f"{JOBS}/([^/]+)/start", self.start),
            ("POST", f"{JOBS}/([^/]+)/discard", self.discard), ("GET", f"{JOBS}/([^/]+)/parts", self.parts), ("GET", f"{JOBS}/([^/]+)/files", self.files_of),
            ("GET", f"{JOBS}/([^/]+)/files/(.+)", self.read), ("PUT", f"{JOBS}/([^/]+)/files/(.+)", self.write),
            ("GET", f"{JOBS}/([^/]+)/response", self.response), ("POST", f"{OPENAI}/({'|'.join(calls.LABELS)})", self.call),
            ("POST", BATCHES, self.batch), ("GET", BATCHES, self.batches), ("GET", f"{BATCHES}/([^/]+)", self.one_batch),
            ("POST", f"{BATCHES}/([^/]+)/cancel", self.cancel_batch), ("GET", f"{FILES}/file-(input|output)-(batch_[^/]+)/content", self.of_a_batch),
            ("POST", FILES, self.keep), ("GET", FILES, self.kept), ("GET", f"{FILES}/([^/]+)", self.file), ("DELETE", f"{FILES}/([^/]+)", self.forget),
            ("GET", f"{FILES}/([^/]+)/content", self.content), ("GET", f"{LENT}/([^/]+)/content", self.lent))]

    def answer(self, request: httpx.Request, here: str) -> httpx.Response | None:
        path = unquote(request.url.path)
        for method, pattern, view in self._routes:
            if request.method == method and (found := pattern.fullmatch(path)):
                return view(request, self.who(request, here), *found.groups())
        return None

    # -- Who asks --------------------------------------------------------------------------------------------------------------

    def who(self, request: httpx.Request, here: str) -> Asked:
        asked = self._credential(request, here)
        if asked.who is not None:
            self._in_force(asked.who)
        return asked

    def _in_force(self, who: sources.Who) -> None:
        """Nothing is ordered nor left in a project whose data are being deleted. One that no service has met yet is known from now on:
        its files end with it."""
        state = self._adapter.directory.state(who.project)
        if state in (DELETING, DELETED):
            raise QueveError(404, t("That project has been deleted."), "not_found")
        if not state:
            self._adapter.directory.saw(who)

    def _credential(self, request: httpx.Request, here: str) -> Asked:
        credential = adapters.bearer(request.headers.get("Authorization", ""))
        query = parse_qs(request.url.query.decode())
        if here:
            if not credential:
                return Asked("process", here, True)
            claims = self._adapter.vault.claims(credential, TOKEN)
            if claims is None or claims["service"] != here:
                raise adapters.bad_token(t("That delegated token is not valid here, or has expired."))
            # Checked when the token was given, five minutes ago at most.
            return Asked("context" if claims["page"] else "key", here, True,
                         sources.Who(claims["subject"], claims["project"], key=claims["key"]))
        if credential.startswith(CONTEXT):
            claims = self._adapter.vault.claims(credential, CONTEXT) or {}
            service = claims.get("service", "")
            return Asked("context", service, who=adapters.usable(self._adapter.of_a_page(service, credential, request.headers.get("Origin", ""))))
        if credential:
            return Asked("key", who=adapters.usable(self._adapter.source.who(credential)))
        if request.method == "GET" and (access := query.get("access")):
            service, who = self._adapter.of_a_link(access[0], request.url.path)
            return Asked("context", service, who=adapters.usable(who))
        raise QueveError(401, t("The key is missing."), "missing_api_key", type="authentication_error")

    def _job(self, asked: Asked, job_id: str) -> Job:
        found = Job.objects.filter(pk=job_id)
        if asked.service:
            found = found.filter(service=asked.service)
        if asked.who is not None:
            found = found.filter(subject=asked.who.subject, project=asked.who.project)
        if (job := found.first()) is None:
            raise not_found(job_id)
        return job

    def _seen(self, asked: Asked, job_id: str) -> Job:
        """One of their own, or one of their team, which its owners and its editors see and save, as in the pages. Only who ordered it changes it."""
        who = asked.who
        if who is not None and who.owner and not who.personal:
            theirs = Job.objects.filter(pk=job_id, project=who.project, team=True, **({"service": asked.service} if asked.service else {})).first()
            if theirs is not None:
                return theirs
        return self._job(asked, job_id)

    def _own(self, asked: Asked, job_id: str) -> Job:
        """A job of the service that asks: what is inside it is not for its person."""
        if not asked.process:
            raise QueveError(403, t("The credential of the process is missing."), "forbidden", type="permission_error")
        return self._job(Asked("process", asked.service, True), job_id)

    # -- What is said of a job -----------------------------------------------------------------------------------------------------

    def json(self, asked: Asked, job: Job) -> dict:
        completed, type_ = job.status == Job.Status.COMPLETED, self._work.types.get(job.type)
        found = {
            "id": job.id, "object": "job", "type": job.type, "title": job.title, "status": job.status, "status_label": t(job.get_status_display()),
            "url": f"/p/{job.project}/jobs/{job.id}", "project": job.project, "created_at": ts(job.created_at), "started_at": ts(job.started_at),
            "finished_at": ts(job.finished_at), "estimated_end": None, "deadline": None, "deadline_at_risk": False, "priority": "medium",
            "expires_at": ts(job.expires_at),
            "progress": _progress(job),
            "estimated_cost": None, "cost": None, "params": job.params, "results": sorted(job.results) if completed else [],
            "error": job.error or None, "error_code": job.error_code or None, "local_data": None,
            "details": calls.summary(job) if type_ and not type_.service else distribution.describe(job, "summary") or {} if type_ and type_.hooks else {}}
        if asked.via == "context":
            found["links"] = {"result": self._result_link(job)}
        if asked.process:
            found |= {"subject": job.subject, "via": job.via, "metadata": job.state}
        return found

    def _result_link(self, job: Job) -> str:
        until = min(job.expires_at.timestamp(), link_ends()) if job.expires_at else link_ends()
        return self._adapter.link({"service": job.service, "project": job.project, "subject": job.subject}, f"{JOBS}/{job.id}/result", until)

    def get(self, request, asked: Asked, job_id: str) -> httpx.Response:
        return adapters.answer(self.json(asked, self._seen(asked, job_id)), 0)

    def those(self, request, asked: Asked) -> httpx.Response:
        query = parse_qs(request.url.query.decode())
        ids, one = [i for i in query.get("id", []) if i], lambda name: (query.get(name) or [""])[0]
        if asked.alone and not ids:
            raise QueveError(400, t("With the credential of a process, jobs are asked for by their id («id»)."), "invalid_parameter")
        if len(ids) > MAX_IDS or not re.fullmatch("[0-9]{0,9}", one("limit")):
            raise QueveError(400, t("{0} jobs at most («id», «limit»).", MAX_IDS), "invalid_parameter")
        jobs = Job.objects.all()
        if asked.service:
            jobs = jobs.filter(service=asked.service)
        if (who := asked.who) is not None:
            # With `team`, those of the others of their team, as the page of the jobs: only for who sees them (_seen).
            team, sees = one("team") in ("1", "true"), who.owner and not who.personal
            jobs = jobs.filter(project=who.project)
            jobs = (jobs.filter(team=True).exclude(subject=who.subject) if sees else jobs.none()) if team else jobs.filter(subject=who.subject)
        return adapters.answer(self.page(asked, jobs, ids, one("type"), one("after"), int(one("limit") or 20)), 0)

    def page(self, asked: Asked, jobs, ids: tuple[str, ...] | list[str] = (), type_: str = "", after: str = "", limit: int = 20) -> dict:
        """A page of those of `jobs`, the newest first."""
        limit = max(min(max(limit, 1), MAX_IDS), len(ids))
        if ids:
            jobs = jobs.filter(pk__in=ids)
        if type_:
            jobs = jobs.filter(type=type_)
        jobs = jobs.exclude(type__in=[t.name for t in self._work.types.values() if not (t.in_jobs_api or asked.process)])
        if after and (anchor := jobs.filter(pk=after).first()):
            jobs = jobs.filter(created_at__lt=anchor.created_at)
        found = list(jobs[:limit + 1])
        data = [self.json(asked, job) for job in found[:limit]]
        return {"object": "list", "data": data, "has_more": len(found) > limit, "first_id": data[0]["id"] if data else None,
                "last_id": data[-1]["id"] if data else None}

    def cancel(self, request, asked: Asked, job_id: str) -> httpx.Response:
        job = self._job(asked, job_id)
        self._work.cancel(job)
        job.refresh_from_db()
        return adapters.answer(self.json(asked, job), 0)

    def result(self, request, asked: Asked, job_id: str) -> httpx.Response:
        job, query = self._seen(asked, job_id), parse_qs(request.url.query.decode())
        if job.status == Job.Status.EXPIRED:
            raise QueveError(410, t("The result has expired and has been deleted."), "result_expired")
        base = self._work.store.of_job(job)
        if (query.get("partial") or [""])[0] in ("1", "true") and job.is_active and isinstance(partial := distribution.describe(job, "partial"), dict):
            name = str(partial["name"])
            return self._work.store.answer(f"{base}/{check_name(partial['path'])}", request.headers.get("Range", ""), _type_of(name), name)
        if job.status != Job.Status.COMPLETED:
            raise QueveError(409, t("The job has not ended (state: {0}).", job.status), "not_completed")
        default = self._work.types[job.type].default_format if job.type in self._work.types else ""
        wanted = (query.get("format") or [""])[0] or (default if default in job.results else "mp4" if "mp4" in job.results else next(iter(job.results), ""))
        if wanted not in job.results:
            raise QueveError(400, t("Available formats: {0}.", ', '.join(sorted(job.results))), "invalid_format")
        return self._work.store.answer(f"{base}/{job.results[wanted]}", request.headers.get("Range", ""), _type_of(wanted), f"{job.id}.{wanted}")

    # -- A new job ---------------------------------------------------------------------------------------------------------------

    def _largest(self) -> int:
        return (self._work.settings.file_mb * 2 + 20) * MB

    def create(self, request: httpx.Request, asked: Asked) -> httpx.Response:
        body = Body(request, self._largest())
        try:
            key = request.headers.get("Idempotency-Key", "").strip()
            if len(key) > 255:
                raise QueveError(400, t("Idempotency-Key has 255 characters at most."), "invalid_idempotency_key")
            own = body.own() if asked.process else {}
            if asked.process and (OWN & set(own) or "on_behalf" in own):
                return self._ordered_by_its_service(asked, body, own, key)
            return self._ordered(request, asked, body, key)
        finally:
            body.close()

    def _again(self, who: sources.Who, type_: str, key: str) -> Job | None:
        """The job that the same order made already."""
        return Job.objects.filter(subject=who.subject, project=who.project, type=type_, idempotency_key=key).first() if key else None

    def _ordered(self, request: httpx.Request, asked: Asked, body: Body, key: str) -> httpx.Response:
        """By a person: its service prepares it (its hook create), with the context of who calls, and orders it."""
        who, params = asked.person, body.params()
        type_ = self._type(asked, params)
        for name in ("webhook", "deadline"):
            if params.pop(name, None) is not None:
                raise QueveError(501, t("This platform does not have «{0}» in jobs.", name), "not_implemented")
        if made := self._again(who, type_.name, key):
            return adapters.answer(self.json(asked, made), 0)
        only = str(params.pop("estimate_only", "")).lower() in ("1", "true")
        if asked.process:
            raise QueveError(403, t("A service only orders jobs of its types, with their parts."), "forbidden", type="permission_error")
        if not only:
            self._work.not_spent(who)
        said = self._prepared(request, who, type_, body, params, only)
        if only:
            return adapters.answer({"object": "job.estimate", "type": type_.name, "estimated_cost": None, "estimated_end": None,
                                    "parts": len(said.get("parts") or [said.get("split")])}, 0)
        job = self._marked(who, Job.objects.get(pk=said["job"], service=type_.service), key)
        return adapters.answer(self.json(asked, job), 0, status=201)

    def _type(self, asked: Asked, params: dict) -> Type:
        type_ = self._work.types.get(str(params.pop("type", "")))
        if type_ is None or not type_.hooks or not type_.in_jobs_api or (asked.service and type_.service != asked.service):
            raise QueveError(400, t("Unknown type of job."), "unsupported_type")
        return type_

    def _prepared(self, request: httpx.Request, who: sources.Who, type_: Type, body: Body, params: dict, only: bool) -> dict:
        """What the service answers to an order of its type: the job that it has made, or why not."""
        headers = {"authorization": request.headers["Authorization"], **({"origin": o} if (o := request.headers.get("Origin")) else {})}
        context = self._adapter.resolve(type_.service, {"keys": True, "delegate": True, "project": who.project}, headers)
        lent = self._lent(who, type_.service, body, params)
        status, said = distribution.call(type_.service, f"/jobs/{type_.name}/create", {
            "type": type_.name, "context": context, "fields": params, "estimate_only": only, **({"files": lent} if lent else {})})
        if status != 200:
            raise QueveError(503, t("The service of that job does not answer now."), "unavailable")
        if refused := said.get("refused"):
            error = refused.get("error") or {}
            raise QueveError(int(refused.get("status") or 400), str(error.get("message") or "Rechazado."), str(error.get("code") or "invalid_job"))
        return said

    def _marked(self, who: sources.Who, job: Job, key: str) -> Job:
        """With the key of its order; the other one, if the same order came twice at once and that was first."""
        if key:
            try:
                with transaction.atomic():
                    Job.objects.filter(pk=job.pk).update(idempotency_key=key)
            except IntegrityError:
                self._work.cancel(job)
                return self._again(who, job.type, key) or job
        return job

    def _lent(self, who: sources.Who, service: str, body: Body, params: dict) -> list[dict]:
        """The files of an order, as its service gets them: by their reference. Those that come are kept as files of the person; those
        that `file_id` names are already."""
        named = params.pop("file_id", None)
        found = [("file", self._file(who, str(i))) for i in (named if isinstance(named, list) else [named] if named else [])]
        found += [(field.name, self._keep(who, body, field, service=service)) for field in body.files]
        for _, file in found:
            if file.service != service:
                File.objects.filter(pk=file.pk).update(service=service)
        return [{"field": field, "id": f.id, "name": f.name, "size": f.size, "content_type": f.content_type, "sha256": f.sha256} for field, f in found]

    def _ordered_by_its_service(self, asked: Asked, body: Body, own: dict, key: str) -> httpx.Response:
        type_ = self._work.types.get(str(own.get("type", "")))
        if type_ is None or type_.service != asked.service:
            raise QueveError(404, t("«{0}» is not a type of job of {1}.", own.get('type'), asked.service), "unsupported_type")
        who, via = self._payer_of(asked, own)
        if own.get("models"):
            # A delegated token does not say which ones the project allows; that of a program, neither: the platform refuses them.
            here = asked.who is not None and via == "context" and self._adapter.payers
            self._work.allowed(here.who(who.subject, who.project) if here else who, map(str, own["models"]))
        if made := self._again(who, type_.name, key):
            return adapters.answer({**self.json(asked, made), "message": t("Ordered.")}, 0)
        with invalid_body():
            json.dumps([own.get("params"), own.get("metadata")], allow_nan=False)
            fields = {"title": str(own.get("title") or type_.told(type_.label))[:300], "params": dict(own.get("params") or {}), "idempotency_key": key or None}
            if own.get("immediate"):
                job = self._immediate(type_, who, via, fields)
            else:
                job = self._queued(type_, who, via, fields, body, own)
        return adapters.answer({**self.json(asked, job), "message": t("Ordered.")}, 0, status=201)

    def _payer_of(self, asked: Asked, own: dict) -> tuple[sources.Who, str]:
        """The person whose job it is, and how they are paid: who asks, or who a service names (`on_behalf`)."""
        said = own.get("on_behalf")
        if asked.who is not None:
            if said is not None:
                raise QueveError(400, t("«on_behalf» is for ordering without a person in the request."), "invalid_body")
            return asked.who, asked.via
        if said is None:
            return asked.person, ""
        if not isinstance(said, dict) or set(said) != {"project", "subject"} or not all(isinstance(v, str) and v for v in said.values()):
            raise QueveError(400, t("«on_behalf»: {\"project\": <its identifier>, \"subject\": <the person>}."), "invalid_body")
        who = self._work.payers.for_work(said["subject"], said["project"])
        self._in_force(who)
        self._adapter.vault.audit({"at": timezone.now().isoformat(), "service": asked.service, "action": "job.on-behalf", "target": str(own.get("type")),
                                   **said})
        return adapters.usable(who), "context"

    def _immediate(self, type_: Type, who: sources.Who, via: str, fields: dict) -> Job:
        """What the service has already done. Nothing is charged: what it asked the models is already paid."""
        if not type_.immediate:
            raise QueveError(404, t("«{0}» is not an immediate type.", type_.name), "unsupported_type")
        type_.plausible(fields["params"])
        now = timezone.now()
        job = self._work.new(type_, who, via, **fields, status=Job.Status.COMPLETED, now=True, started_at=now, finished_at=now,
                             expires_at=now + timedelta(days=self._work.settings.days))
        job.key = None
        with transaction.atomic():
            job.save(force_insert=True)
            Part.objects.create(job=job, seq=1, kind=f"{type_.name}.immediate", resource="cpu", params=job.params, usage=job.params,
                                status=Part.Status.DONE, told=True)
        return job

    def _queued(self, type_: Type, who: sources.Who, via: str, fields: dict, body: Body, own: dict) -> Job:
        if type_.immediate:
            raise QueveError(400, t("«{0}» is an immediate type.", type_.name), "invalid_body")
        self._limits(type_, who)
        split, held = own.get("split"), bool(own.get("hold"))
        given = [split] if split else list(own.get("parts") or [])
        job = self._work.new(type_, who, via, **fields, state=dict(own.get("metadata") or {}), held=held, now=bool(own.get("now")),
                             status=Job.Status.SPLITTING if split else Job.Status.QUEUED)
        if via == "context":
            self._work.payers.lasting(who.subject, who.project)
        base = self._work.store.of_job(job)
        try:
            self._inputs(job, who, body, own.get("inputs") or {})
            specs = self._specs(job, body, given)
            with transaction.atomic():
                job.save(force_insert=True)
                self._work.add_parts(job, specs)
        except BaseException as e:
            self._work.store.delete(base)
            if isinstance(e, IntegrityError) and (made := self._again(who, type_.name, fields["idempotency_key"] or "")):
                return made
            raise
        self._work.runner.wake()
        return job

    def _inputs(self, job: Job, who: sources.Who, body: Body, inputs: dict) -> None:
        for name, said in inputs.items():
            key = f"{self._work.store.of_job(job)}/{check_name(name)}"
            if "file_id" in said:
                self._work.store.copy(self._work.store.of_file(self._file(who, str(said["file_id"]))), key)
            elif "file" in said:
                self._work.store.write(job, key, body.content(body.file(str(said["file"]))))
            else:
                raise QueveError(501, t("This platform does not have the local data of a node."), "not_implemented")

    def _specs(self, job: Job, body: Body, given: list) -> list[sdk.PartSpec]:
        """The parts that a service gives, each with its input already in the job."""
        found, base = [], self._work.store.of_job(job)
        for n, said in enumerate(given):
            path = str(said.get("input_path") or "")
            spec = sdk.PartSpec(kind=str(said["kind"]), resource=str(said["resource"]), params=dict(said.get("params") or {}), input_path=path,
                                units=said.get("units") or 0)
            self._work.check(spec)
            if (source := said.get("input")) is not None:
                spec.input_path = f"parts/in-{job.pk[-6:]}-{n:05d}"
                length = int(source["length"]) if "start" in source else None
                self._work.store.write(job, f"{base}/{spec.input_path}", body.content(body.file(str(source["file"])), int(source.get("start", 0)), length))
            found.append(spec)
        return found

    def _limits(self, type_: Type, who: sources.Who) -> None:
        """Those by number of its manifest."""
        mine = Job.objects.filter(type=type_.name, project=who.project)
        active = Job.objects.filter(type=type_.name, subject=who.subject, status__in=Job.ACTIVE).count()
        if type_.max_active and active >= type_.max_active:
            raise QueveError(429, t("You already have {0} {1} in progress, the most at once: wait until one "
                                    "ends.", active, type_.told(type_.noun)), "too_many_jobs")
        today = mine.filter(created_at__gte=timezone.now() - timedelta(days=1)).exclude(status=Job.Status.CANCELLED, started_at=None).count()
        if type_.max_per_project_day and today >= type_.max_per_project_day:
            raise QueveError(429, t("The project has already ordered {0} {1} in the last 24 hours, the most per "
                                    "day.", today, type_.told(type_.noun)), "too_many_jobs")

    # -- What is asked to a model -----------------------------------------------------------------------------------------------

    def call(self, request: httpx.Request, asked: Asked, path: str) -> httpx.Response:
        """A request to a model, for when there is room. That of a service, which waits for its answer, is not: it orders a job."""
        if asked.process or (asked.via == "key" and "respond-async" not in request.headers.get("Prefer", "")):
            raise QueveError(501, t("That is not answered here in the same request: order it with the header «Prefer: respond-async», "
                                    "or in a batch."),
                             "only_deferred")
        body = adapters.body_of(request)
        count = body.get("n") if path == "images/generations" and isinstance(body.get("n"), int) else 1
        title = t("{0} images", count) if count and count > 1 else t("An image") if path == "images/generations" else t("A voice")
        job = self._asked(asked, calls.CALL, path, [{"custom_id": "1", "body": body}], title)
        return httpx.Response(202, json=self.json(asked, job), headers={"Preference-Applied": "respond-async", "Location": f"{JOBS}/{job.id}"})

    def _asked(self, asked: Asked, type_: str, path: str, lines: list[dict], title: str, metadata: dict | None = None) -> Job:
        who, kind = asked.person, self._work.types[type_]
        models = {line["body"].get("model") for line in lines}
        if len(models) != 1 or not isinstance(model := next(iter(models)), str) or not model:
            raise QueveError(400, t("«model»: one, and the same in all the requests of a batch."), "invalid_body")
        self._work.allowed(who, [model])
        self._work.not_spent(who)
        self._limits(kind, who)
        job = self._work.new(kind, who, asked.via, title=title[:300], status=Job.Status.QUEUED, now=type_ == calls.CALL, state={"metadata": metadata},
                             params={"path": f"/v1/{path}", "model": model, "requests": {"total": len(lines)}})
        job.service = asked.service
        job.team = self._work.of_the_team(job, who)
        if asked.via == "context":
            self._work.payers.lasting(who.subject, who.project)
        base = self._work.store.of_job(job)
        self._work.store.write(job, f"{base}/input/requests.jsonl", (json.dumps(
            {"custom_id": line["custom_id"], "method": "POST", "url": f"/v1/{path}", "body": line["body"]}, ensure_ascii=False).encode() + b"\n"
            for line in lines))
        try:
            with transaction.atomic():
                job.save(force_insert=True)
                self._work.add_parts(job, [calls.part_of(
                    path, model, len(lines), "input/requests.jsonl", type_ == calls.CALL and offers.at_once(path, lines[0]["body"]))])
        except BaseException:
            self._work.store.delete(base)
            raise
        self._work.runner.wake()
        return job

    def response(self, request, asked: Asked, job_id: str) -> httpx.Response:
        """What the model answered to a request, as it would have at once."""
        job = self._job(asked, job_id)
        if job.type != calls.CALL or job.status != Job.Status.COMPLETED:
            raise QueveError(409, t("That job does not have an answer (state: {0}).", job.status), "not_completed")
        record = next(calls.Hooks(self._work).records(job, job.state["answer"]))
        if isinstance(record["response"]["body"].get("audio"), dict):
            kind, content = calls.made(record)[0]
            return httpx.Response(200, content=content, headers={"Content-Type": calls.MIMES.get(kind, "application/octet-stream"),
                                                                 "X-Content-Type-Options": "nosniff"})
        return adapters.answer(record["response"]["body"], 0)

    def batch(self, request: httpx.Request, asked: Asked) -> httpx.Response:
        """As in queve, its requests may come in its body (`requests`)."""
        if asked.process:
            raise QueveError(501, t("A service orders jobs of its types."), "not_implemented")
        body = adapters.body_of(request)
        path = str(body.get("endpoint") or "").removeprefix("/v1/")
        if path not in calls.ENDPOINTS:
            raise QueveError(400, f"«endpoint»: {', '.join(f'/v1/{p}' for p in calls.ENDPOINTS)}.", "invalid_body")
        with invalid_body():
            lines = body.get("requests")
            if lines is None:
                source = self._work.store.read(self._work.store.of_file(self._file(asked.person, str(body["input_file_id"]))))
                lines = [json.loads(line) for line in source.splitlines() if line.strip()]
            lines = [{"custom_id": str(line["custom_id"])[:200], "body": dict(line["body"])} for line in lines]
        if not 0 < len(lines) <= calls.MAX_LINES or len({line["custom_id"] for line in lines}) != len(lines):
            raise QueveError(400, t("From 1 to {0} requests, each one with its «custom_id».", calls.MAX_LINES), "invalid_body")
        what = t("images") if path == "images/generations" else t("requests")
        metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else None
        title = t("Batch of {0} ({1})", what, len(lines))
        return adapters.answer(calls.batch_json(self._asked(asked, calls.BATCH, path, lines, title, metadata)), 0)

    def _batch(self, asked: Asked, job_id: str) -> Job:
        job = self._job(asked, job_id)
        if job.type != calls.BATCH:
            raise not_found(job_id)
        return job

    def batches(self, request, asked: Asked) -> httpx.Response:
        query, who = parse_qs(request.url.query.decode()), asked.person
        jobs = Job.objects.filter(type=calls.BATCH, subject=who.subject, project=who.project)
        jobs = jobs.filter(service=asked.service) if asked.service else jobs
        if (after := (query.get("after") or [""])[0]) and (anchor := jobs.filter(pk=after).first()):
            jobs = jobs.filter(created_at__lt=anchor.created_at)
        asks = (query.get("limit") or ["20"])[0]
        limit = min(max(int(asks), 1), MAX_IDS) if re.fullmatch("[0-9]{1,9}", asks) else 20
        found = list(jobs[:limit + 1])
        return adapters.answer({"object": "list", "data": [calls.batch_json(job) for job in found[:limit]], "has_more": len(found) > limit}, 0)

    def one_batch(self, request, asked: Asked, job_id: str) -> httpx.Response:
        return adapters.answer(calls.batch_json(self._batch(asked, job_id)), 0)

    def cancel_batch(self, request, asked: Asked, job_id: str) -> httpx.Response:
        job = self._batch(asked, job_id)
        self._work.cancel(job)
        job.refresh_from_db()
        return adapters.answer(calls.batch_json(job), 0)

    def of_a_batch(self, request, asked: Asked, which: str, job_id: str) -> httpx.Response:
        job = self._batch(asked, job_id)
        name = "input/requests.jsonl" if which == "input" else job.state.get("answer")
        if not name or job.status == Job.Status.EXPIRED:
            raise QueveError(404, t("That file does not exist."), "file_not_found")
        return self._work.store.answer(f"{self._work.store.of_job(job)}/{name}", request.headers.get("Range", ""), "application/jsonl", f"{job.id}.jsonl")

    # -- What a service does with its jobs --------------------------------------------------------------------------------------

    def _held(self, asked: Asked, job_id: str) -> Job:
        job = self._own(asked, job_id)
        if not job.held or not job.is_active:
            raise QueveError(409, t("That job has already started."), "invalid_status")
        return job

    def start(self, request, asked: Asked, job_id: str) -> httpx.Response:
        body = Body(request, self._largest())
        try:
            job, own = self._held(asked, job_id), body.own()
            with invalid_body():
                specs = self._specs(job, body, list(own.get("parts") or []))
                with transaction.atomic():
                    if not Job.objects.filter(pk=job.pk, held=True, status__in=Job.ACTIVE).update(
                            held=False, params=dict(own.get("params") or {}), state=dict(own.get("metadata") or {})):
                        raise QueveError(409, t("That job has already started."), "invalid_status")
                    self._work.add_parts(job, specs)
        finally:
            body.close()
        self._work.runner.wake()
        job.refresh_from_db()
        return adapters.answer(self.json(asked, job), 0)

    def discard(self, request, asked: Asked, job_id: str) -> httpx.Response:
        self._work.discard(self._held(asked, job_id))
        return httpx.Response(204)

    def parts(self, request, asked: Asked, job_id: str) -> httpx.Response:
        query, parts = parse_qs(request.url.query.decode()), Part.objects.filter(job=self._own(asked, job_id))
        kind = (query.get("kind") or [""])[0]
        if (query.get("done") or [""])[0] in ("1", "true"):
            parts = parts.filter(status=Part.Status.DONE)
            parts = parts if kind else parts.exclude(kind__endswith=".split").exclude(kind__endswith=".merge")
        return adapters.answer({"data": [{**distribution.part_json(p), "id": str(p.pk)} for p in (parts.filter(kind=kind) if kind else parts)]}, 0)

    def files_of(self, request, asked: Asked, job_id: str) -> httpx.Response:
        folder = check_name((parse_qs(request.url.query.decode()).get("folder") or [""])[0].strip("/"), folder=True)
        names = self._work.store.names(f"{self._work.store.of_job(self._own(asked, job_id))}/{folder}")
        return adapters.answer({"data": [f"{folder}/{name}" for name in names]}, 0)

    def read(self, request, asked: Asked, job_id: str, name: str) -> httpx.Response:
        job = self._own(asked, job_id)
        return self._work.store.answer(f"{self._work.store.of_job(job)}/{check_name(name)}", request.headers.get("Range", ""))

    def write(self, request, asked: Asked, job_id: str, name: str) -> httpx.Response:
        job = self._own(asked, job_id)
        self._work.store.write(job, f"{self._work.store.of_job(job)}/{check_name(name)}", blocks(request))
        return httpx.Response(204)

    # -- The files -----------------------------------------------------------------------------------------------------------------

    def _file(self, who: sources.Who, file_id: str) -> File:
        found = File.objects.filter(pk=file_id, subject=who.subject, project=who.project, expires_at__gt=timezone.now()).first()
        if found is None:
            raise QueveError(404, t("The file {0} does not exist.", file_id[:60]), "file_not_found")
        return found

    def _keep(self, who: sources.Who, body: Body, field, *, service: str = "", purpose: str = "user_data", seconds: float | None = None) -> File:
        longest = self._work.settings.days * 86400
        file = File(id=file_id(), project=who.project, subject=who.subject, service=service, purpose=purpose, size=0, name=(field.filename or t("file"))[-255:],
                    content_type=(field.content_type or "application/octet-stream")[:120],
                    expires_at=timezone.now() + timedelta(seconds=min(seconds or longest, longest)))
        file.size, file.sha256 = self._work.store.write(file, self._work.store.of_file(file), body.content(field))
        file.save(force_insert=True)
        return file

    @staticmethod
    def file_json(file: File) -> dict:
        return {"id": file.id, "object": "file", "bytes": file.size, "created_at": ts(file.created_at), "expires_at": ts(file.expires_at),
                "filename": file.name, "purpose": file.purpose, "status": "processed"}

    def keep(self, request, asked: Asked) -> httpx.Response:
        body = Body(request, self._largest())
        try:
            seconds = str(body.fields.get("expires_after[seconds]") or "")
            if seconds and not re.fullmatch("[0-9]{1,9}", seconds):
                raise QueveError(400, t("expires_after has anchor=created_at and seconds."), "invalid_expires_after")
            purpose = str(body.fields.get("purpose") or "user_data")[:40]
            file = self._keep(asked.person, body, body.file("file"), purpose=purpose, seconds=float(seconds) if seconds else None)
        finally:
            body.close()
        return adapters.answer(self.file_json(file), 0)

    def kept(self, request, asked: Asked) -> httpx.Response:
        files = File.objects.filter(subject=asked.person.subject, project=asked.person.project, expires_at__gt=timezone.now())
        return adapters.answer({"object": "list", "data": [self.file_json(f) for f in files[:1000]], "has_more": files.count() > 1000}, 0)

    def file(self, request, asked: Asked, file_id: str) -> httpx.Response:
        return adapters.answer(self.file_json(self._file(asked.person, file_id)), 0)

    def forget(self, request, asked: Asked, file_id: str) -> httpx.Response:
        self._work.delete_file(self._file(asked.person, file_id))
        return adapters.answer({"id": file_id, "object": "file", "deleted": True}, 0)

    def _content(self, request, file: File) -> httpx.Response:
        return self._work.store.answer(self._work.store.of_file(file), request.headers.get("Range", ""), file.content_type, file.name)

    def content(self, request, asked: Asked, file_id: str) -> httpx.Response:
        return self._content(request, self._file(asked.person, file_id))

    def lent(self, request, asked: Asked, file_id: str) -> httpx.Response:
        file = File.objects.filter(pk=file_id, service=asked.service, expires_at__gt=timezone.now()).first() if asked.process else None
        if file is None:
            raise QueveError(404, t("That file does not exist."), "file_not_found")
        return self._content(request, file)


class invalid_body:
    """What a service says wrong is a 400, not a fault of here."""

    def __enter__(self) -> None:
        pass

    def __exit__(self, kind, error, trace) -> None:
        if isinstance(error, KeyError | TypeError | ValueError | AttributeError):
            raise QueveError(400, t("The request is not valid: {0} {1}", type(error).__name__, error)[:300], "invalid_body") from error


def _type_of(name: str) -> str:
    return TYPES.get(name.rsplit(".", 1)[-1], "application/octet-stream")

