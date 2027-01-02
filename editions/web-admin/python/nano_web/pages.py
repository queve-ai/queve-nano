"""The own pages: the projects of each person, with what is left of them."""

import asyncio
import logging
import zlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
from jinja2 import Environment, PackageLoader, StrictUndefined
from nano.database import Pool
from nano.gateway import Gateway, Row, administer
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from nano_web import keys, languages, members, offers, opening, people, roles, session
from nano_web.applications import unique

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
    uid: str  # another one if it is deleted and created again
    name: str
    role: roles.Role | None  # nobody chooses it in the personal one
    can_have_keys: bool
    people: int
    keys: int
    spend: float
    budget: float | None
    renewal: datetime | None
    application: str | None = None  # the one with which it was created

    @property
    def personal(self) -> bool:
        return self.role is None

    @property
    def owner(self) -> bool:
        return self.role is roles.Role.OWNER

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


def describe(team: Row, info: dict[str, list[Row]], mine: roles.Mine | None) -> Project:
    """From what LiteLLM says of a project. Without `mine`, it is the personal one."""
    name, renewal = team["team_id"], team["budget_reset_at"]
    return Project(
        id=name,
        uid=unique(team),
        name=team["team_alias"] or name,
        role=mine.role if mine else None,
        can_have_keys=mine.can_have_keys if mine else True,
        people=mine.people if mine else 1,
        keys=sum(
            key["team_id"] == name and not (key["metadata"] or {}).get("chat")
            for key in info["keys"]
        ),
        spend=team["spend"] or 0,
        budget=team["max_budget"],
        renewal=datetime.fromisoformat(renewal) if renewal else None,
        application=mine.application if mine else None,
    )


async def read_projects(
    gateway: Gateway, pool: Pool, person: str
) -> tuple[list[Project], dict[str, list[Row]]]:
    """The projects of a person, with the personal one first, and their keys."""
    mine = await roles.mine(pool, person)
    info, shared = await asyncio.gather(
        gateway.info(person), asyncio.gather(*(gateway.team(project) for project in mine))
    )
    projects = [
        describe(team, info, mine[team["team_id"]]) for team in shared if team
    ]  # one that an administrator has just deleted in LiteLLM is not there
    projects.sort(key=lambda project: project.name.lower())
    personal = [
        describe(team, info, None)
        for team in info["teams"]
        if team["team_id"] == people.PERSONAL + person
    ]
    return [*personal, *projects], info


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
        services=settings.services.get("services"),
        path=request.url.path,
        status=status,
        **values,
    )
    headers = {**HEADERS, "Content-Language": language, "Vary": "Accept-Language, Cookie"}
    return HTMLResponse(html, status, headers)


