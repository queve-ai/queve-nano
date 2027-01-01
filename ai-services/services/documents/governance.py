"""What the documents read of queve, on the SDK (queve_service; docs/service-development-guide.md, 13). The
documents are in a database of their own and keep the project and the person by their identifiers (`project_id`, the
identifier of the project; `created_by` and `person`, the subject of the person), never with a foreign key; every read
of queve that a query of the documents needs (the projects of a person, those that are open, the name of a project to
sort by it) is split in two: queve gives the identifiers, here, and the documents filter with them.

This module keeps the functions that the rest of the documents use (the rules of access, the batches, the ingestion,
the notebooks), with what they need of queve:

- **who calls** is the context of the request (ctx, which its route gets: service.route), as a `Person` that carries
  it: its permissions in the project of the context are those of `ctx.permissions`; in another project, those that
  queve gives of the person (`service.api().member`: their role) and of the project (`effective`);
- **without a request** (a hook, a periodic task, what the tests call directly), the public API as the process
  (`service.api()`: only the projects that approve the services of the documents);
- **the projects**, in bulk (`projects(ids)`), never all of them;
- **the jobs** (`jobs()`), by the public API: on behalf of the person of the context, or as the process on behalf of a
  person that it names (`on_behalf`), with the attributes of the jobs of before (Job).
"""

from __future__ import annotations

import contextvars
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from queve_service import Context, Project, QueveError, Refused

from .sdk import service

# The custom services of the documents and the others that they look at (projects/catalog.py, AI_SERVICES).
EXPERTS, NOTEBOOKS, DOCUMENTS, SPEECH = "experts", "notebooks", "documents", "speech"
# The context of the request in course (the routes and the pages of the documents set it: api/base.py).
current: contextvars.ContextVar = contextvars.ContextVar("documents_context", default=None)


class JobRefused(Exception):
    """A job that queve did not take (the quota, the limits, what is not valid): its message, for the person."""

    def __init__(self, message: str, code: str = "invalid_job", status: int = 400):
        super().__init__(message)
        self.message, self.code, self.status = message, code, status


# -- The people and the projects, as the documents see them -----------------------------------------------------------

@dataclass(eq=False)
class Person:
    """A person of queve (its subject, `username` as before), with the context of the request if it is who calls."""

    username: str
    display_name: str = ""
    email: str = ""
    is_staff: bool = False
    is_active: bool = True
    ctx: Context | None = field(default=None, repr=False)

    is_authenticated = True
    is_anonymous = False

    @property
    def pk(self) -> str:
        return self.username

    def __eq__(self, other) -> bool:
        return other is not None and subject(other) == self.username

    def __hash__(self) -> int:
        return hash(self.username)

    @classmethod
    def of(cls, given, ctx=None) -> Person:
        """From a Person of the SDK (queve_service.Person: the context, api.people)."""
        return cls(given.subject, given.name, given.email, given.is_staff, given.is_active, ctx=ctx)


def person_of(ctx) -> Person | None:
    """The person of a context (None: nobody, or a token of management)."""
    if ctx is None or ctx.person is None:
        return None
    return Person.of(ctx.person, ctx)


@dataclass
class Member:
    """A membership as the public API gives it: the person (subject), their role and their state."""

    person: str
    role: str = "member"
    status: str = "active"

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


def _api():
    """The public API as the process (its credential)."""
    return service.api()


def _ctx_of(user):
    return getattr(user, "ctx", None)


def _in_ctx(user, project_id: str):
    """The context of who calls if it is that person in that project: its permissions say it all."""
    ctx = _ctx_of(user)
    if ctx is not None and ctx.project is not None and ctx.project.id == project_id and ctx.person is not None \
            and ctx.person.subject == subject(user):
        return ctx
    return None


def project_id(project_) -> str:
    """The identifier of a project: given, or of a Project of the SDK (or of anything with its `slug`: the projects of
    the tests, and those of queve in the tests installed)."""
    if isinstance(project_, str):
        return project_
    if isinstance(project_, Project):
        return project_.id
    return getattr(project_, "slug", "") or ""


