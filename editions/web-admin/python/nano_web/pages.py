"""The own pages: the projects of each person, with what is left of them."""

import logging
import zlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
from jinja2 import Environment, PackageLoader, StrictUndefined
from nano.gateway import administer
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from nano_web import keys, languages, members, people, session

log = logging.getLogger("nano.pages")

PROJECT = f"{session.HOME}/projects/{{project}}"
LANGUAGE = "nano_language"
YEAR = 365 * 24 * 3600
WARNING = 80  # % of the budget
COLORS = (
    "#2563eb", "#c026d3", "#0d9488", "#ea580c", "#7c3aed",
    "#16a34a", "#db2777", "#0284c7", "#ca8a04", "#4f46e5",
)  # fmt: skip
HEADERS = {
    "Cache-Control": "no-store",
    # The attributes `style` have the width of the bars and the colours of the projects.
    "Content-Security-Policy": "default-src 'self'; style-src-attr 'unsafe-inline';"
    " base-uri 'none'; frame-ancestors 'none'; object-src 'none'",
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}
TEMPLATES = Environment(
    loader=PackageLoader("nano_web"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    extensions=["jinja2.ext.i18n"],
)
Handler = Callable[[Request], Awaitable[Response]]


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    personal: bool
    owner: bool
    members: int
    keys: int
    spend: float
    budget: float | None
    renewal: datetime | None

    @property
    def color(self) -> str:
        return COLORS[zlib.crc32(self.id.encode()) % len(COLORS)]

    @property
    def percent(self) -> int:
        """Rounded down, so that 100 always means that nothing is left."""
        return min(int(100 * self.spend / self.budget), 100) if self.budget else 0

    @property
    def near(self) -> bool:
        return self.percent >= WARNING

    @property
    def left(self) -> float:
        return max((self.budget or 0) - self.spend, 0)


def read_projects(info: dict[str, Any], person: str) -> list[Project]:
    """From the answer of LiteLLM about a person. The personal project is the first one."""
    projects = []
    for team in info["teams"]:
        metadata, name = team["metadata"] or {}, team["team_id"]
        # LiteLLM adds its own administrator to every team.
        members = {member["user_id"] for member in team["members_with_roles"]} - {"default_user_id"}
        # The credits of an application are not of who uses it.
        if person not in members or metadata.get("application"):
            continue
        renewal = team["budget_reset_at"]
        projects.append(
            Project(
                id=name,
                name=team["team_alias"] or name,
                personal=name == people.PERSONAL + person,
                owner=person in metadata.get("owners", []),
                members=len(members),
                keys=sum(
                    key["team_id"] == name and not (key["metadata"] or {}).get("chat")
                    for key in info["keys"]
                ),
                spend=team["spend"] or 0,
                budget=team["max_budget"],
                renewal=datetime.fromisoformat(renewal) if renewal else None,
            )
        )
    return sorted(projects, key=lambda project: (not project.personal, project.name.lower()))


def render(request: Request, template: str, status: int = 200, **values: Any) -> Response:
    settings = request.app.state.settings
    language = languages.choose(
        request.cookies.get(LANGUAGE), request.headers.get("Accept-Language", "")
    )
    texts = languages.texts(language)
    page = TEMPLATES.overlay()
    page.install_gettext_callables(texts.gettext, texts.ngettext, newstyle=True)  # type: ignore[attr-defined]
    values = {"person": None, "personal": None} | values
    html = page.get_template(template).render(
        language=language,
        languages=languages.available(),
        number=lambda value, whole=None: languages.number(value, language, whole),
        day=lambda value: languages.day(value, language),
        date=lambda value: languages.date(value, language),
        chat=bool(settings.chat_secret),
        path=request.url.path,
        status=status,
        **values,
    )
    headers = {**HEADERS, "Content-Language": language, "Vary": "Accept-Language, Cookie"}
    return HTMLResponse(html, status, headers)


def show_problem(request: Request, problem: Exception) -> Response:
    status = problem.status_code if isinstance(problem, HTTPException) else 500
    return render(request, "problem.html", status)


def from_here(request: Request) -> bool:
    """Whether a form was sent from these pages, and not from another site."""
    base_url: str = request.app.state.settings.base_url
    return request.headers.get("Origin") == base_url


def signed_in(request: Request) -> session.Data:
    """Who sends a form."""
    person = session.current(request)
    if not from_here(request) or not person:
        raise HTTPException(403)
    return person


def rejection(problem: httpx2.HTTPStatusError) -> HTTPException:
    """LiteLLM says that they cannot do it. Any other problem is a failure of the platform."""
    rejected = problem.response.status_code in {400, 401, 403, 404}
    return HTTPException(404 if rejected else 500)


async def show(
    request: Request, template: str, project: str | None = None, status: int = 200, **values: Any
) -> Response:
    person = session.current(request)
    if not person:
        return session.start(request)
    async with administer(request.app.state.settings) as gateway:
        info = await gateway.info(person["id"])
    projects = read_projects(info, person["id"])
    chosen = next((item for item in projects if item.id == project), None)
    if project and not chosen:
        # The same whether it does not exist or it belongs to others.
        raise HTTPException(404)
    return render(
        request, template, status, person=person, projects=projects, project=chosen,
        personal=next((item for item in projects if item.personal), None),
        keys=keys.read(info, project) if project else [], **values,
    )  # fmt: skip


async def home(request: Request) -> Response:
    return await show(request, "home.html")


async def show_project(request: Request) -> Response:
    values: dict[str, Any] = {
        "created": None,
        "secret": None,
        "periods": keys.PERIODS,
        "name_size": keys.NAME,
    }
    return await show(request, "project.html", request.path_params["project"], **values)


async def create_key(request: Request) -> Response:
    person = signed_in(request)
    form = await request.form()
    name, days = str(form.get("name", "")).strip(), str(form.get("days", ""))
    if not 0 < len(name) <= keys.NAME or days not in map(str, keys.PERIODS):
        raise HTTPException(422)
    project = request.path_params["project"]
    settings = request.app.state.settings
    try:
        created = await keys.create(settings, person["id"], project, name, int(days))
    except httpx2.HTTPStatusError as problem:
        raise rejection(problem) from problem
    log.info("Person %s: key created in the project %s", person["id"], project)
    # Not a redirection: the key is only in this answer, and is not kept anywhere.
    values: dict[str, Any] = {
        "created": name,
        "secret": created["key"],
        "periods": keys.PERIODS,
        "name_size": keys.NAME,
    }
    return await show(request, "project.html", project, base_url=settings.base_url, **values)


async def ask_revoke(request: Request) -> Response:
    return await show(
        request, "revoke.html", request.path_params["project"], token=request.path_params["key"]
    )


async def revoke_key(request: Request) -> Response:
    person = signed_in(request)
    project, token = request.path_params["project"], request.path_params["key"]
    async with administer(request.app.state.settings) as gateway:
        info = await gateway.info(person["id"])
    # LiteLLM would let them delete the key of their chat.
    if token not in {key.token for key in keys.read(info, project)}:
        raise HTTPException(404)
    try:
        await keys.revoke(request.app.state.settings, person["id"], token)
    except httpx2.HTTPStatusError as problem:
        raise rejection(problem) from problem
    log.info("Person %s: key revoked in the project %s", person["id"], project)
    return RedirectResponse(f"{session.HOME}/projects/{project}", 303)


async def own_project(request: Request) -> tuple[session.Data, dict[str, Any]]:
    """The person and a project of which they are an owner, or nothing.

    LiteLLM does not know who the owners are, so every page and form of the members starts here.
    """
    person = session.current(request)
    if not person:
        raise HTTPException(403)
    async with administer(request.app.state.settings) as gateway:
        options = {"team_id": request.path_params["project"]}
        answer = await gateway.client.get("/team/info", params=options)
    if answer.status_code in {400, 404}:
        raise HTTPException(404)
    info: dict[str, Any] = answer.raise_for_status().json()
    if not any(member.id == person["id"] and member.owner for member in members.read(info)):
        raise HTTPException(404)
    return person, info


def find_member(request: Request, info: dict[str, Any]) -> members.Member:
    found = [who for who in members.read(info) if who.id == request.path_params["member"]]
    if not found:
        raise HTTPException(404)
    return found[0]


def to_members(request: Request) -> Response:
    return RedirectResponse(
        f"{session.HOME}/projects/{request.path_params['project']}/members", 303
    )


async def show_members(request: Request, wrong: list[str] | None = None) -> Response:
    if not session.current(request):
        return session.start(request)
    _, info = await own_project(request)
    project = request.path_params["project"]
    return await show(
        request, "members.html", project, status=422 if wrong else 200, wrong=wrong or [],
        members=members.read(info), days=members.INVITATION_DAYS,
        invitations=await members.invitations(request.app.state.pool, project),
    )  # fmt: skip


async def add_members(request: Request) -> Response:
    signed_in(request)
    person, _ = await own_project(request)
    emails, wrong = members.split_emails(str((await request.form()).get("emails", "")))
    if wrong or not 0 < len(emails) <= members.EMAILS:
        return await show_members(request, wrong or [str(len(emails))])
    state, project = request.app.state, request.path_params["project"]
    await members.add(state.settings, state.pool, project, emails, person["id"])
    return to_members(request)


async def cancel_invitation(request: Request) -> Response:
    signed_in(request)
    person, _ = await own_project(request)
    email, project = str((await request.form()).get("email", "")), request.path_params["project"]
    await members.cancel(request.app.state.pool, project, email, person["id"])
    return to_members(request)


async def show_member(request: Request) -> Response:
    if not session.current(request):
        return session.start(request)
    _, info = await own_project(request)
    return await show(
        request, "member.html", request.path_params["project"], member=find_member(request, info)
    )


async def limit_member(request: Request) -> Response:
    signed_in(request)
    person, info = await own_project(request)
    member, text = find_member(request, info), str((await request.form()).get("limit", "")).strip()
    try:
        credit = float(text) if text else None
    except ValueError:
        raise HTTPException(422) from None
    if credit is not None and not 0 <= credit <= members.MAXIMUM:  # neither NaN
        raise HTTPException(422)
    project, settings = request.path_params["project"], request.app.state.settings
    await members.limit(settings, project, member.id, credit, person["id"])
    return to_members(request)


async def remove_member(request: Request) -> Response:
    signed_in(request)
    person, info = await own_project(request)
    member = find_member(request, info)
    if member.owner:  # only an administrator
        raise HTTPException(403)
    settings, project = request.app.state.settings, request.path_params["project"]
    await members.remove(settings, project, member.id, person["id"])
    return to_members(request)


async def ask_delete(request: Request, *, wrong: bool = False) -> Response:
    if not session.current(request):
        return session.start(request)
    await own_project(request)
    project = request.path_params["project"]
    return await show(request, "delete.html", project, status=422 if wrong else 200, wrong=wrong)


async def delete_project(request: Request) -> Response:
    signed_in(request)
    person, info = await own_project(request)
    name = info["team_info"]["team_alias"] or request.path_params["project"]
    if str((await request.form()).get("name", "")).strip() != name:
        return await ask_delete(request, wrong=True)
    state = request.app.state
    await members.delete(state.settings, state.pool, request.path_params["project"], person["id"])
    return RedirectResponse(session.HOME, 303)


async def callback(request: Request) -> Response:
    settings = request.app.state.settings
    try:
        person, response = await session.finish(request)
    except session.SignInError as problem:
        log.warning("Sign-in rejected: %s", problem)
        return render(request, "problem.html", 400)
    if not people.allowed(person, settings.email_domains):
        log.warning("Person %s: their email is not of an allowed domain", person.id)
        return render(request, "problem.html", 403)
    async with administer(settings) as gateway:
        await people.welcome(gateway, settings, person)
        await people.accept(gateway, request.app.state.pool, person)
    return response


async def sign_out(request: Request) -> Response:
    if not from_here(request):
        raise HTTPException(403)
    return session.end(request)


async def set_language(request: Request) -> Response:
    if not from_here(request):
        raise HTTPException(403)
    form = await request.form()
    page, language = str(form.get("page", "")), str(form.get("language", ""))
    # Only to these pages: it could send the person to another site.
    inside = page == session.HOME or page.startswith(session.HOME + "/")
    response = RedirectResponse(page if inside else session.HOME, 303)
    if language in languages.available():
        response.set_cookie(
            LANGUAGE, language, YEAR, path=session.HOME, secure=True, httponly=True, samesite="lax"
        )
    return response


def guarded(handler: Handler) -> Handler:
    """Show the problems as a page, and not as the batches do."""

    async def handle(request: Request) -> Response:
        try:
            return await handler(request)
        except HTTPException as problem:
            return show_problem(request, problem)
        except Exception as problem:
            log.exception("The page failed")
            return show_problem(request, problem)

    return handle


ROUTES = [
    Mount(f"{session.HOME}/static", StaticFiles(directory=Path(__file__).parent / "static")),
    Route(session.CALLBACK, guarded(callback)),
    Route(f"{session.HOME}/sign-out", guarded(sign_out), methods=["POST"]),
    Route(f"{session.HOME}/language", guarded(set_language), methods=["POST"]),
    Route(PROJECT, guarded(show_project)),
    Route(f"{PROJECT}/members", guarded(show_members)),
    Route(f"{PROJECT}/members", guarded(add_members), methods=["POST"]),
    Route(f"{PROJECT}/delete", guarded(ask_delete)),
    Route(f"{PROJECT}/delete", guarded(delete_project), methods=["POST"]),
    Route(f"{PROJECT}/cancel", guarded(cancel_invitation), methods=["POST"]),
    Route(f"{PROJECT}/members/{{member}}", guarded(show_member)),
    Route(f"{PROJECT}/members/{{member}}", guarded(limit_member), methods=["POST"]),
    Route(f"{PROJECT}/members/{{member}}/remove", guarded(remove_member), methods=["POST"]),
    Route(f"{PROJECT}/keys", guarded(create_key), methods=["POST"]),
    Route(f"{PROJECT}/keys/{{key}}", guarded(ask_revoke)),
    Route(f"{PROJECT}/keys/{{key}}", guarded(revoke_key), methods=["POST"]),
    Route(session.HOME, guarded(home)),
]
