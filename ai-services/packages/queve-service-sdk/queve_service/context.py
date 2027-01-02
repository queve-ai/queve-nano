"""The context of a request that reached the service (POST /internal/v1/context; config/api/queve-internal-v1.yaml): one
call per request, kept for the time that its answer says (Cache-Control, at most MAX_AGE) and forgotten earlier by the
events that change it (EVENTS). A request with the key of API of a member is never kept: queve counts each one.

    ctx = connection.context(method="GET", path="/api/queve/v1/projects/0000000042/hello",
                             headers={"authorization": "Bearer …"}, project="0000000042", scope=MEMBER)
    ctx.person, ctx.project, ctx.role, ctx.permissions, ctx.via, ctx.audit
    ctx.deferred, ctx.job         whether it is the execution of a deferred call, and its job (deferred.py)
    ctx.api                       the public API on behalf of the person (the delegated token)
    ctx.models                    the models on behalf of the person in the project (they pay as with their key)
    ctx.may(scope)                whether who calls has a permission of the API of management
    ctx.project_or_refusal()      the project of the route, or Refused with why not

A request that queve does not accept (a token that does not count, a permission that it lacks, the limit per minute of
a key) raises Refused, with the answer to give to it. The session of the web never reaches a service: the proxy takes
the cookies out of its routes, and its pages call its API with the token of context of the person.

**The cache** is by who calls, never by the request: the credential that it carries (its Authorization, or its signed
link: the path and the query), its origin and what the route asks (the project, the permission, the keys, the access
and the delegated token). Two requests of the same person with the same token to two routes of the same project share
their context; two tokens, never.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, fields, replace
from datetime import date
from typing import TYPE_CHECKING

from queve_common.texts import texts_of

from .cache import MISSING, max_age
from .errors import QueveError, Refused

if TYPE_CHECKING:
    from collections.abc import Callable

    from .connection import Connection

t = texts_of(__file__)

# The most that the process keeps a context (x-queve-max-age of the contract), and the events that forget it before.
MAX_AGE = 60
EVENTS = ("member.added", "member.activated", "member.suspended", "member.role-changed", "member.removed",
          "offer.changed", "project.approved", "project.closed", "project.reopened", "project.deleting", "person.deleted")
# The headers of the original request that say who calls (those that the contract takes, in lower case): never the
# cookies of the session.
HEADERS = ("authorization", "origin", "x-forwarded-for")
# How a request came (Via of the contract): the same words in the context, its audit and the jobs.
VIA = ("key", "context", "link", "management", "anonymous")
IMPLIED = {"projects:member": "projects:read", "projects:act": "projects:write"}


def _data(cls, given: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in given.items() if k in names})


@dataclass(frozen=True)
class Person:
    subject: str
    name: str = ""
    email: str = ""
    is_staff: bool = False
    is_active: bool = True

    @classmethod
    def from_json(cls, given: dict | None) -> Person | None:
        return _data(cls, given) if given else None


@dataclass(frozen=True)
class Effective:
    """What the project gives its members now (Effective of the public API)."""

    services: tuple[str, ...] = ()
    api: tuple[str, ...] = ()
    members_create: tuple[str, ...] = ()
    chat_models: tuple[str, ...] = ()
    refusals: dict = field(default_factory=dict, compare=False)
    creation_refusals: dict = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class Project:
    """A project, with the names and the values of ProjectForMember of the public API: that of the context of a request
    (ctx.project, with its storage) and what the client gives (api.project, api.projects). What only who manages it sees
    (Project of the public API: its offer, its tags, its members…), by api.get(f"/projects/{id}")."""

    id: str
    url: str = ""
    address: str | None = None
    name: str = ""
    summary: str = ""
    description: str = ""
    status: str = "active"
    personal: bool = False
    in_force: bool = True
    is_deleting: bool = False
    ends_on: str | None = None
    effective: Effective = field(default_factory=Effective)
    storage_mb: int | None = None
    created_at: str | None = None
    closed_at: str | None = None
    deleted_at: str | None = None

    @classmethod
    def from_json(cls, given: dict | None) -> Project | None:
        if not given:
            return None
        given = dict(given)
        given["effective"] = _data(Effective, given.get("effective") or {})
        return _data(cls, given)

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def ref(self) -> str:
        """What names it in an address: its name, or its identifier."""
        return self.address or self.id

    def offers(self, service: str, *, api: bool = False) -> bool:
        """Whether it offers `service` to its members by the web, or by API."""
        return service in (self.effective.api if api else self.effective.services)

    def refusal(self, service: str) -> str:
        """Why it does not offer `service` (for who manages it), or ""."""
        return str(self.effective.refusals.get(service, ""))

    def creation_refusal(self, service: str) -> str:
        """Why its members do not create in `service`, which it offers (for who manages it), or ""."""
        return str(self.effective.creation_refusals.get(service, ""))

    @property
    def ends(self) -> date | None:
        return date.fromisoformat(self.ends_on) if self.ends_on else None


@dataclass(frozen=True)
class Permissions:
    view: bool = False
    manage: bool = False
    create: tuple[str, ...] = ()


@dataclass(frozen=True)
class Context:
    """Who calls a request of the service, as queve says it."""

    via: str
    person: Person | None
    project: Project | None
    role: str | None                  # owner or member (those of the public API); None if not a member
    permissions: Permissions
    scopes: tuple[str, ...] = ()
    audit: dict = field(default_factory=dict, compare=False)
    token: str = field(default="", repr=False, compare=False)
    token_expires: str = ""
    visitor: str = ""
    defaults: dict = field(default_factory=dict, compare=False)
    project_refusal: dict | None = field(default=None, compare=False)
    connection: Connection | None = field(default=None, repr=False, compare=False)
    seen_as: str | None = None        # who is not a member: admin or visitor
    # How to ask the delegated token when it is first needed (ctx.api, ctx.models): the context of the same request
    # with `delegate` (resolve, with delegate="lazy").
    asked: Callable[[], Context] | None = field(default=None, repr=False, compare=False)
    # The same request in another project (within): resolve with another `project`.
    again: Callable[[str, bool | str], Context] | None = field(default=None, repr=False, compare=False)
    # The job of the execution of a deferred call to the service (its token: deferred.py), "" at once.
    job: str = ""

    @classmethod
    def from_json(cls, given: dict, connection=None) -> Context:
        token = given.get("token") or {}
        return cls(via=given["via"], person=Person.from_json(given.get("person")),
                   project=Project.from_json(given.get("project")), role=given.get("role"),
                   permissions=_data(Permissions, given.get("permissions") or {}),
                   scopes=tuple(given.get("scopes") or ()), audit=dict(given.get("audit") or {}),
                   token=token.get("value", ""), token_expires=token.get("expires_at", ""),
                   visitor=given.get("visitor", ""), defaults=dict(given.get("models") or {}),
                   project_refusal=given.get("project_refusal"), connection=connection,
                   seen_as=given.get("seen_as"), job=given.get("job") or "")

    @property
    def deferred(self) -> bool:
        """Whether the request is the execution of a deferred call (queve runs it when there is room; ctx.job, its
        job): the same request, of the same person in the same project, whose answer nobody is waiting for now (a link
        that expires soon makes no sense in it). What it asks the models goes in the job, without doing anything."""
        return bool(self.job)

    @property
    def public(self) -> bool:
        """Whether whoever calls is not a member of its project and sees it as a visitor (anonymous-access@1: also
        nobody): their delegated token is that of the public use of the project, only for the models (ctx.models),
        which the part of its quota for its public use pays."""
        return self.seen_as == "visitor" and self.project is not None

    def within(self, project: str, *, delegate: bool | str = "lazy") -> Context:
        """The context of the same request in another project (a route whose project is that of what it finds, as the
        collection of a public expert): as queve says it for that project; Refused as it refuses it."""
        if self.again is None:
            raise QueveError(500, t("This context does not know which request it is of."), "no_request")
        return self.again(project, delegate)

    def delegated(self) -> str:
        """The delegated token of the person, asked the first time it is needed (a route with delegate="lazy", the one
        by default: a GET that only reads the data of the service signs nothing); with `public`, that of the public
        use of the project."""
        if not self.token and (self.person is not None or self.public) and self.asked is not None:
            again = self.asked()
            object.__setattr__(self, "token", again.token)
            object.__setattr__(self, "token_expires", again.token_expires)
        return self.token

    def person_only(self) -> None:
        """Refused (403 person_only) when nobody acts in it: a token of management, an anonymous visitor."""
        if self.person is None:
            raise Refused(403, t("This request does not act on behalf of a person."), "person_only",
                          type="permission_error")

    @property
    def offered(self) -> bool:
        """Whether its project offers this service by the channel of the request: by API with a key of API (via
        "key"), by the web otherwise (the service of the connection). The execution of a deferred call comes with a token of
        context whoever ordered it, a program with its key or a page, and queve looked at its channel when it was ordered: one
        of the two."""
        if self.project is None:
            return False
        offers = self.project.offers
        return (offers(self.connection.service, api=self.via == "key")
                or self.deferred and offers(self.connection.service, api=True))

    @property
    def offer_refusal(self) -> str:
        """Why its project does not offer this service, "" if it does: the detail to who manages it, a generic reason
        to a member (queve says one or the other)."""
        if self.project is None:
            return ""
        return "" if self.offered else self.project.refusal(self.connection.service)

    @property
    def api(self):
        """The public API on behalf of the person (their delegated token); without one (a token of management, nobody),
        Refused 403 when it is used. For whoever sees the project as a visitor (`public`), only its models."""
        from .client import Api

        if not self.delegated() or (self.public and self.person is None):
            raise Refused(403, t("This request does not act on behalf of a person."), "person_only", type="permission_error")
        return Api(self.connection, self.token, person=self.person.subject if self.person else "",
                   project=self.project.id if self.project else "", defaults=self.defaults or None)

    @property
    def models(self):
        """The models on behalf of the person in the project (/api/openai/v1 with the delegated token); with `public`,
        those of the public use of the project."""
        from .models import Models

        if self.public and self.delegated():
            return Models(self.connection, self.token, self.defaults or None)
        return self.api.models

    @property
    def files(self):
        """The files of queve of the person who calls (files.PersonFiles): what a form names by `file_id`, and what the service
        keeps for them."""
        from .files import PersonFiles

        return PersonFiles(self.api)

    def may(self, scope: str) -> bool:
        return scope in self.scopes or IMPLIED.get(scope, scope) in self.scopes

    def project_or_refusal(self) -> Project:
        if self.project is not None:
            return self.project
        refusal = self.project_refusal or {"status": 404, "error": {"message": t("That project does not exist."),
                                                                    "type": "invalid_request_error",
                                                                    "code": "not_found"}}
        raise Refused.from_error(refusal["status"], refusal["error"], refusal.get("headers"))


def cache_key(connection, body: dict) -> str:
    """The key of a context in the cache: who calls (its credential and its origin; a signed link, by its path and its
    query), the process that asks and what the route asks; never the rest of the request."""
    request = body["request"]
    headers = request.get("headers") or {}
    who = {"credential": headers.get("authorization", ""), "origin": headers.get("origin", ""),
           "process": connection.credential, "service": connection.service}
    if not who["credential"]:
        who["link"] = [request.get("path", ""), request.get("query", "")]
    asked = {k: body[k] for k in ("project", "scope", "keys", "access", "delegate") if k in body}
    return "context:" + hashlib.sha256(json.dumps([who, asked], sort_keys=True).encode()).hexdigest()


def resolve(connection, *, method: str, path: str, query: str = "", headers: dict | None = None, project: str = "",
            scope: str | None = None, keys: bool = False, access: str | None = None,
            delegate: bool | str = "lazy") -> Context:
    """The context of a request, from the cache of the connection or by POST /internal/v1/context. `delegate`: True,
    with the delegated token; "lazy", without it, asked when ctx.api or ctx.models are first used; False, never."""
    request = dict(method=method, path=path, query=query, headers=headers, project=project, scope=scope, keys=keys,
                   access=access)
    asked = (lambda: resolve(connection, **request, delegate=True)) if delegate == "lazy" else None

    def again(other, mode):
        return resolve(connection, **{**request, "project": other}, delegate=mode)

    delegate = delegate is True
    sent = {k.lower(): v for k, v in (headers or {}).items() if k.lower() in HEADERS and v}
    body: dict = {"request": {"method": method.upper(), "path": path, "query": query, "headers": sent}}
    if project:
        body["project"] = project
    if scope:
        body["scope"] = scope
    if keys:
        body["keys"] = True
    if access is not None:
        body["access"] = access
    if delegate:
        body["delegate"] = True
    key = cache_key(connection, body)
    found = connection.cache.get(key)
    if found is MISSING:
        response = connection.call("POST", "context", json=body)
        found = response.json()
        if "refusal" not in found:
            subject = (found.get("person") or {}).get("subject", "")
            connection.cache.put(key, found, max_age(response, MAX_AGE),
                                 projects=[(found.get("project") or {}).get("id", ""), project],
                                 people=[subject], events=EVENTS)
    if "refusal" in found:
        refusal = found["refusal"]
        raise Refused.from_error(refusal["status"], refusal["error"], refusal.get("headers"))
    found_ctx = replace(Context.from_json(found, connection), again=again)
    return replace(found_ctx, asked=asked) if asked is not None else found_ctx