def as_project(project_) -> Project | None:
    """A Project of the SDK: given, or read by its identifier (project_id)."""
    if project_ is None or isinstance(project_, Project):
        return project_
    return project(project_id(project_))


def project(pid: str) -> Project | None:
    """The project of an identifier, or None (not there, or out of the reach of the documents)."""
    if not pid:
        return None
    ctx = current.get()
    if ctx is not None and ctx.project is not None and ctx.project.id == pid:
        return ctx.project
    try:
        return _api().project(pid)
    except Refused as e:
        if e.status in (403, 404):
            return None
        raise


def projects(project_ids: Iterable[str], **filters) -> dict[str, Project]:
    """The projects of some identifiers, by their identifier (the missing ones are not there), in bulk."""
    ids = [i for i in dict.fromkeys(project_ids) if i]
    if not ids:
        return {}
    found = dict(_api().projects(ids, **filters))
    ctx = current.get()
    if ctx is not None and ctx.project is not None and ctx.project.id in found:
        found[ctx.project.id] = ctx.project          # with its storage and what who calls sees of it
    return found


def attach_projects(rows: Iterable, attribute: str = "") -> list:
    """The rows (collections, or what has one in `attribute`) with the project of each one read once for all."""
    rows = list(rows)
    collections = [getattr(r, attribute) if attribute else r for r in rows]
    found = projects(c.project_id for c in collections if c is not None and "project" not in c.__dict__)
    for c in collections:
        if c is not None and "project" not in c.__dict__:
            c.__dict__["project"] = found.get(c.project_id)
    return rows


def person(subject_: str) -> Person | None:
    """The person of a subject, or None: not there, or deleted (the rows of the documents keep the subject)."""
    if not subject_:
        return None
    ctx = current.get()
    if ctx is not None and ctx.person is not None and ctx.person.subject == subject_:
        return person_of(ctx)
    return people([subject_]).get(subject_)


def people(subjects: Iterable[str]) -> dict[str, Person]:
    return {k: Person.of(v) for k, v in _api().people(subjects).items()}


def subject(user) -> str:
    """The subject of a person (a Person, a user of Django with `username`, or a subject; nobody: "")."""
    if not user:
        return ""
    if isinstance(user, str):
        return user
    if not getattr(user, "is_authenticated", True):
        return ""
    return getattr(user, "username", "") or ""


def membership_status(ctx) -> str:
    """The state of the membership of who calls in the project of the context: active while they may do what a member
    does (the permission projects:act, which queve gives only to an active member)."""
    from queve_service import ACT

    return "active" if ctx.may(ACT) else "suspended"


def member(user, project_) -> Member | None:
    """The membership of the person in the project, or None."""
    who, pid = subject(user), project_id(project_)
    if not who or not pid:
        return None
    ctx = _in_ctx(user, pid)
    if ctx is not None:
        return Member(who, ctx.role, membership_status(ctx)) if ctx.role else None
    try:
        found = _api().member(pid, who)
    except Refused as e:
        if e.status in (403, 404):
            return None
        raise
    return Member(who, found.get("role") or "member", found.get("status") or "active") if found else None


def owners(project_) -> list[Member]:
    """The active owners of a project."""
    try:
        found = _api().members(project_id(project_), role="owner")
    except Refused:
        return []
    return [Member(m["subject"], m.get("role") or "owner", m.get("status") or "active") for m in found
            if m.get("subject")]


def member_projects(user, among: Iterable[str] | None = None) -> set[str]:
    """The active projects of which the person is an active member (of `among`, if given: those of the collections that
    a query looks at). Who calls with a token of context or a key reaches only its project."""
    who = subject(user)
    if not who:
        return set()
    ctx = _ctx_of(user)
    if ctx is not None and ctx.person is not None and ctx.person.subject == who and ctx.via in ("context", "link", "key"):
        if ctx.project is not None and ctx.role and membership_status(ctx) == "active" and ctx.project.status == "active":
            return {ctx.project.id}
        return set()
    if among is None:
        from .models import Collection

        among = Collection.objects.values_list("project_id", flat=True).distinct()
    open_ = set(projects(set(among), status="active"))
    return {pid for pid in open_ if (m := member(who, pid)) is not None and m.is_active}


