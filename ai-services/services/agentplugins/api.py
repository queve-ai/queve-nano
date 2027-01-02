"""The skills of the chat of a project by the API of management (docs/design/custom-services.md, 4.15; skills.md):
what its owners create in the web, with the same form and the same functions (service.py), copied to the chat of the
project. Off (FEATURE_AGENTPLUGINS), 404. The routes are those of the API of management (/api/queve/v1/projects/<ref>/
skills…), on the SDK (sdk.py): the context of each request (who calls, the project and what they may in it), with the
token of context that the pages of the shell give, a token of management or a signed link; never the session."""

from __future__ import annotations

from django.http import HttpResponse
from queve_service import MEMBER, QueveError, features
from queve_service.forms import errors_json, form_schema, form_text
from queve_service.http import check_keys, json_body, ok, require_open, when

from . import service
from .forms import SkillForm
from .models import Skill
from .platform import BY_NAME, PLATFORM
from .sdk import FEATURE
from .sdk import service as sdk
from .texts import t

SKILL_FIELDS = ("name", "title", "description", "instructions", "only_when_asked")
MANAGE = "projects:write"


def skill_json(skill, manage: bool = True) -> dict:
    """A skill of the project. Its instructions, only for who manages it: the members see what it is for and how to ask
    for it (docs/design/skills.md, 2)."""
    return {"name": skill.name, "title": skill.title, "description": skill.description,
            **({"instructions": skill.instructions} if manage else {}), "only_when_asked": skill.only_when_asked,
            "created_at": when(skill.created_at), "updated_at": when(skill.updated_at)}


def _platform(project_id: str) -> list[dict]:
    on = set(service.platform_on(project_id))
    return [{"name": s.name, "title": s.title, "description": s.description, "on": s.name in on} for s in PLATFORM]


def _skill_form(project_id: str, body: dict, skill=None):
    check_keys(body, SKILL_FIELDS)
    if "only_when_asked" in body and not isinstance(body["only_when_asked"], bool):
        raise QueveError(400, t("«only_when_asked» has to be true or false."), "invalid_body")
    current = {k: getattr(skill, k) for k in SKILL_FIELDS} if skill else {}
    data = {k: form_text(body.get(k, current.get(k, ""))) for k in SKILL_FIELDS}
    form = SkillForm(data, instance=skill, project=project_id)
    if not form.is_valid():
        raise QueveError(400, t("Some fields are not valid."), "invalid_fields", fields={"skill": errors_json(form)})
    return form


def _save_skill(ctx, project_id: str, form, skill=None):
    try:
        return service.save(ctx, project_id, form, skill)
    except service.LimitReached as e:
        raise QueveError(409, str(e), "limit_reached") from None


def _described(request, manage: bool, form) -> dict:
    """With ?describe=true, for who manages the project, the fields of the form of a skill (a new one, or this one), to
    paint them (queve_service.forms.form_schema)."""
    return {"form": form_schema(form)} if manage and request.GET.get("describe") == "true" else {}


def available_json(skill) -> dict:
    """A skill that the members of the project can use (one of the platform that it offers, or one of its own)."""
    return {"name": skill.name, "title": skill.title, "description": skill.description,
            "platform": bool(getattr(skill, "platform", False)),
            "only_when_asked": bool(getattr(skill, "only_when_asked", False))}


@sdk.route(GET=MEMBER, POST=MANAGE)
def skills_view(request, ctx, ref: str):
    """GET: every member reads them, as the page of the skills shows them, while the project offers them; who manages
    the project, always (`manage`)."""
    features.require(FEATURE)
    project = ctx.project_or_refusal()
    if request.method == "GET":
        manage = ctx.may(MANAGE)
        offered = service.offered(project)
        if not (offered or manage):
            raise QueveError(404, t("This project does not offer the skills."), "not_found")
        return ok({"offered": offered, "platform": _platform(project.id),
                   "skills": [skill_json(s, manage) for s in Skill.objects.filter(project_id=project.id)],
                   "available": [available_json(s) for s in service.available(project.id)], "manage": manage,
                   "not_offered": project.refusal(service.SKILLS), "max_skills": service.MAX_PROJECT_SKILLS,
                   "members_create": service.SKILLS in project.effective.members_create, "open": project.is_active,
                   **_described(request, manage, SkillForm(project=project.id))})
    require_open(project)
    saved = _save_skill(ctx, project.id, _skill_form(project.id, json_body(request)))
    return ok(skill_json(saved), 201)


@sdk.route(PUT=MANAGE)
def skills_platform_view(request, ctx, ref: str):
    """The skills of the platform that the project offers (the rest, off)."""
    features.require(FEATURE)
    project = ctx.project_or_refusal()
    require_open(project)
    body = json_body(request)
    check_keys(body, ("on",))
    wanted = body.get("on")
    if not isinstance(wanted, list) or not all(isinstance(n, str) for n in wanted):
        raise QueveError(400, t("«on» has to be a list of names of skills of the platform."), "invalid_body")
    unknown = [n for n in wanted if n not in BY_NAME]
    if unknown:
        raise QueveError(400, t("They are not skills of the platform: {0}.", ", ".join(unknown)), "invalid_fields",
                         fields={"skill": {"on": [t("Unknown: {0}.", ", ".join(unknown))]}})
    service.choose_platform(ctx, project.id, wanted)
    return ok({"platform": _platform(project.id)})


@sdk.route(GET=MEMBER, PATCH=MANAGE, DELETE=MANAGE)
def skill_view(request, ctx, ref: str, name: str):
    features.require(FEATURE)
    project = ctx.project_or_refusal()
    skill = Skill.objects.filter(project_id=project.id, name=name.strip().lower()).first()
    if skill is None:
        raise QueveError(404, t("That skill does not exist in the project."), "not_found")
    if request.method == "GET":
        manage = ctx.may(MANAGE)
        if not (service.offered(project) or manage):
            raise QueveError(404, t("That skill does not exist in the project."), "not_found")
        return ok({**skill_json(skill, manage), **_described(request, manage, SkillForm(instance=skill,
                                                                                         project=project.id))})
    require_open(project)
    if request.method == "DELETE":
        service.delete(ctx, project.id, skill)
        return HttpResponse(status=204)
    saved = _save_skill(ctx, project.id, _skill_form(project.id, json_body(request), skill), skill)
    return ok(skill_json(saved))
