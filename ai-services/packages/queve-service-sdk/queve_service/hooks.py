"""The receiver of the calls back of queve (config/api/queve-hooks-v1.yaml): what the Governance and the Distribution ask
a service, under /internal/<service>/v1/hooks/, in the process that runs it. queve calls only what the manifest of the
service declares; the receiver calls what the service registered for it, and answers 404 (not_found) to the rest.

    receiver = Receiver("hello", connection)
    @receiver.event("project.deleting")              an event of its [[consumer]]: fn(event)
    @receiver.remaining                              hooks = ["remaining"]: fn(project) -> int, what is left of it
    @receiver.inactive_person                        hooks = ["inactive-person"]: fn(subject) -> int, what went
    @receiver.probe                                  hooks = ["probe"]: fn(project, subject) -> dict
    @receiver.check("hello-greetings")               a [[check]]: fn(now) -> (status, text); status 0, 1 or 2
    @receiver.signal                                 fn(now) -> str ("" if nothing to say)
    @receiver.contribution("service-buttons")        one of `contributions` (any point): fn(project, subject, manage)
    @receiver.periodic("forget-old-greetings")       a [[periodic]]: fn() (the manifest only names it)
    receiver.job_type("greetings", Greetings)        a [[job_type]] (also its `hooks` in the manifest): JobType
    @receiver.served_models                          served-models@1: fn(project, subject, model) -> list or bool

    receiver.handle(method, path, headers, body) -> (status, answer)

**Every call** carries the credential of the process (X-Queve-Service-Token): without it, 403. **The events** come
signed with another key, that of the events (X-Queve-Signature, queve_common.webhooks; Connection.events_key), which
never travels; and before the service gets one the receiver forgets
what the connection keeps of its project and its person (the contexts, the answers of the API, the keys of the data).
**Each call is answered once** by its X-Queve-Delivery: the same delivery again gets the same answer, without calling
the service (the last DELIVERIES of this process; the service still has to take a call twice without effect, since
another replica may get it). A failure of the service is a 500 (failed), which queve tries again.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
import threading
from collections import OrderedDict
from dataclasses import asdict, dataclass, field, is_dataclass
from typing import TYPE_CHECKING

from queve_common.texts import texts_of

from .connection import DELIVERY, TOKEN

from .errors import QueveError

if TYPE_CHECKING:
    from .client import Jobs
    from .files import JobFile

t = texts_of(__file__)

log = logging.getLogger("queve_service.hooks")
# The paths of the calls back (those of queve-hooks-v1.yaml): portal/tests/test_service_contract.py compares them.
PATHS = ("/events", "/remaining", "/inactive-person", "/periodic/{name}", "/checks", "/probe", "/contributions",
         "/jobs/{type}/{hook}", "/jobs/{type}/create", "/served-models")
JOB_HOOKS = ("on_split", "on_part_done", "on_merge", "finish", "describe", "thin_result", "offered")
ASPECTS = ("notice", "summary", "partial", "preview")
POINT = re.compile(r"^[a-z][a-z0-9-]*$")
DELIVERIES = 1000
SIGNATURE = "X-Queve-Signature"


def _error(status: int, message: str, code: str, kind: str = "invalid_request_error") -> tuple[int, dict]:
    return status, {"error": {"message": message, "type": kind, "code": code}}


@dataclass
class Event:
    """An event as the service gets it: its `project` is the identifier of the project (that of the envelope), "" for an
    event that is not of a project."""

    id: str
    type: str
    project: str
    data: dict
    created_at: str = ""

    @property
    def subject(self) -> str:
        """The person of the event (its subject)."""
        return str(self.data.get("subject") or "")


@dataclass
class JobCall:
    """A call of a hook of a type of job: the job (its parameters, its state and its results, as they are), its part, the
    output of the part (on_split, on_merge: `output`, files.JobFile, which reads it from queve by pieces) and, with `offered`, the project; with `describe`, what is asked of it
    (`aspects`). `jobs` is the public API of the
    jobs as the process (its parts and its files). The hook answers with a value (JobUpdate, or what its hook gives):
    what it changes of the job is not written on `job`."""

    hook: str
    job: dict
    part: dict | None = None
    output: JobFile | None = None
    project: str = ""
    aspects: tuple[str, ...] = ()
    jobs: Jobs | None = field(default=None, repr=False)


@dataclass
class Part:
    """A part that the service orders (PartSpec of the contract): what it runs, its resource and its size in the unit
    of the price of its resource (`units`: queve reserves and charges with it)."""

    kind: str
    resource: str
    params: dict = field(default_factory=dict)
    input_path: str = ""
    # Its size in the units of the prices of its resource: by concept, those of [[job_type.cost]] ({"input_tokens":
    # 900, "output_tokens": 200}), each reserved at its price; or one number, at the highest price of the resource.
    units: float | dict = 0

    def as_json(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in ("", {}, 0) or k in ("kind", "resource")}


@dataclass
class JobUpdate:
    """What a hook gives back (JobHookAnswer of the contract): its parts (on_split, on_part_done; finish, the last one),
    what it changes of the job (params, state, results; None: as it was) and, by hook, `describe`, `thin` and
    `offered`. Never a cost: queve prices the parts. (What a job would cost is the parts of `order` with
    `estimate_only`, the only way to estimate.)"""

    parts: list | None = None
    params: dict | None = None
    state: dict | None = None
    results: dict | None = None
    describe: dict | None = None
    thin: dict | None = None
    offered: bool | None = None

    def as_json(self) -> dict:
        found = {}
        if self.parts is not None:
            found["parts"] = [_part_json(p) for p in self.parts]
        for name in ("params", "state", "results", "describe", "thin", "offered"):
            if (value := getattr(self, name)) is not None:
                found[name] = value
        return found


def _part_json(part) -> dict:
    if isinstance(part, Part):
        return part.as_json()
    if isinstance(part, dict):
        return dict(part)
    if is_dataclass(part):              # a queve_common.jobs.PartSpec
        return {k: v for k, v in asdict(part).items() if k in ("kind", "resource", "params", "input_path", "units")
                and v not in ("", {}, 0, None) or k in ("kind", "resource")}
    raise TypeError(f"a part is a Part or a dict, not {type(part).__name__}")


def update_of(hook: str, answer) -> JobUpdate:
    """The JobUpdate of what a hook returned: itself, or its value in the field of its hook (a list of parts, a part,
    a bool, a dict, a text for describe)."""
    if answer is None or isinstance(answer, JobUpdate):
        return answer or JobUpdate()
    if hook in ("on_split", "on_part_done", "finish"):
        return JobUpdate(parts=list(answer) if isinstance(answer, (list, tuple)) else [answer])
    if hook == "offered":
        return JobUpdate(offered=bool(answer))
    if hook == "describe":
        return JobUpdate(describe={"notice": answer} if isinstance(answer, str) else dict(answer))
    if hook == "thin_result":
        return JobUpdate(thin=dict(answer))
    if hook == "on_merge" and isinstance(answer, dict):
        return JobUpdate(results=answer)
    raise TypeError(f"{hook} returned {type(answer).__name__}: give a JobUpdate")


class JobType:
    """The base of a type of job of the service in the SDK: a method for each hook that it has (JOB_HOOKS), which gets
    the JobCall and returns its value (JobUpdate, or that of its hook), and `order(ctx, fields, files, estimate_only)`
    for the jobs ordered by the API of the jobs (POST /api/queve/v1/jobs with its type; its files, files.QueveFile, by
    their field, and those of a field given several times with `files.getlist(name)`: their references, which it reads
    with `open()` or `local()` and gives as they are to `jobs.create(inputs=…)`; queve asks it by
    hooks/jobs/<type>/create): it orders it with `ctx.api.jobs.create(…)` and returns it, or, with `estimate_only`,
    returns the parts that it would order (a list of Part), which queve prices: the only way to estimate a job. A
    refusal: QueveError, with its status, its message and its code. The other hooks the
    Distribution solves by the pattern of the type."""

    name = ""

    def hooks(self) -> list[str]:
        return [h for h in JOB_HOOKS if callable(getattr(self, h, None))]


class Receiver:
    def __init__(self, service: str, connection=None):
        self.service = service
        self.connection = connection
        self.events: dict[str, list] = {}
        self.checks: dict[str, object] = {}
        self.signals: list = []
        self.contributions: dict[str, object] = {}
        self.periodics: dict[str, object] = {}
        self.job_types: dict[str, object] = {}
        self.single: dict[str, object] = {}       # deletion, inactive-person, probe, served-models
        self._answered: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    # -- What the service registers ---------------------------------------------------------------------------

    def event(self, *types: str):
        def wrap(fn):
            for t in types:
                self.events.setdefault(t, []).append(fn)
            return fn
        return wrap

    def _one(self, name: str, fn):
        self.single[name] = fn
        return fn

    def remaining(self, fn):
        return self._one("remaining", fn)

    def inactive_person(self, fn):
        return self._one("inactive-person", fn)

    def probe(self, fn):
        return self._one("probe", fn)

    def served_models(self, fn):
        return self._one("served-models", fn)

    def check(self, name: str):
        def wrap(fn):
            self.checks[name] = fn
            return fn
        return wrap

    def signal(self, fn):
        self.signals.append(fn)
        return fn

    def contribution(self, point: str):
        """What the service adds to a point of the pages of the Governance (any name: the points are open; queve asks
        for those that its pages paint)."""
        if not POINT.match(point):
            raise ValueError(f"{point!r} is not the name of a point (lower case, digits and hyphens)")

        def wrap(fn):
            self.contributions[point] = fn
            return fn
        return wrap

    def periodic(self, name: str):
        def wrap(fn):
            self.periodics[name] = fn
            return fn
        return wrap

    def job_type(self, name: str, cls) -> None:
        self.job_types[name] = cls

    def problems(self, manifest: dict) -> list[str]:
        """What it registered and the manifest does not declare (queve would never call it), and what the manifest
        declares and it did not register (queve would call it and get 404)."""
        consumed = {e for c in manifest.get("consumer", []) for e in c.get("events", [])}
        declared = {
            "event": consumed, "check": {c["name"] for c in manifest.get("check", [])},
            "contribution": set(manifest.get("contributions", [])),
            "periodic": {p["name"] for p in manifest.get("periodic", [])},
            "hook": set(manifest.get("hooks", [])) | ({"served-models"} if manifest.get("served_models") else set()),
            "job type": {k["name"] for k in manifest.get("job_type", []) if k.get("hooks")}}
        registered = {"event": set(self.events), "check": set(self.checks), "contribution": set(self.contributions),
                      "periodic": set(self.periodics), "hook": set(self.single), "job type": set(self.job_types)}
        found = []
        for what in declared:
            found += [f"{what} {n}: registered, not declared" for n in sorted(registered[what] - declared[what])]
            found += [f"{what} {n}: declared, not registered" for n in sorted(declared[what] - registered[what])]
        return found

    # -- The calls ----------------------------------------------------------------------------------------------

    def handle(self, method: str, path: str, headers: dict, body: bytes) -> tuple[int, dict]:
        """The answer to a call back (`path`, under /internal/<service>/v1/hooks), whose body is always a JSON, with the
        references of its files and never their bytes: its status and its JSON."""
        headers = {k.lower(): v for k, v in headers.items()}
        credential = getattr(self.connection, "credential", "")
        if not credential or not hmac.compare_digest(credential.encode(), headers.get(TOKEN.lower(), "").encode()):
            return _error(403, t("The credential of the process is missing."), "forbidden", "permission_error")
        if method != "POST":
            return _error(405, t("Callbacks use POST."), "method_not_allowed")
        delivery = headers.get(DELIVERY.lower(), "")
        if not delivery:
            return _error(400, t("X-Queve-Delivery is missing."), "invalid_request")
        with self._lock:
            if (path, delivery) in self._answered:
                return self._answered[(path, delivery)]
        try:
            answer = self._dispatch(path, headers, body)
        except Exception as e:  # noqa: BLE001 - a failure of the service: queve tries it again
            log.exception("%s %s: the service failed", self.service, path)
            return _error(500, t("The service has failed: {0}.", type(e).__name__), "failed", "server_error")
        if answer[0] < 500 and answer[0] != 403:
            with self._lock:
                self._answered[(path, delivery)] = answer
                while len(self._answered) > DELIVERIES:
                    self._answered.popitem(last=False)
        return answer

    def _dispatch(self, path: str, headers: dict, body: bytes) -> tuple[int, dict]:
        if path == "/events":
            return self._event(headers, body)
        parts = path.strip("/").split("/")
        if parts[0] == "jobs" and len(parts) == 3:
            return self._job(parts[1], parts[2], body)
        given = _json(body)
        if path == "/remaining" and "remaining" in self.single:
            return 200, {"remaining": int(self.single["remaining"](given["project"]))}
        if path == "/inactive-person" and "inactive-person" in self.single:
            return 200, {"deleted": int(self.single["inactive-person"](given["subject"]))}
        if path == "/probe" and "probe" in self.single:
            return 200, {"given": dict(self.single["probe"](given["project"], given["subject"]) or {})}
        if path == "/served-models" and "served-models" in self.single:
            found = self.single["served-models"](given["project"], given.get("subject", ""), given.get("model", ""))
            return 200, ({"serves": bool(found)} if given.get("model") else {"models": list(found)})
        if path == "/checks":
            return self._checks(given)
        if path == "/contributions":
            fn = self.contributions.get(given.get("point", ""))
            if fn is None:
                return _error(404, t("The service does not declare that contribution."), "not_found")
            return 200, {"items": list(fn(given["project"], given.get("subject", ""), bool(given.get("manage"))) or [])}
        if parts[0] == "periodic" and len(parts) == 2:
            fn = self.periodics.get(parts[1])
            if fn is None:
                return _error(404, t("The service does not have that task."), "not_found")
            from queve_common import passes

            try:
                with passes.watching() as watch:
                    result = fn()
            except Exception as e:  # noqa: BLE001 - written down, and the others go on
                log.exception("%s: the periodic task %s failed", self.service, parts[1])
                return 200, {"ok": False, "error": f"{type(e).__name__}: {e}"}
            if error := watch.error():      # some of its things (queve_common.passes, each), already in the log
                return 200, {"ok": False, "error": error}
            try:
                json.dumps(result)
            except (TypeError, ValueError):
                result = None
            return 200, {"ok": True, **({"result": result} if result is not None else {})}
        return _error(404, t("The service does not answer {0}.", path), "not_found")

    def _event(self, headers: dict, body: bytes) -> tuple[int, dict]:
        from queve_common import webhooks

        key = getattr(self.connection, "events_key", "")
        if not key or not webhooks.verify(key, body, headers.get(SIGNATURE.lower(), "")):
            return _error(403, t("The signature of the event is not valid."), "forbidden", "permission_error")
        given = _json(body)
        data = given.get("data") or {}
        event = Event(str(given.get("id", "")), str(given.get("type", "")), str(given.get("project") or ""), data,
                      given.get("created_at", ""))
        self.connection.forget(event.type, project=event.project, subject=event.subject)
        for fn in self.events.get(event.type, []):
            fn(event)
        return 200, {"ok": True}

    def _checks(self, given: dict) -> tuple[int, dict]:
        names = given.get("names")
        checks = []
        for name, fn in self.checks.items():
            if names and name not in names:
                continue
            found = fn(given.get("now"))
            status, text = (found if isinstance(found, tuple) else (getattr(found, "status", 0),
                                                                     getattr(found, "text", "")))
            checks.append({"name": name, "status": int(status), "text": str(text or "")})
        signals = [s for fn in self.signals if (s := fn(given.get("now")))]
        return 200, {"checks": checks, "signals": signals}

    def _job(self, kind: str, hook: str, body: bytes) -> tuple[int, dict]:
        cls = self.job_types.get(kind)
        if cls is None:
            return _error(404, t("The service does not run the type «{0}».", kind), "not_found")
        meta, files = _json(body), Files()
        instance = cls()
        jobs = self.connection.api().jobs if self.connection is not None else None
        if hook == "create":
            from .context import Context
            from .files import QueveFile

            ctx = Context.from_json(meta["context"], self.connection)
            # Its files, by their reference (docs/service-development-guide.md, 13.4): QueveFile, which reads them from queve.
            for given in meta.get("files") or ():
                files.add(str(given.get("field") or "file"), QueveFile.from_json(self.connection, given))
            try:
                made = instance.order(ctx, meta.get("fields") or {}, files, bool(meta.get("estimate_only")))
            except QueveError as e:
                return 200, {"refused": {"status": e.status, "error": e.error}}
            if meta.get("estimate_only"):
                if isinstance(made, (list, tuple)):
                    return 200, {"parts": [_part_json(p) for p in made]}
                return 200, {"split": _part_json(made)}
            return 200, {"job": made["id"] if isinstance(made, dict) else str(made)}
        if hook not in JOB_HOOKS or not callable(getattr(instance, hook, None)):
            return _error(404, t("The type «{0}» does not have the hook «{1}».", kind, hook), "not_found")
        part = meta.get("part")
        output = None
        if hook in ("on_split", "on_merge") and part is not None and jobs is not None:
            output = jobs.file(meta["job"]["id"], part.get("output") or "")
        call = JobCall(hook, dict(meta["job"]), part, output, meta.get("project", ""),
                       tuple(meta.get("aspects") or ()), jobs)
        try:
            answer = update_of(hook, getattr(instance, hook)(call))
        except QueveError as e:
            return 200, {"refused": {"status": e.status, "error": e.error}}
        return 200, answer.as_json()


def _json(body: bytes) -> dict:
    found = json.loads(body or b"{}")
    if not isinstance(found, dict):
        raise ValueError("the body is not a JSON object")
    return found


class Files(dict):
    """The files of an order (`order(…, files, …)`): by the name of their field, the last one (`files["file"]`), and
    all of a field that comes several times with `getlist` (`files.getlist("file")`: a batch of documents), as Django
    gives them."""

    def __init__(self):
        super().__init__()
        self._all: dict[str, list] = {}

    def add(self, name: str, value) -> None:
        self._all.setdefault(name, []).append(value)
        self[name] = value

    def getlist(self, name: str) -> list:
        return list(self._all.get(name, [self[name]] if name in self else []))