def is_active_member(user, project_) -> bool:
    """Whether the person is an active member of an active project (its identifier, or one)."""
    if not user or not project_:
        return False
    ctx = _in_ctx(user, project_id(project_))
    if ctx is not None:
        return bool(ctx.role) and membership_status(ctx) == "active" and ctx.project.status == "active"
    found = project(project_id(project_))
    if found is None or not found.is_active:
        return False
    m = member(user, found.id)
    return m is not None and m.is_active


# -- The roles: who sees, manages and creates ----------------------------------------------------------------------

def can_view(user, project_) -> bool:
    """The administration, or a member of the project (also one that is not active yet: suspended)."""
    pid = project_id(project_)
    if not subject(user) or not pid:
        return False
    ctx = _in_ctx(user, pid)
    if ctx is not None:
        return ctx.permissions.view
    if getattr(user, "is_staff", False):
        return True
    return member(user, pid) is not None


def can_manage(user, project_) -> bool:
    """The administration in any project that is not deleted, or an active owner of the project while it is open."""
    pid = project_id(project_)
    if not subject(user) or not pid:
        return False
    ctx = _in_ctx(user, pid)
    if ctx is not None:
        return ctx.permissions.manage
    found = project_ if isinstance(project_, Project) else project(pid)
    if found is None or found.status == "deleted":
        return False
    if getattr(user, "is_staff", False):
        return True
    if not found.is_active:
        return False
    m = member(user, pid)
    return m is not None and m.is_active and m.is_owner


def can_create(user, project_, service_: str) -> bool:
    """Who manages it, in an open project that offers the service; an active member, if an owner lets the members
    create."""
    pid = project_id(project_)
    if not subject(user) or not pid:
        return False
    ctx = _in_ctx(user, pid)
    if ctx is not None:
        return service_ in ctx.permissions.create or (ctx.permissions.manage and ctx.project.status == "active"
                                                       and ctx.project.offers(service_))
    found = project_ if isinstance(project_, Project) else project(pid)
    if found is None or not found.is_active or not found.offers(service_):
        return False
    if can_manage(user, found):
        return True
    m = member(user, pid)
    return m is not None and m.is_active and service_ in found.effective.members_create


# -- What a project offers ---------------------------------------------------------------------------------------------

def info(project_) -> Project | None:
    return as_project(project_)


def offers(project_, service_: str) -> bool:
    found = info(project_)
    return found is not None and found.offers(service_)


def refusal(project_, service_: str) -> str:
    found = info(project_)
    return found.refusal(service_) if found is not None else ""


def creation_refusal(project_, service_: str) -> str:
    found = info(project_)
    return found.creation_refusal(service_) if found is not None else ""


def members_create(project_, service_: str) -> bool:
    found = info(project_)
    return found is not None and service_ in found.effective.members_create


def record(actor, action: str, target: str, **details) -> None:
    """An entry of the audit: with the context of the request, or as the process for the person `actor`."""
    ctx = _ctx_of(actor) or current.get()
    if ctx is not None:
        service.audit(ctx, action, target, **details)
    else:
        service.connection.audit(action, target, subject=subject(actor) or None, **details)


def available_projects(project_ids: Iterable[str] | None = None) -> set[str]:
    """The projects whose dates let their collections be used (docs/design/documents.md, 4.1): active, and not ended.
    Of some identifiers only, if given; if not, those of the collections."""
    if project_ids is None:
        from .models import Collection

        project_ids = Collection.objects.values_list("project_id", flat=True).distinct()
    return set(projects(project_ids, status="active", in_force="true"))


