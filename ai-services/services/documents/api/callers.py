"""Who calls the API of the experts (docs/design/documents.md, 11.2), decided here for the five doors. It
gives the Identity of access.py with its channel (page, widget, api); who pays is then service.payer, as
in the web.

queve says who they are (the context of the request of the SDK: service.route, ctx.via; docs/service-development-
guide.md, 13), and the documents decide here what each one may, with the rules of the web:

- Authorization: Bearer sk-…, the API key of a member (projects/apikeys.py): what that person can in the web,
  only in the project of the key. Their questions go to their part of the quota, inside their limits.
- Authorization: Bearer <a token of context> (identity/context.py; docs/design/software-architecture.md, 2.5): the person
  of the token, with what they can in the web, but only in the project of the token, and without the CSRF token (the
  browser does not send it on its own). The pages of queve get it with the session (frontend/src/app/page.ts), and a
  component outside queve with the OAuth of queve.
- ?access=…, a signed link to a file (signed_link): the person and the project of a token of context, for the files
  that the browser asks for by itself (a link to download, the player of the audio, the PDF of the viewer), which do
  not carry the header. The API gives its links signed so to who calls with a token of context.
- Authorization: Bearer qm-…, a token of management with experts:read or experts:write (projects/tokens.py):
  nobody. It reads and manages the experts of the project (not the personal ones) as an owner does, and it
  never asks: there would be nobody to pay.
- Nothing: what is public. The app of queve inside another web (its own page with `frame`) calls with the token of
  context of the person who entered there, as any of its pages; without one, it is nobody.
- A browser in another web (its Origin): only the experts that authorise that web (embed_origins), with CORS and
  without credentials (views.cors).

The session of the portal does not count (docs/design/documents.md, 11.2): a request with only its cookie is that of
nobody, so there is nothing to protect with the CSRF token. So a service can leave the process of the Governance.

A key, a token or another web use an expert only if it has «API access» (Collection.api_access).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlsplit

from django.conf import settings
from queve_service import Context, QueveError

from .. import governance
from ..access import Identity

CONTEXT, KEY, TOKEN, NOBODY = "context", "key", "token", "nobody"
# Who is a person with what they can in the web: a token of context (in its project) and a key (in its project, as a
# program).
PEOPLE = (CONTEXT, KEY)


# The project of a token of context of a project that does not exist: no project has it.
NO_PROJECT = "-"     # no identifier of a project is this
# The parameter of the signed links (Api.link; identity/links.py).
LINK = "access"


@dataclass
class Caller:
    kind: str
    identity: Identity
    ctx: Context | None = field(default=None, repr=False)
    project: str = ""           # a key: the identifier of its project
    origin: str = ""            # another web, from a browser (CORS)

    @property
    def person(self):
        return None if self.identity.anonymous else self.identity.user

    @property
    def actor(self):
        """Who appears in the audit and as the author of what it makes: the person, or who created the token of
        management (the audit of its context says it)."""
        if self.person is not None or self.kind != TOKEN:
            return self.person
        creator = (self.ctx.audit or {}).get("actor", "") if self.ctx is not None else ""
        return governance.Person(username=creator) if creator else None

    @property
    def program(self) -> bool:
        """A key, a token or another web: they use an expert only with «API access»."""
        return self.kind in (KEY, TOKEN) or bool(self.origin)

    def reaches(self, project) -> bool:
        """A key and a token of context reach only their project; a token, those that queve says (the same request in
        that project: ctx.within); the others, whatever the rules of the web say."""
        if project is None or project.status == "deleted":
            return False
        if self.kind == KEY:
            return project.id == self.project
        if self.kind == CONTEXT:
            return project.id == self.identity.within
        if self.kind == TOKEN:
            try:
                found = self.ctx.within(project.id).project_or_refusal()
            except QueveError as e:
                if e.status in (401, 403, 404):
                    return False
                raise              # what queve refuses there, as it says it (a closed project: 409 invalid_status)
            return found.id == project.id
        return True

    def enter(self, project) -> None:
        """What is used in the project of the expert: a token reads in it (Identity.within), and the context of the
        request is that of that project (who pays the public use of its expert: anonymous-access@1)."""
        if self.kind == TOKEN:
            self.identity.within = project.id
        if self.ctx is not None and (self.ctx.project is None or self.ctx.project.id != project.id) \
                and self.kind in (TOKEN, NOBODY):
            try:
                self.ctx = self.ctx.within(project.id)
            except QueveError:
                return
            governance.current.set(self.ctx)

    def audit(self) -> dict:
        """The details that every change of the request carries in the audit (those of its context)."""
        return dict(getattr(self.ctx, "audit", None) or {})


def foreign_origin(request) -> str:
    """The Origin of a browser in another web, or "" (none, or queve itself)."""
    origin = request.headers.get("Origin", "").strip().rstrip("/")
    if not origin:
        return ""
    host = urlsplit(origin).netloc
    if host and host in (urlsplit(getattr(settings, "PUBLIC_URL", "")).netloc, request.get_host()):
        return ""
    return origin


def signed_link(path: str, caller: Caller) -> str:
    """The link to a file of the API (`path`, without a query) for the person of a token of context: only that path,
    until its end. Whoever has it reads that file as that person, so it is given only in the answers to them."""
    return caller.ctx.api.link(path)


def identify(request, ctx) -> Caller:
    """Who calls, from the context of the request (service.route). Never the session of the portal."""
    origin = foreign_origin(request)
    if ctx.via in ("context", "link"):
        # A token of context of a project that does not exist reaches nothing, as anybody who is not a member of one
        # that exists, so that the answer does not tell them apart.
        within = ctx.project.id if ctx.project is not None else NO_PROJECT
        channel = "widget" if request.GET.get("widget") else "page"
        return Caller(CONTEXT, Identity(governance.person_of(ctx), channel=channel, within=within), ctx,
                      origin=origin)
    if ctx.via == "management":
        return Caller(TOKEN, Identity(channel="api", integration=True), ctx, origin=origin)
    if ctx.via == "key":
        project = ctx.project.id if ctx.project is not None else NO_PROJECT
        return Caller(KEY, Identity(governance.person_of(ctx), channel="api", within=project), ctx, project=project,
                      origin=origin)
    channel = "api" if origin else ("widget" if request.GET.get("widget") else "page")
    return Caller(NOBODY, Identity(channel=channel, visitor=ctx.visitor), ctx, origin=origin)
