"""The chat on the SDK (queve_service; docs/service-development-guide.md, 13): the service, named once, and what it
reads of queve as its process (the public API with its credential, which reaches the projects that have the chat and
their members) and its federated identities (federated-identity@1: one per project and person, which LibreChat takes
for its user). What queve asks it, by its calls back, is in hooks.py; its routes, in api.py and internal.py.
"""

from __future__ import annotations

from queve_service import Project, Refused, Service

SERVICE = "chat"

service = Service(SERVICE)
receiver = service.receiver


def project(ref: str) -> Project | None:
    """A project as its process reads it (the public API), or None if it is not there or does not have the chat."""
    if not ref:
        return None
    try:
        return service.api().project(ref)
    except Refused as e:
        if e.status in (403, 404):
            return None
        raise


def active_projects() -> list[Project]:
    """Every open project that has the chat (what the credential of its process reaches), in pages of a hundred: what
    the periodic task of the copy in LibreChat goes through, read in bulk (never one by one)."""
    found, cursor = [], None
    api = service.api()
    while True:
        page = api.get("/projects", {"status": "active", "limit": 100, **({"cursor": cursor} if cursor else {})})
        found += [Project.from_json(p) for p in page["data"]]
        if not page.get("has_more"):
            return found
        cursor = page["next_cursor"]


def members(project_id: str) -> list[dict]:
    """The active members of a project (subject, role, status)."""
    return service.api().members(project_id)


def member(project_id: str, subject: str) -> dict | None:
    """A person in a project (not pending), with their role and their state; None if they are not a member."""
    if not (project_id and subject):
        return None
    return service.api().member(project_id, subject)