def active_projects(project_ids: Iterable[str] | None = None) -> set[str]:
    if project_ids is None:
        from .models import Collection

        project_ids = Collection.objects.values_list("project_id", flat=True).distinct()
    return set(projects(project_ids, status="active"))


def names(project_ids: Iterable[str]) -> dict[str, str]:
    return {slug: p.name for slug, p in projects(project_ids).items()}


def by_project_name(rows: Iterable, *then: str) -> list:
    """Collections (or what has `project_id`) sorted by the name of their project and then by the attributes `then`."""
    rows = list(rows)
    named = names(r.project_id for r in rows)
    return sorted(rows, key=lambda r: (named.get(r.project_id, "").lower(), r.project_id,
                                       *[(getattr(r, a) or "").lower() if isinstance(getattr(r, a), str)
                                         else getattr(r, a) for a in then]))


def is_person(subject_: str, user) -> bool:
    mine = subject(user)
    return bool(mine) and subject_ == mine


# -- What a person may spend, and the prices -------------------------------------------------------------------------

@dataclass
class Quota:
    remaining: Decimal | None = None
    refusal: str = ""


def quota(project_, person_) -> Quota:
    """What is left to the person in the project now (their delegated token: GET me/usage), and why nothing at once can
    be asked now. Without their context, nothing to say."""
    ctx = _ctx_of(person_) or current.get()
    if ctx is None or ctx.person is None or ctx.person.subject != subject(person_):
        return Quota()
    try:
        found = ctx.api.usage()
    except QueveError:
        return Quota()
    left = found.get("remaining")
    return Quota(None if left is None else Decimal(str(left)), str(found.get("refusal") or ""))


def _prices() -> tuple[dict, Decimal]:
    data = _api().prices()
    units = {}
    for svc in data.get("services", []):
        for row in svc.get("prices", []):
            # A model by its exact name and by its aliases, which have its price.
            for name in (svc["id"], *svc.get("aliases", ())):
                units[(name, row["concept"])] = Decimal(str(row["interactive"])) / Decimal(row.get("per") or 1)
    return units, Decimal(str(data.get("deferred_factor", "0.5")))


def cost(*items: tuple[str, str, float], deferred: bool = True) -> Decimal:
    """What some quantities cost with the list of prices in force (GET prices), to tell the person before they order:
    each item, (price, concept, quantity). Only to show it: queve prices the jobs by what they measure. A platform
    without prices has none to say."""
    if not service.platform.has("prices@1"):
        return Decimal(0)
    units, factor = _prices()
    total = sum((units.get((price, concept), Decimal(0)) * Decimal(str(quantity))
                 for price, concept, quantity in items), Decimal(0))
    return (total * (factor if deferred else 1)).quantize(Decimal("0.000001"))


# -- The jobs ----------------------------------------------------------------------------------------------------------

FINAL = ("completed", "failed", "cancelled", "expired")


def _when(value) -> datetime | None:
    return datetime.fromisoformat(value) if isinstance(value, str) and value else None


def _credits(value) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def _dict(value) -> dict:
    return dict(value) if isinstance(value, dict) else {}


def _results(value) -> dict:
    """Its results: by name (the API gives their names once it is completed)."""
    if isinstance(value, dict):
        return dict(value)
    return {name: name for name in value or ()}


@dataclass
class Job:
    """A job as the public API gives it, with the names of before."""

    id: str
    type: str = ""
    status: str = ""
    title: str = ""
    project: str = ""
    person: str = ""
    params: dict = field(default_factory=dict)
    results: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    estimated_cost: Decimal | None = None
    cost: Decimal | None = None
    error: str = ""
    error_code: str = ""
    url: str = ""
    parts_total: int = 0
    parts_done: int = 0
    created_at: datetime | None = None
    finished_at: datetime | None = None
    estimated_end: datetime | None = None
    expires_at: datetime | None = None
    timed_out: bool = False
    now: bool = False
    api: dict = field(default_factory=dict, repr=False)

    @property
    def is_final(self) -> bool:
        return self.status in FINAL

    @classmethod
    def of(cls, data: dict) -> Job:
        progress = data.get("progress") or {}
        return cls(str(data["id"]), data.get("type") or "", data.get("status") or "", data.get("title") or "",
                   data.get("project") or "", data.get("subject") or "", _dict(data.get("params")),
                   _results(data.get("results")), _dict(data.get("metadata")),
                   _credits(data.get("estimated_cost")), _credits(data.get("cost")), data.get("error") or "",
                   data.get("error_code") or "", data.get("url") or "", int(progress.get("parts_total") or 0),
                   int(progress.get("parts_done") or 0), _when(data.get("created_at")),
                   _when(data.get("finished_at")), _when(data.get("estimated_end")), _when(data.get("expires_at")),
                   bool(data.get("timed_out")), data.get("priority") == "now", data)


