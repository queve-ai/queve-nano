"""What the chat asks of queve on the SDK (sdk.py): who may use the chat of a project now (an active member of an
open project that offers the chat), a project as data and the identity of a person in its chat (federated-identity@1).
And the last project whose chat each person entered (models.LastChat), where /chat/ leads them.

The functions of the chat take a project (a Project of the SDK, a project of the Governance in the tests of queve, or
its identifier) and a person (their subject, or someone with one): what they read of them, they ask here."""

from __future__ import annotations

CHAT = "chat"                   # the services of the catalog: the chat (its manifest, [[service]]), and those of
SKILLS = "skills"               # agentplugins that the chat carries, which customise it
CONNECTORS = "connectors"
IN_CHAT = (SKILLS, CONNECTORS)
OWNER = "owner"                 # the role of an owner (the public API)


def slug(project) -> str:
    """The identifier of a project: itself, that of a Project of the SDK (`id`) or that of a project of queve."""
    from queve_service import Project

    if isinstance(project, str):
        return project
    if isinstance(project, Project):
        return project.id
    return getattr(project, "slug", "") or ""


def subject(person) -> str:
    """The subject of a person: itself, or that of someone (a Person of the SDK, a person of queve)."""
    if isinstance(person, str):
        return person
    return getattr(person, "subject", "") or getattr(person, "username", "") or ""


def info(project):
    """The project as data (a Project of the SDK), read now if it is not one already; None if it is not there."""
    from queve_service import Project

    from . import sdk

    if isinstance(project, Project):
        return project
    return sdk.project(slug(project))


def in_chat(project) -> list[str]:
    """The services of agentplugins that the project offers, which customise its chat (its skills, its MCP servers)."""
    return [s for s in IN_CHAT if project.offers(s)]


def may_use(project, person) -> bool:
    """Whether `person` may use the chat of `project` (a project, or its identifier) now."""
    from . import sdk

    found = info(project)
    if found is None or not found.is_active or not found.offers(CHAT):
        return False
    m = sdk.member(found.id, subject(person))
    return m is not None and m.get("status") == "active"


def identity(project, person):
    """The identity of `person` in the chat of `project` if it exists, whether they may use it now or not (who left
    the project keeps it for a while); None if they never entered it."""
    found = identities(project, person=person) if slug(project) and subject(person) else []
    return found[0] if found else None


def identities(project="", *, person="", left_before=None) -> list:
    """The identities that exist in the chat (also of who no longer may use it), of a project, of a person or both;
    with `left_before`, of who left before then (queve_service.identities.Identity: `identity`, what LibreChat takes
    for its user, and `subject`, the person)."""
    from . import sdk

    return sdk.service.identities.list(project=slug(project) if project else "",
                                       subject=subject(person) if person else "", left_before=left_before)


def identities_of(projects) -> dict[str, list]:
    """The identities of several projects, by their identifier, asked in bulk (identities(), of each one)."""
    from . import sdk

    return sdk.service.identities.of_projects([slug(p) for p in projects])


def remember(person, project) -> None:
    from .models import LastChat

    LastChat.objects.update_or_create(person=subject(person), defaults={"project_id": slug(project)})


def last(person) -> str:
    """The identifier of the last project whose chat the person entered, or ""."""
    from .models import LastChat

    found = LastChat.objects.filter(person=subject(person)).first()
    return found.project_id if found is not None else ""
