"""The API of the page of each service of media in a project (docs/design/custom-services.md, 4.13.4): what its
component in the shell of queve paints and sends (frontend/), with the token of context of the
person, or with the key of a member. The same form (forms.GenerateForm) validates, and the same functions make it.

    GET  /api/queve/v1/media/{kind}             the form of the service and what can be done now (images, speech,
                                                transcription, video or music)
    POST /api/queve/v1/media/{kind}             `mode`: now (images and speech, at once through the models of queve;
                                                what is made, with a link for an hour) or later (a deferred job, as
                                                POST jobs; the images, a batch of the core that the page orders). The
                                                page asks for one image or a short text to the model itself, with
                                                Prefer: respond-async, wait=N (`call`), where there are deferred jobs
    GET  /api/queve/v1/media/result/{token}    what was made at once, while it lasts, only for who made it

Routes of the SDK (service.route, keys=True): the project of the token of context, or of the key; with a token, what
the project offers by web counts, as in the page; with a key, what it offers by API. What is made at once uses the
models on behalf of the person (ctx.models); what is ordered for later, the public API (ctx.api.jobs: create.py).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone
from django.utils.datastructures import MultiValueDict
from queve_common.texts import language
from queve_service import ACT, MEMBER, QueveError
from queve_service.files import NotFound
from queve_service.forms import errors_json, form_schema
from queve_service.http import ok

from . import conf, create, forms
from . import generate as now
from .kinds import TYPES
from .sdk import service
from .texts import later, t

GONE = later("It is no longer there: what is made at once is deleted in an hour.")


def _kind(ctx, kind: str):
    """The kind, its texts and what can be done of it in the project of who calls (404 if nothing)."""
    info = forms.KINDS.get(kind)
    now_on, later_on = kind in forms.NOW_KINDS, info is not None and forms.deferred_on(kind)
    if info is None or not (now_on or later_on):
        raise QueveError(404, t("There is no service «{0}».", kind), "not_found")
    project = ctx.project_or_refusal()
    if not project.offers(info["service"], api=ctx.via == "key"):
        raise QueveError(404, t("Your project does not offer this service."), "not_found")
    return info, now_on, later_on


def _form(ctx, kind: str, later_on: bool, data=None, files=None) -> forms.GenerateForm:
    return forms.GenerateForm(kind, data, files, later=later_on, marks=service.platform.has("marking@1"),
                              narrated=kind != "video" or _has(ctx, "tts"))


def _has(ctx, use: str) -> bool:
    """Whether there is a model for a use in the project of who calls: another platform may have none."""
    try:
        return bool(ctx.models.default(use))
    except QueveError:
        return False


def _errors(form) -> QueveError:
    general = form.non_field_errors()
    return QueveError(400, general[0] if general else t("Check the form."), "invalid_fields",
                      fields={"form": errors_json(form)})


@service.route(project="", keys=True, person=True, GET=MEMBER, POST=ACT)
def kind_view(request, ctx, kind: str):
    info, now_on, later_on = _kind(ctx, kind)
    if request.method == "POST":
        return _make(request, ctx, kind, now_on, later_on)
    # Another platform may have no prices of its own: then nothing is said of what it costs.
    priced = service.platform.has("prices@1")
    usage, prices = (ctx.api.usage(), ctx.api.prices()) if priced else ({}, {})
    unmarked = str(forms.UNMARKED) if kind in forms.NOW_KINDS and not service.platform.has("marking@1") else ""
    remaining = usage.get("remaining")
    # The images for later: a batch of /v1/images/generations of the core, which the page orders with the token of the
    # person (the Batch API), with the model of images of queve.
    batch = {"endpoint": BATCH_ENDPOINT, "model": ctx.models.default("image")} if kind == "images" and later_on \
        else None
    return ok({
        "kind": kind, "title": str(info["title"]), "help": str(info["help"]), "notice": str(info.get("notice", "")) or unmarked,
        "job_type": info["job"], "batch": batch,
        # One image or a short text: the call that the page makes to the model, which waits a little for its answer.
        "call": forms.call_of(kind, ctx),
        # `mode=now`: what a unit costs at once (an image, a character), its maximum, and why it cannot now.
        "now": {"unit_cost": forms.now_prices(kind, prices)["unit"], "max": forms.now_prices(kind, prices)["max"],
                "refusal": usage.get("refusal") or ""} if now_on else None,
        "waits": str(conf.platform("MEDIA_WAITS")) if kind in forms.NOW_KINDS and later_on else "",
        "later": later_on, "deferred_price": prices.get("deferred_words") or "",
        "remaining": float(remaining) if remaining is not None else None,
        "fields": form_schema(_form(ctx, kind, later_on)),
    })


BATCH_ENDPOINT = "/v1/images/generations"


def _make(request, ctx, kind: str, now_on: bool, later_on: bool):
    mode = request.POST.get("mode", "")
    if mode not in (("now",) if now_on else ()) + (("later",) if later_on else ()):
        raise QueveError(400, t("«mode» has to be «now» or «later», of those that this service has."), "invalid_mode")
    if kind == "images" and mode == "later":
        raise QueveError(400, t("Many images, when possible, are a batch of requests to {0} "
                                "(POST /api/openai/v1/batches).", BATCH_ENDPOINT), "use_batches")
    files = request.FILES
    if request.POST.get("file_id"):         # a file of queve of the person, instead of bringing it
        files = MultiValueDict({"file": ctx.files.given(request)})
    form = _form(ctx, kind, later_on, request.POST, files)
    if not form.is_valid():
        raise _errors(form)
    if mode == "now":
        try:
            made = forms.make_now(form, ctx)
        except now.GenerateError as e:
            if e.exhausted:     # as LiteLLM 1.114.1 answers a budget that ran out (custom-services.md, 4.7)
                raise QueveError(422, e.message, "quota_exceeded", type="budget_exceeded", headers=e.headers) from None
            raise QueveError(503 if e.busy else 400, e.message, "service_busy" if e.busy else "not_made") from None
        return ok({"results": [{"kind": r.kind, "url": _link(ctx, _result_path(r.token))} for r in made],
                   "keep_minutes": now.keep_seconds() // 60})
    return _later(ctx, form)


def _link(ctx, path: str) -> str:
    """The route of what was just made for the person of the page, signed (the browser asks for it without the header), while
    its file lasts; a program sends its key."""
    return path if ctx.via == "key" else ctx.api.link(path, until=time.time() + now.keep_seconds())


def _later(ctx, form):
    """A deferred job of its type, ordered by the public API on behalf of the person (create.py), as POST
    /api/queve/v1/jobs."""
    type_, fields, files = forms.later(form)
    job = create.order(ctx, type_, fields, files, allow_very_low=TYPES[type_].allow_very_low)
    links = {} if ctx.via == "key" else {"links": {"result": ctx.api.link(f"/api/queve/v1/jobs/{job['id']}/result")}}
    return ok({**job, **links, "message": ordered_message(job)}, 201)


def ordered_message(job: dict) -> str:
    """What the page tells of a job just ordered, from its JSON in the API of the jobs (its priority, its estimated
    cost, in credits with two decimals, and its estimated end), as queve says it on its own pages. Only what the platform has: a cost, and
    somebody who tells them."""
    told = t("We will tell you when it ends.") if service.platform.has("notices@1") \
        else t("You can leave the page: you will have it in «Jobs».")
    if not service.platform.has("prices@1"):
        return t("Ordered.") + " " + told
    if job.get("priority") == "very_low":
        return t("Ordered with very low priority, because the quota is spent: it is only done when no other job is waiting, "
                 "so it has no estimated end. It does not spend quota. We will tell you when it ends.")
    cost = _credits(job.get("estimated_cost"))
    said = t("Ordered. Estimated cost: {0} credits; estimated end {1}.", cost, _when(job["estimated_end"])) if job.get("estimated_end") \
        else t("Ordered. Estimated cost: {0} credits.", cost)
    return f"{said} {told}"


def _credits(value) -> str:
    """«50», «12.5», «1,500», «less than 0.01»: the credits for people, with the signs of their language."""
    exact = Decimal(str(value or "0")).quantize(Decimal("0.01"), ROUND_HALF_UP)
    if not exact and Decimal(str(value or "0")) > 0:
        return t("less than 0.01")
    whole, _, cents = f"{exact:,.2f}".partition(".")
    cents = cents.rstrip("0")
    point = "."
    if language() == "es":
        whole, point = whole.replace(",", "."), ","
    return f"{whole}{point}{cents}" if cents else whole


def _when(seconds: int) -> str:
    """An estimated end (seconds since the epoch, as the API gives it), in the time of the institution."""
    local = timezone.localtime(datetime.fromtimestamp(seconds, tz=UTC))
    today = timezone.localdate()
    day = (t("today") if local.date() == today else t("tomorrow") if local.date() == today + timedelta(days=1)
           else t("on {0}", f"{local:%d/%m}" if language() == "es" else f"{local:%d %b}"))
    return t("{0} around {1}", day, f"{local:%H:%M}")


def _result_path(token: str) -> str:
    return f"/api/queve/v1/media/result/{token}"


@service.route(project="", keys=True, person=True, GET=MEMBER)
def result_view(request, ctx, token: str):
    """What was made at once (media/generate.py), while it lasts (an hour), only for who made it; `download=1`, to save
    it."""
    project = ctx.project_or_refusal()
    path = now.result_path(project.id, ctx.person.subject, token)
    if path is None:
        raise QueveError(404, str(GONE), "not_found")
    try:
        extension = path.rsplit(".", 1)[-1]
        return service.files.response(project.id, path, content_type=now.EXTENSIONS[extension],
                                      filename=f"{token}.{extension}" if request.GET.get("download") else "")
    except NotFound:
        raise QueveError(404, str(GONE), "not_found") from None