@dataclass
class Caller:
    """Who orders a job of the documents: a person in a project, with the context of the request if it is who calls;
    without it, the process orders it on their behalf."""

    project: Project
    person: Person

    @property
    def api(self) -> bool:
        """Whether it asks by the API with a key (the offer of the project by API), not by the web."""
        ctx = self.ctx
        return ctx is not None and ctx.via == "key"

    def offers(self, service_: str) -> bool:
        return self.project.offers(service_, api=self.api)

    @property
    def ctx(self):
        ctx = _ctx_of(self.person) or current.get()
        if ctx is not None and ctx.person is not None and ctx.person.subject == self.person.username \
                and ctx.project is not None and ctx.project.id == self.project.id:
            return ctx
        return None


def caller(project_, person_) -> Caller:
    """Who orders a job of the documents: a person (a subject, or a person) in a project (its identifier, or one)."""
    found = project_ if isinstance(project_, Project) else (project(project_id(project_)) or Project(project_id(project_)))
    who = person_ if isinstance(person_, Person) else Person(subject(person_), ctx=_ctx_of(person_))
    return Caller(found, who)


def caller_of(ctx) -> Caller:
    """Who orders a job in a request: the person and the project of its context."""
    ctx.person_only()
    project_ = ctx.project_or_refusal()
    return Caller(project_, person_of(ctx))


class _Held:
    """What `prepare` gets of a new job held: its identifier, its parameters and its state to change."""

    def __init__(self, made: dict):
        self.id = str(made["id"])
        self.params = dict(made.get("params") or {})
        self.metadata = dict(made.get("metadata") or {})
        self.type, self.project, self.person = made.get("type"), made.get("project"), made.get("subject")


def _refused(e: QueveError) -> JobRefused:
    code = (getattr(e, "error", None) or {}).get("code") if isinstance(getattr(e, "error", None), dict) else ""
    return JobRefused(e.message, code or "invalid_job", e.status)


