"""The jobs and the files, by HTTP: the API for the pages and the programs (api.py), what the frame shows to who signed in, and what an
executor reads and leaves (executors.py)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from queve_common.texts import Texts
from queve_service.errors import QueveError

import adapter as adapters
import sources

from .. import platform, signin, texts
from ..views import asked
from . import calls, distribution
from .api import Asked
from .models import Job, Part
from .paying import Ended, Later
from .store import blocks_of

t = Texts(Path(__file__).resolve().parents[1])

# What of a request says something to the API.
HEADERS = ("Authorization", "Content-Type", "Origin", "Range", "Idempotency-Key", "Prefer")
NOT_GIVEN = {"connection", "transfer-encoding", "content-encoding", "server", "date", "keep-alive"}


def given(found: httpx.Response) -> HttpResponse | StreamingHttpResponse:
    """An answer of httpx as one of Django, by pieces."""
    if found.is_closed or found.is_stream_consumed:
        answer: HttpResponse | StreamingHttpResponse = HttpResponse(found.content, status=found.status_code)
    else:
        def pieces() -> Iterator[bytes]:
            try:
                yield from found.iter_raw()
            finally:
                found.close()
        answer = StreamingHttpResponse(pieces(), status=found.status_code)
    for name, value in found.headers.items():
        if name.lower() not in NOT_GIVEN:
            answer[name] = value
    return answer


@csrf_exempt
def api(request, **_):
    """The whole request, to the adapter, as whoever asks from outside: with their credential, never with the session."""
    headers = {name: request.headers[name] for name in HEADERS if name in request.headers}
    body = blocks_of(request) if request.method in ("POST", "PUT") else None
    return given(platform.adapter().handle(httpx.Request(request.method, f"http://adapter{request.get_full_path()}", headers=headers, content=body)))


# -- The frame -----------------------------------------------------------------------------------------------------------------

def _mine(request, job: str) -> Job:
    found = Job.objects.filter(pk=job, subject=signin.person(request).username).first()
    if found is None:
        raise QueveError(404, t("That job does not exist, or it is not yours."), "not_found")
    return found


def _manages(request, project: str) -> bool:
    """Whether the person is now one of the owners or the editors of a shared project: what is of the team is seen while they are."""
    return any(who.project == project and who.owner and not who.personal for who in platform.who_pays().projects(signin.person(request).username)[0])


def _seen(request, job: str) -> Job:
    """One of their own, or one of their team, which they see and save, and only who ordered it changes."""
    found = Job.objects.filter(pk=job).first()
    if found and (found.subject == signin.person(request).username or found.team and _manages(request, found.project)):
        return found
    return _mine(request, job)


def _images(job: Job) -> list:
    """Where each of the images that it made is in its ZIP (calls.Hooks); none if its result is not one."""
    return job.state.get("images", []) if job.type in calls.TYPES and "zip" in job.results else []


def _shown(job: Job, subject: str = "") -> dict:
    """A job as the frame shows it to `subject`, who ordered it if nobody else is said."""
    type_ = platform.work().types.get(job.type)
    label = job.type if type_ is None else type_.told(type_.label) if type_.service else calls.label(job)
    found = platform.jobs_api().json(Asked("context"), job)
    if subject and subject != job.subject:
        who = get_user_model().objects.filter(username=job.subject).first()
        # The signed link is only of its person, who may not be signed in.
        found |= {"by": who.get_full_name() if who else "", "theirs": True, "links": {"result": f"/frame/jobs/{job.id}/result?"}}
    return {**found, "service": job.service, "type_label": label, "images": len(_images(job)), "team": job.team,
            "waiting": texts.WAITS_FOR_A_GPU if platform.work().waiting(job) else "",
            "goes_on": not found.get("theirs") and platform.work().goes_on(job),
            "result_labels": {name: type_.told(text) for name, text in type_.result_labels.items()} if type_ else {}}


@asked("GET")
def mine(request):
    """The jobs of the person, of one project (`project`) or of all; or, with `team`, those of the others of their team in a project."""
    query, subject = dict(parse_qsl(request.META["QUERY_STRING"])), signin.person(request).username
    if query.get("team"):
        if not _manages(request, query.get("project", "")):
            return {"jobs": [], "has_more": False, "team": False}
        jobs = Job.objects.filter(project=query["project"], team=True).exclude(subject=subject)
    else:
        jobs = Job.objects.filter(subject=subject)
        if query.get("project"):
            jobs = jobs.filter(project=query["project"])
    if query.get("after") and (anchor := jobs.filter(pk=query["after"]).first()):
        jobs = jobs.filter(created_at__lt=anchor.created_at)
    found = list(jobs[:31])
    return {"jobs": [_shown(job, subject) for job in found[:30]], "has_more": len(found) > 30, "team": bool(query.get("team"))}


@asked("GET")
def one(request, job: str):
    """`notice`: what its service says of how it came out."""
    found = _seen(request, job)
    type_ = platform.work().types.get(found.type)
    told = type_ and type_.service and type_.hooks and found.status == Job.Status.COMPLETED
    return {**_shown(found, signin.person(request).username), "notice": distribution.describe(found, "notice") or "" if told else ""}


@asked("POST")
def cancel(request, job: str):
    found = _mine(request, job)
    platform.work().cancel(found)
    found.refresh_from_db()
    return _shown(found)


@asked("POST")
def go_on(request, job: str):
    """A job that ended without anything left to spend, or without who paid it, from where it was."""
    found = _mine(request, job)
    if not platform.work().goes_on(found):
        raise QueveError(409, t("That job cannot go on."), "not_resumable")
    platform.work().go_on(found)
    found.refresh_from_db()
    return _shown(found)


@asked("GET")
def image(request, job: str, n: int):
    """One of the images that a job made, from 1 on, though its result is a ZIP of them all."""
    found, store = _seen(request, job), platform.work().store
    images = _images(found)
    if not 1 <= n <= len(images):
        raise QueveError(404, t("That job does not have that image."), "not_found")
    start, length, kind = images[n - 1]
    return given(store.answer(f"{store.of_job(found)}/{found.results['zip']}", f"bytes={start}-{start + length - 1}",
                              kind.replace("jpg", "jpeg"), t("image-{0}.{1}", n, kind.partition("/")[2]), part=True))


@asked("GET")
def result(request, job: str):
    """What a job of the team made, for another person of it: with their session, and not with the link of who ordered it."""
    found = _seen(request, job)
    who = sources.Who(found.subject, found.project)
    asked_ = httpx.Request("GET", f"http://adapter/?{request.META['QUERY_STRING']}", headers={k: v for k, v in request.headers.items() if k == "Range"})
    return given(platform.jobs_api().result(asked_, Asked("context", who=who), found.id))


@asked("POST")
def delete(request, job: str):
    """A job that has ended, with what it was given and what it made; what the platform still has of it goes too (away.py)."""
    found = _mine(request, job)
    if found.is_active:
        raise QueveError(409, t("That job has not ended: cancel it before deleting it."), "not_ended")
    platform.work().discard(found)
    return {"deleted": job}


# -- An executor ---------------------------------------------------------------------------------------------------------------

def _for_executors(view):
    """Only by the internal network: the proxy of the people does not take there, whose name is another one."""
    @csrf_exempt
    def inner(request, token: str, **more):
        try:
            if request.get_host().partition(":")[0] != settings.INTERNAL_HOST:
                raise QueveError(404, t("It does not exist."), "not_found")
            return view(request, platform.work().executors.part_of(token), **more)
        except QueveError as e:
            return e.response()
    return inner


@_for_executors
def part_input(request, part):
    store = platform.work().store
    return given(store.answer(f"{store.of_job(part.job)}/{part.input}", request.headers.get("Range", "")))


@_for_executors
def part_output(request, part):
    store = platform.work().store
    if request.method != "PUT":
        return HttpResponse(status=405)
    store.write(part.job, f"{store.of_job(part.job)}/parts/{part.seq:05d}.out", blocks_of(request))
    return HttpResponse(status=204)


@_for_executors
def part_model(request, part, route: str):
    """A model, asked by the step of a part: with the key of who ordered its job, which the executor never sees."""
    work, content, kind = platform.work(), request.body, request.headers.get("Content-Type", "")
    if request.content_type == "application/json":
        content = json.dumps(work.models.body(route, json.loads(content or b"{}"), part.job.now)).encode()
    else:
        content = work.models.form(route, kind, content, part.job.now)

    def go_on() -> None:
        if not Job.objects.filter(pk=part.job_id, status__in=Job.ACTIVE).exists():
            raise QueveError(409, t("Cancelled."), "cancelled")

    def ask(content: bytes) -> httpx.Response:
        with work.models.turn(go_on), work.models.ask(work.payer(part.job), route, content=content, headers={"Content-Type": kind}) as found:
            found.read()
            return found
    try:
        if ("POST", route) not in adapters.MODELS:
            # The step asks here, as if it were a model, what does it: nobody gave its address (SERVICES_TOOLS).
            raise Ended(texts.WORK_WITHOUT_TOOL.format(part.resource), "step_absent")
        found = ask(content)
        if route == "audio/transcriptions" and (again := work.models.untimed(kind, content, found)):
            found = ask(again)
        return HttpResponse(found.content, status=found.status_code, content_type=found.headers.get("Content-Type", ""))
    except Later as e:
        work.executors.unanswered[part.pk] = e.seconds
        answer = QueveError(503, t("The models do not answer now."), "unavailable").response()
        answer["Retry-After"] = str(int(e.seconds) or 5)
        return answer
    except Ended as e:
        # The part ends here, with its reason, and its job if it has to: the step would only say that a request failed.
        work.part_ended(part, Part.Status.FAILED, error=e.message, code=e.code)
        return QueveError(403, e.message, e.code or "refused", type="permission_error").response()

