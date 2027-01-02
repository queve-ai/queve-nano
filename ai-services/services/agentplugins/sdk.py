"""agentplugins on the SDK (queve_service; docs/service-development-guide.md, 13): the service, named once, and
what queve asks it by its calls back (config/api/queve-hooks-v1.yaml, under /internal/agentplugins/v1/hooks/, mounted
by internal.py):

- **project.deleting** (its [[consumer]]): its skills, its choice of those of the platform and its MCP servers of the
  project go, and it says so (POST /internal/v1/deletion); twice, without effect;
- **what is left of a project** (hooks = ["remaining"]), for the final check of its deletion;
- **its cards in «AI services» and «Management»** (contributions = ["custom-cards"]): those of its two custom services
  of the catalog, the skills and the MCP servers, in each project that offers them (docs/design/custom-services.md,
  4.13.2).

What it reads of a project (whether it offers each service, its address, whether it is open) it asks the public API:
in a route, what the context of the request says (ctx.project); without a person (a call back, the API for the other
services), as its process (service.api(), whose credential reaches the projects that have any of its two services).
"""

from __future__ import annotations

from queve_service import Project, Refused, Service, features

from .texts import t

SERVICE = "agentplugins"                        # the app, in whose name it calls queve
FEATURE = "agentplugins"                        # the feature of both (FEATURE_AGENTPLUGINS)
SKILLS, SERVERS = "skills", "connectors"        # its two services in the catalog of the projects (its manifest)

service = Service(SERVICE)
receiver = service.receiver


def project(ref: str) -> Project | None:
    """A project as its process reads it (the public API), or None if it is not there or has none of its services."""
    try:
        return service.api().project(ref)
    except Refused as e:
        if e.status in (403, 404):
            return None
        raise


def offers(found: Project | None, catalog_service: str) -> bool:
    """Whether the project offers one of its services to its members by the web, with its feature on."""
    return found is not None and features.enabled(FEATURE) and found.offers(catalog_service)


# -- Its calls back ------------------------------------------------------------------------------------------------

def delete_project_data(project_id: str) -> None:
    """The data of the project are deleted: its skills, its choice of those of the platform and its MCP servers (in
    LibreChat, they go with the technical author of the project, whom the chat deletes)."""
    from .models import McpServer, PlatformSkillOff, Skill

    Skill.objects.filter(project_id=project_id).delete()
    PlatformSkillOff.objects.filter(project_id=project_id).delete()
    McpServer.objects.filter(project_id=project_id).delete()


@receiver.event("project.deleting")
def project_deleting(event) -> None:
    """Its data of the project go, and it says so; twice, without effect."""
    if event.project:
        delete_project_data(event.project)
        service.confirm_deletion(event.project, event.id)


@receiver.event("person.deleted")
def person_deleted(event) -> None:
    """The skills and the MCP servers are of their project: they stay, without who made them."""
    service.forget_person(event.subject)


@receiver.remaining
def remaining(project_id: str) -> int:
    from .models import McpServer, PlatformSkillOff, Skill

    return sum(m.objects.filter(project_id=project_id).count() for m in (Skill, PlatformSkillOff, McpServer))


@receiver.contribution("custom-cards")
def custom_cards(project_id: str, subject: str, manage: bool) -> list[dict]:
    """The cards of its two custom services, the skills and the MCP servers, which customise the chat, in the tab
    «AI services» of each project that offers them, and what they hold in «Management». Their catalogues are the pages
    /p/<project>/skills/ and /p/<project>/connectors/."""
    from . import plugins

    found = project(project_id)
    wanted = [s for s in (SKILLS, SERVERS) if offers(found, s)]
    if not wanted:
        return []
    plugin = plugins.plugin_of(found)
    return ((_skills(found, plugin, manage) if SKILLS in wanted else [])
            + (_servers(found, plugin, manage) if SERVERS in wanted else []))


def _skills(found: Project, plugin: dict, manage: bool) -> list[dict]:
    platform = len([s for s in plugin["skills"] if s["platform"]])
    of_project = len(plugin["skills"]) - platform
    parts = ([t("{0} of the project", of_project)] if of_project else []) + ([t("{0} of the platform", platform)] if platform else [])
    url = f"/p/{found.ref}/skills/"
    usable = platform + of_project
    return [{"id": SKILLS, "title": t("Skills"), "url": url, "usable": usable,
             "can_create": manage and found.is_active, "created": of_project, "summary": ", ".join(parts),
             "nothing": usable == 0,
             "member_summary": ", ".join(parts), "new_url": url + "new",
             "new_label": t("Create a skill"),
             "empty": t("The members will not see it until you create a skill or mark one of the platform"),
             "manage_url": url}]


def _servers(found: Project, plugin: dict, manage: bool) -> list[dict]:
    n = len(plugin["mcp_servers"])
    summary = "" if not n else t("{0} MCP server", n) if n == 1 else t("{0} MCP servers", n)
    url = f"/p/{found.ref}/connectors/"
    return [{"id": SERVERS, "title": t("MCP servers"), "url": url, "usable": n,
             "can_create": manage and found.is_active, "created": n, "nothing": n == 0, "summary": summary,
             "member_summary": summary, "new_url": url + "new",
             "new_label": t("Add an MCP server"), "empty": t("The members will not see it until you add an MCP server"),
             "manage_url": url}]