class Jobs:
    """The jobs of the documents, by the public API (the attributes and the names of before)."""

    @staticmethod
    def _for(who: Caller | None):
        """The API of the jobs: that of the person of the context when it is them, or the process on their behalf."""
        ctx = who.ctx if who is not None else None
        if ctx is not None:
            return ctx.api.jobs, None
        return _api().jobs, ((who.project.id, who.person.username) if who is not None else None)

    def create(self, who: Caller, type: str, *, title: str = "", params: dict | None = None, parts=(), split=None,
               inputs: dict | None = None, metadata: dict | None = None, prepare=None, estimate=None, cost=None,
               now: bool = False, models=(), allow_very_low: bool = True) -> Job:
        """A job of a type of the documents for `who`. Its cost is not said (`cost`, what the page showed, is not
        sent): queve prices what its parts measure (a held job, by `estimate`). `now`: before the queue, at the
        interactive price; `models`, those that the project has to offer. `prepare(job)`: the job is ordered held,
        `prepare` writes its files (write) and changes its params and its state and returns more parts, and then it
        starts; if it raises, the job goes (discard)."""
        jobs, on_behalf = self._for(who)
        extra = {"on_behalf": on_behalf} if on_behalf else {}
        if now:
            extra["now"] = True
        if models:
            extra["models"] = sorted(set(models))
        if not allow_very_low:
            extra["allow_very_low"] = False
        try:
            if prepare is None:
                made = jobs.create(type, title=title[:255], params=dict(params or {}), metadata=dict(metadata or {}),
                                   parts=list(parts) if parts else None, split=split,
                                   inputs=dict(inputs or {}) or None, estimate=estimate, **extra)
            else:
                # Held, with its inputs and without parts (what it reserves, by `estimate` or its first parts), until
                # it is prepared; then it starts with its first parts and those of `prepare`.
                made = jobs.create(type, title=title[:255], params=dict(params or {}), metadata=dict(metadata or {}),
                                   inputs=dict(inputs or {}) or None, hold=True,
                                   estimate=estimate if estimate is not None else (list(parts) or None), **extra)
                held = _Held(made)
                try:
                    more = prepare(held) or []
                except Exception:
                    _api().jobs.discard(held.id)
                    raise
                made = _api().jobs.start(held.id, parts=[*parts, *more] or None, params=held.params,
                                         metadata=held.metadata)
        except QueveError as e:
            raise _refused(e) from None
        return Job.of(made)

    def get(self, id: str) -> Job | None:
        if not id:
            return None
        try:
            return Job.of(_api().jobs.get(str(id)))
        except Refused as e:
            if e.status in (403, 404):
                return None
            raise

    def many(self, ids) -> dict[str, Job]:
        ids = [str(i) for i in ids if i]
        if not ids:
            return {}
        return {k: Job.of(v) for k, v in _api().jobs.many(ids).items()}

    def find(self, who: Caller, type: str = "", limit: int = 20) -> list[Job]:
        """The last jobs of the person in the project (of a type)."""
        if who.ctx is None:
            return []           # the process asks the jobs only by their ids: without the person, none to say
        filters = {"limit": limit, **({"type": type} if type else {})}
        found = [Job.of(j) for j in who.ctx.api.jobs.list(**filters)]
        return [j for j in found if not j.person or j.person == who.person.username]

    def cancel(self, id: str) -> Job:
        try:
            return Job.of(_api().jobs.cancel(str(id)))
        except QueveError as e:
            raise _refused(e) from None

    def read(self, job, name: str) -> bytes:
        return _api().jobs.read(_job_id(job), name)

    def write(self, job, name: str, data) -> str:
        """A file of the job (bytes, text, a path or a file, read from its start), by pieces; its path."""
        return _api().jobs.write(_job_id(job), name, data)

    def file(self, job, name: str):
        """A file of the job, read by pieces (queve_service.files.JobFile)."""
        return _api().jobs.file(_job_id(job), name)

    def files(self, job, folder: str = "") -> list[str]:
        return _api().jobs.files(_job_id(job), folder)

    def outputs(self, job, kind: str = ""):
        return _api().jobs.outputs(_job_id(job), kind)

    def waiting(self, resources) -> int:
        """How many parts wait now in the queue of `resources` (those of every project: GET capacity, `waiting`)."""
        total = 0
        for resource in sorted({str(r) for r in resources if r}):
            try:
                found = _api().get("/capacity", {"resource": resource}).get("resources") or []
                total += sum(int(r.get("waiting") or 0) for r in found)
            except QueveError:
                pass
        return total

    def caller(self, job: Job) -> Caller:
        """Who ordered a job, to order another one for them (its follow-up)."""
        return caller(job.project, job.person)

    def notify(self, person_, message: str) -> None:
        """A notice for the person, in the bell of queve (the jobs of the documents are silent)."""
        who = subject(person_)
        if who:
            try:
                _api().notify(who, message)
            except QueveError:
                pass


def _job_id(job) -> str:
    if isinstance(job, str):
        return job
    if isinstance(job, dict):
        return str(job["id"])
    return str(job.id)


def jobs() -> Jobs:
    return Jobs()


def person_and_project(job) -> tuple:
    """Who ordered a job of the documents (Person) and its project (Project), or None if they are gone."""
    return person(job.person), project(job.project)