def show_problem(request: Request, problem: Exception) -> Response:
    status = problem.status_code if isinstance(problem, HTTPException) else 500
    reason = problem.detail if isinstance(problem, HTTPException) else ""
    return render(request, "problem.html", status, only_owners=reason == ONLY_OWNERS)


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
        projects, info = await read_projects(gateway, request.app.state.pool, person["id"])
        # The AI services know it by its uid.
        chosen = next((item for item in projects if project in (item.id, item.uid)), None)
        its = await keys.of_project(gateway, chosen.id) if chosen and chosen.owner else []
    if project and not chosen:
        # The same whether it does not exist or it belongs to others.
        raise HTTPException(404)
    return render(
        request, template, status, person=person, projects=projects, project=chosen,
        personal=next((item for item in projects if item.personal), None),
        keys=keys.read(info, chosen.id, request.app.state.settings.services) if chosen else [],
        its_keys=its,
        **values,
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


async def create_project_key(request: Request) -> Response:
    """Of nobody: a program of the project goes on when who created it leaves."""
    signed_in(request)
    person, form = await own_project(request), await request.form()
    name, days = str(form.get("name", "")).strip(), str(form.get("days", ""))
    if not 0 < len(name) <= keys.NAME or days not in map(str, keys.PERIODS):
        raise HTTPException(422)
    project, settings = request.path_params["project"], request.app.state.settings
    created = await keys.create(
        settings, None, project, name, int(days), limit=read_credit(form), by=person["email"]
    )
    log.info("Person %s: key of the project %s created", person["id"], project)
    values: dict[str, Any] = {
        "created": name,
        "secret": created["key"],
        "periods": keys.PERIODS,
        "name_size": keys.NAME,
    }
    return await show(request, "project.html", project, base_url=settings.base_url, **values)


async def create_key(request: Request) -> Response:
    person = signed_in(request)
    form = await request.form()
    name, days = str(form.get("name", "")).strip(), str(form.get("days", ""))
    if not 0 < len(name) <= keys.NAME or days not in map(str, keys.PERIODS):
        raise HTTPException(422)
    project = request.path_params["project"]
    settings, shared = request.app.state.settings, not project.startswith(people.PERSONAL)
    limited: dict[str, Any] = {}
    if shared:
        # LiteLLM does not know who is in it.
        place = await roles.find(request.app.state.pool, project, person["id"])
        rules = await roles.rules(request.app.state.pool, project)
        if not place or not rules.can_have_keys(place.role):
            raise HTTPException(404)
        if place.role is roles.Role.CONSUMER:
            async with administer(settings) as gateway:
                await offers.write_types(gateway, project, rules.models)
            limited = {"consumer": True}
    try:
        created = await keys.create(
            settings, person["id"], project, name, int(days), as_administrator=shared, **limited
        )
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
    settings = request.app.state.settings
    async with administer(settings) as gateway:
        info = await gateway.info(person["id"])
        # Not the ones that the platform uses for them.
        theirs = {key.token for key in keys.read(info, project, settings.services)}
        if token not in theirs:
            await own_project(request)
            if token not in {key.token for key in await keys.of_project(gateway, project)}:
                raise HTTPException(404)
        # It is theirs, also if they are no longer in the project.
        await gateway.post("/key/delete", {"keys": [token]})
    log.info("Person %s: key revoked in the project %s", person["id"], project)
    return RedirectResponse(f"{session.HOME}/projects/{project}", 303)


ONLY_OWNERS = "only owners"  # what it says, in the page of the problem


async def own_project(request: Request) -> session.Data:
    """The person, if they are an owner of the project. Every page of its people starts here."""
    person = session.current(request)
    if not person:
        raise HTTPException(403)
    project = request.path_params["project"]
    place = await roles.find(request.app.state.pool, project, person["id"])
    if not place:
        raise HTTPException(404)
    if not place.manages:  # they know that the project exists
        raise HTTPException(403, ONLY_OWNERS)
    return person


async def find_member(request: Request) -> roles.Place:
    project, member = request.path_params["project"], request.path_params["member"]
    found = await roles.find(request.app.state.pool, project, member)
    if not found:
        raise HTTPException(404)
    return found


def to_members(request: Request) -> Response:
    return RedirectResponse(
        f"{session.HOME}/projects/{request.path_params['project']}/members", 303
    )


def read_role(form: FormData) -> roles.Role:
    try:
        return roles.Role(str(form.get("role", "")))
    except ValueError:
        raise HTTPException(422) from None


def read_credit(form: FormData) -> float | None:
    text = str(form.get("limit", "")).strip()
    try:
        credit = float(text) if text else None
    except ValueError:
        raise HTTPException(422) from None
    if credit is not None and not 0 <= credit <= members.MAXIMUM:  # neither NaN
        raise HTTPException(422)
    return credit


async def show_members(request: Request, wrong: list[str] | None = None) -> Response:
    if not session.current(request):
        return session.start(request)
    await own_project(request)
    project, pool = request.path_params["project"], request.app.state.pool
    search, number = (
        request.query_params.get("search", "").strip(),
        request.query_params.get("page"),
    )
    async with administer(request.app.state.settings) as gateway:
        page = await members.read(
            gateway, pool, project, search, int(number) if number and number.isdecimal() else 1
        )
        types = await offers.read_types(gateway)
        models = await offers.read_models(gateway, project)
    return await show(
        request, "members.html", project, status=422 if wrong else 200, wrong=wrong or [],
        found=page, search=search, rules=await roles.rules(pool, project),
        days=members.INVITATION_DAYS, roles=list(roles.Role),
        offered=request.app.state.settings.offered, models=list(offers.MODELS),
        of_application=models,
        of_services=offers.states(offers.SERVED_BY, types),
        of_models=offers.states(offers.MODELS, types),
        joined=await roles.joined(pool, project), left_out="left_out" in request.query_params,
        invitations=await members.invitations(pool, project),
    )  # fmt: skip


async def add_members(request: Request) -> Response:
    signed_in(request)
    person, form = await own_project(request), await request.form()
    emails, wrong = members.split_emails(str(form.get("emails", "")))
    if wrong or not 0 < len(emails) <= members.EMAILS:
        return await show_members(request, wrong or [str(len(emails))])
    state, project = request.app.state, request.path_params["project"]
    await members.add(state.settings, state.pool, project, emails, read_role(form), person["id"])
    return to_members(request)


async def set_consumers(request: Request) -> Response:
    """What is for all the consumers."""
    signed_in(request)
    person, form = await own_project(request), await request.form()
    services = offers.chosen(str(name) for name in form.getlist("services"))
    rules = roles.Rules(read_credit(form), form.get("have_keys") == "yes", services)
    rules = replace(
        rules, models=offers.chosen_models(str(name) for name in form.getlist("models"))
    )
    state, project = request.app.state, request.path_params["project"]
    before = await roles.rules(state.pool, project)
    if before.application:
        rules = replace(rules, services=(), have_keys=before.have_keys, models=before.models)
        async with administer(state.settings) as gateway:
            known = {name for name, _ in await offers.read_models(gateway, project)}
            chosen = [name for name in map(str, form.getlist("uses")) if name in known]
            await gateway.post("/team/update", {"team_id": project, "models": chosen})
    await members.set_rules(state.settings, state.pool, project, rules, person["id"])
    return to_members(request)


async def leave_out(request: Request) -> Response:
    signed_in(request)
    person, form = await own_project(request), await request.form()
    good, _ = members.split_emails(str(form.get("email", "")))
    state, project = request.app.state, request.path_params["project"]
    for email in good[:1]:
        await members.leave_out(state.settings, state.pool, project, email, person["id"])
    return RedirectResponse(f"{session.HOME}/projects/{project}/members?left_out=1", 303)


async def cancel_invitation(request: Request) -> Response:
    signed_in(request)
    person = await own_project(request)
    email, project = str((await request.form()).get("email", "")), request.path_params["project"]
    await members.cancel(request.app.state.pool, project, email, person["id"])
    return to_members(request)


async def show_member(request: Request, *, last: bool = False) -> Response:
    if not session.current(request):
        return session.start(request)
    await own_project(request)
    project, pool = request.path_params["project"], request.app.state.pool
    return await show(
        request, "member.html", project, status=422 if last else 200, last=last,
        member=await find_member(request), rules=await roles.rules(pool, project),
        roles=list(roles.Role),
    )  # fmt: skip


async def change_member(request: Request) -> Response:
    signed_in(request)
    person, form = await own_project(request), await request.form()
    member, role, credit = await find_member(request), read_role(form), read_credit(form)
    state = request.app.state
    try:
        await members.change(state.settings, state.pool, member, role, credit, person["id"])
    except roles.LastOwnerError:
        return await show_member(request, last=True)
    return to_members(request)


async def remove_member(request: Request) -> Response:
    signed_in(request)
    person, member = await own_project(request), await find_member(request)
    state = request.app.state
    try:
        await members.remove(
            state.settings, state.pool, member.project, member.person, person["id"]
        )
    except roles.LastOwnerError:
        return await show_member(request, last=True)
    return to_members(request)


async def ask_delete(request: Request, *, wrong: bool = False) -> Response:
    if not session.current(request):
        return session.start(request)
    await own_project(request)
    project = request.path_params["project"]
    return await show(request, "delete.html", project, status=422 if wrong else 200, wrong=wrong)


async def delete_project(request: Request) -> Response:
    signed_in(request)
    person, state = await own_project(request), request.app.state
    project = request.path_params["project"]
    async with administer(state.settings) as gateway:
        team = await gateway.team(project)
    name = (team and team["team_alias"]) or project
    if str((await request.form()).get("name", "")).strip() != name:
        return await ask_delete(request, wrong=True)
    await members.delete(state.settings, state.pool, project, person["id"])
    return RedirectResponse(session.HOME, 303)


async def callback(request: Request) -> Response:
    settings = request.app.state.settings
    try:
        person, response = await session.finish(request)
    except session.SignInError as problem:
        log.warning("Sign-in rejected: %s", problem)
        return render(request, "problem.html", 400, only_owners=False)
    if not people.allowed(person, settings.email_domains):
        log.warning("Person %s: their email is not of an allowed domain", person.id)
        return render(request, "problem.html", 403, only_owners=False)
    async with administer(settings) as gateway:
        await people.welcome(gateway, settings, person)
        await people.accept(gateway, request.app.state.pool, person)
        await opening.leave(settings, gateway, request.app.state.pool, person)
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
    Route(f"{PROJECT}/consumers", guarded(set_consumers), methods=["POST"]),
    Route(f"{PROJECT}/left-out", guarded(leave_out), methods=["POST"]),
    Route(f"{PROJECT}/delete", guarded(ask_delete)),
    Route(f"{PROJECT}/delete", guarded(delete_project), methods=["POST"]),
    Route(f"{PROJECT}/cancel", guarded(cancel_invitation), methods=["POST"]),
    Route(f"{PROJECT}/members/{{member}}", guarded(show_member)),
    Route(f"{PROJECT}/members/{{member}}", guarded(change_member), methods=["POST"]),
    Route(f"{PROJECT}/members/{{member}}/remove", guarded(remove_member), methods=["POST"]),
    Route(f"{PROJECT}/keys", guarded(create_key), methods=["POST"]),
    Route(f"{PROJECT}/project-keys", guarded(create_project_key), methods=["POST"]),
    Route(f"{PROJECT}/keys/{{key}}", guarded(ask_revoke)),
    Route(f"{PROJECT}/keys/{{key}}", guarded(revoke_key), methods=["POST"]),
    Route(session.HOME, guarded(home)),
]
