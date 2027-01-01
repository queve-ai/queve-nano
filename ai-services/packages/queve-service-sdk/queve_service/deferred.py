"""A deferred call to a route of the service (docs/design/custom-services.md, 2.15; the guide of development,
6.2): queve runs it when there is room, sending the request as it came with the token of the execution (its context
says the job: ctx.deferred, ctx.job), Idempotency-Key and Queve-Deferred with the job. The service does nothing for it;
what the SDK does in each route (web.route):

- **the idempotency:** the answer of each execution with Idempotency-Key is kept in the table of the SDK
  (state.IdempotentAnswer, queve_service_idempotency) for KEEP_DAYS; the same key again gives the kept answer without
  running the view (with Idempotent-Replayed: true), and the same key at once waits for the first (lock). An answer of
  5xx is not kept: queve tries it again. So the «at least once» of the workers of queve is «once» for the service.
  Only with the token of the execution: an Idempotency-Key at once keeps nothing;
- **deferrable=False:** a route that makes no sense later (a link that expires in a minute, a session) is refused
  with 409 not_deferrable: when it is ordered, if queve asks the service (estimate = true in [deferred]), and otherwise
  when it runs (the job ends with that answer and costs nothing);
- **the question of the reservation** (Queve-Estimate: 1, the same request with the credential of who asks, when they
  order it): answered without running the view, with what `estimate` of the route says (Estimate, its credits; Size,
  a size that queve prices by the history of the route) or its `reserve` (Fixed, History); a route without either,
  with [deferred] of the manifest. queve asks only a service whose [deferred] says `estimate = true`.

    @service.route(POST=ACT, estimate=lambda request, ctx, ref: Size(seconds_of(request), unit="seconds"))
    @service.route(POST=ACT, reserve=Fixed(2))
    @service.route(POST=ACT, deferrable=False)
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta

from queve_common.texts import texts_of

from .errors import QueveError

t = texts_of(__file__)

log = logging.getLogger("queve_service.deferred")

# The headers of queve: the question of the reservation, and the job of an execution (which the context also says).
ESTIMATE = "Queve-Estimate"
DEFERRED = "Queve-Deferred"
IDEMPOTENCY = "Idempotency-Key"
REPLAYED = "Idempotent-Replayed"
# How long the answers are kept: what queve keeps the result of a job (JOBS_RESULT_DAYS, 7 by default); a part is never
# run again after its job ends.
KEEP_DAYS = 7
# What is not kept of an answer: what Django gives again.
NOT_KEPT = {"content-length", "set-cookie"}


def _credits(value, name: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"{name}: a number of credits, 0 or more")
    return value


@dataclass(frozen=True)
class Estimate:
    """The whole estimate of a call, in credits."""
    credits: float

    def __post_init__(self):
        _credits(self.credits, "Estimate.credits")

    def json(self) -> dict:
        return {"credits": self.credits}


@dataclass(frozen=True)
class Size:
    """A size of the call (the seconds of an audio, the seconds by the resolution of a video…): queve reserves it at
    the percentile 90 of the cost per unit of the last deferred calls to the route; the `default` of the route without
    them."""
    size: float
    unit: str

    def __post_init__(self):
        _credits(self.size, "Size.size")
        if not isinstance(self.unit, str) or not self.unit:
            raise ValueError("Size.unit: the name of the unit")

    def json(self) -> dict:
        return {"size": self.size, "unit": self.unit}


@dataclass(frozen=True)
class Fixed:
    """A fixed reservation, in credits."""
    credits: float

    def __post_init__(self):
        _credits(self.credits, "Fixed.credits")

    def json(self) -> dict:
        return {"reserve": self.credits}


@dataclass(frozen=True)
class History:
    """The percentile of the cost of the last deferred calls to the route, `default` credits while it has none (None:
    that of the service)."""
    percentile: int | None = None
    last: int | None = None
    default: float | None = None

    def __post_init__(self):
        if self.percentile is not None and not 0 < self.percentile <= 100:
            raise ValueError("History.percentile: from 1 to 100")
        if self.last is not None and not 0 < self.last <= 50:
            raise ValueError("History.last: from 1 to 50")
        if self.default is not None:
            _credits(self.default, "History.default")

    def json(self) -> dict:
        found = {"reserve": "history"}
        for name in ("percentile", "last", "default"):
            if getattr(self, name) is not None:
                found[name] = getattr(self, name)
        return found


def of_manifest(manifest: dict) -> dict:
    """The reservation of the service ([deferred] of its manifest), for a route that says none."""
    spec = manifest.get("deferred") if isinstance(manifest.get("deferred"), dict) else {}
    found = {"reserve": spec.get("reserve", "history")}
    if "default" in spec:
        found["default"] = spec["default"]
    return found


def estimate_answer(request, ctx, args, kwargs, *, estimate, reserve, deferrable: bool, manifest) -> dict:
    """What the route answers to the question of the reservation."""
    if not deferrable:
        return {"credits": 0, "deferrable": False}      # queve refuses the order
    if estimate is not None:
        found = estimate(request, ctx, *args, **kwargs)
        if not isinstance(found, (Estimate, Size, Fixed, History)):
            raise TypeError(f"the estimator of {request.path} gives an Estimate, a Size, a Fixed or a History, not "
                            f"{found!r}")
        return found.json()
    if reserve is not None:
        return reserve.json()
    return of_manifest(manifest())


def not_deferrable() -> QueveError:
    return QueveError(409, t("This route cannot be asked as deferred: ask it at once."), "not_deferrable")


# -- The idempotency -------------------------------------------------------------------------------------------------

def _model():
    from .state.models import IdempotentAnswer

    return IdempotentAnswer


def database(service: str) -> str:
    from django.db import router

    return router.db_for_write(_model(), service=service)


_local = threading.Lock()
_held: dict[str, list] = {}


@contextmanager
def _locked(db: str, name: str):
    """One execution of a key at a time. In PostgreSQL, a lock of the session (pg_advisory_lock) on the connection of
    the request, which the database frees if the process dies: not a row locked in a transaction around the view,
    which would hide what the view writes from the calls back of queve during it (a job that it orders) and delay its
    events. Elsewhere (SQLite: the tests, the standalone mode, one process), a lock of the process."""
    from django.db import DatabaseError, connections

    connection = connections[db]
    if connection.vendor == "postgresql":
        number = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "big", signed=True)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [number])
        try:
            yield
        finally:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_unlock(%s)", [number])
            except DatabaseError:       # a broken connection frees it as it closes
                log.warning("the lock of %s could not be freed; it goes with its connection", name)
        return
    with _local:
        held = _held.setdefault(name, [threading.Lock(), 0])
        held[1] += 1
    try:
        with held[0]:
            yield
    finally:
        with _local:
            held[1] -= 1
            if not held[1]:
                _held.pop(name, None)


def _replay(found):
    from django.http import HttpResponse

    response = HttpResponse(bytes(found.body), status=found.status)
    for name, value in (found.headers or {}).items():
        response[name] = value
    response[REPLAYED] = "true"
    return response


def _whole(response):
    """The answer with its whole body (a stream, read: nobody waits for its pieces), and its body."""
    from django.http import HttpResponse

    if not getattr(response, "streaming", False):
        return response, response.content
    try:
        body = b"".join(response.streaming_content)
    finally:
        response.close()
    whole = HttpResponse(body, status=response.status_code)
    for name, value in response.items():
        if name.lower() not in NOT_KEPT:
            whole[name] = value
    return whole, body


def once(service: str, job: str, key: str, run):
    """The answer of `run()` for this key of this job: kept the first time (if it is not a 5xx), given again after."""
    from django.utils import timezone

    model, db = _model(), database(service)
    rows = model.objects.using(db)
    with _locked(db, json.dumps([service, job, key])):
        found = rows.filter(service=service, job=job, key=key).first()
        if found is not None:
            return _replay(found)
        response, body = _whole(run())
        if response.status_code < 500:
            rows.filter(service=service, at__lt=timezone.now() - timedelta(days=KEEP_DAYS)).delete()
            rows.create(service=service, job=job, key=key, status=response.status_code, body=body,
                        headers={name: value for name, value in response.items() if name.lower() not in NOT_KEPT})
        return response
