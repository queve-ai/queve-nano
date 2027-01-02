"""What each project offers of the skills (docs/design/skills.md), for its page and for the services that use them
(their API for the services, internal.py and plugins.py: the chat copies them to LibreChat), and their events. A project
is its identifier; what queve says of it (whether it offers the skills, whether it is open), the Project of the SDK.
"""

from __future__ import annotations

from .models import PlatformSkillOff, Skill
from .platform import BY_NAME, PLATFORM
from .sdk import SKILLS, offers, service
from .texts import t

# Each skill adds some tokens to every message of the chat (its name and description go in the
# catalogue that LibreChat gives the model): a limit, so that a project does not fill the context.
MAX_PROJECT_SKILLS = 30

__all__ = ["MAX_PROJECT_SKILLS", "SKILLS", "available", "choose_platform", "delete", "find", "offered", "platform_on",
           "save", "set_platform"]


def offered(project) -> bool:
    """Whether the project (a Project of the SDK) offers the skills: a custom service, which needs the chat
    (projects/catalog.py, as queve says it), with its feature on."""
    return offers(project, SKILLS)


def platform_on(project_id: str) -> list[str]:
    off = set(PlatformSkillOff.objects.filter(project_id=project_id).values_list("name", flat=True))
    return [s.name for s in PLATFORM if s.name not in off]


def set_platform(project_id: str, names: list[str]) -> None:
    """The skills of the platform that the project offers; the rest, off."""
    wanted = {n for n in names if n in BY_NAME}
    PlatformSkillOff.objects.filter(project_id=project_id, name__in=wanted).delete()
    for skill in PLATFORM:
        if skill.name not in wanted:
            PlatformSkillOff.objects.get_or_create(project_id=project_id, name=skill.name)


def available(project_id: str) -> list:
    """The skills that the members of the project can use, those of the platform first."""
    on = set(platform_on(project_id))
    return [s for s in PLATFORM if s.name in on] + list(Skill.objects.filter(project_id=project_id))


def find(project_id: str, name: str):
    """A skill of the project by its name, or None."""
    name = (name or "").strip().lower()
    for skill in available(project_id):
        if skill.name == name:
            return skill
    return None


# -- Changes, the same from the web and from the API of management (api.py) ---------

class LimitReached(Exception):
    pass


def audit_entry(ctx, action: str, target: str, **details) -> None:
    """Its entry in the audit, with the context of the request (who, how they came); without one (a command of the
    test data), none."""
    if ctx is not None:
        service.audit(ctx, action, target, **details)


def author(ctx) -> str:
    """Who makes something: the person of the request, or the one who made its token of management (its audit)."""
    if ctx is None:
        return ""
    return ctx.person.subject if ctx.person else str((ctx.audit or {}).get("actor") or "")


def save(ctx, project_id: str, form, skill=None) -> Skill:
    """A skill of the project created or changed (with the form already valid), by who calls the request (its context,
    `ctx`), and said to the services that use the skills (the event skill.changed: the chat copies it to LibreChat when
    it is used)."""
    from django.utils import timezone

    if skill is None and Skill.objects.filter(project_id=project_id).count() >= MAX_PROJECT_SKILLS:
        raise LimitReached(t("A project can have {0} skills of its own at most.", MAX_PROJECT_SKILLS))
    saved = form.save(commit=False)
    saved.project_id = project_id
    saved.updated_at = timezone.now()
    if skill is None:
        saved.created_by = author(ctx)
    saved.save()
    audit_entry(ctx, "skills." + ("edit" if skill else "create"), f"{project_id}/{saved.name}")
    service.emit("skill.changed", project_id, {"skill": f"p:{saved.pk}"})
    return saved


def delete(ctx, project_id: str, skill) -> None:
    """A skill of the project deleted, and said (skill.deleted: the chat deletes its copy)."""
    name, pk = skill.name, skill.pk
    skill.delete()
    audit_entry(ctx, "skills.delete", f"{project_id}/{name}")
    service.emit("skill.deleted", project_id, {"skill": f"p:{pk}", "name": name})


def choose_platform(ctx, project_id: str, names: list[str]) -> None:
    """The skills of the platform that the project offers, and said (skill.changed)."""
    set_platform(project_id, names)
    audit_entry(ctx, "skills.platform", project_id, on=",".join(n for n in names if n in BY_NAME))
    service.emit("skill.changed", project_id, {"skill": ""})
