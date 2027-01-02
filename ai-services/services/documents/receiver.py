"""What queve asks the documents (the calls back of the SDK: config/api/queve-hooks-v1.yaml; docs/service-development-
guide.md, 13): its events, what is left of a project, the personal data of who does not use queve, the expert of the
probes, its check and its signal, its cards in «AI services», its periodic task, the experts served as models and its
types of job. apps.py imports it; internal.py gives its route (service.hook_urls)."""

from __future__ import annotations

from types import SimpleNamespace

from . import governance, health, kinds, probes, served, tasks
from . import contributions as mine
from .sdk import service

receiver = service.receiver
# Who is nobody in a contribution (a page of the Governance without a person).
NOBODY = SimpleNamespace(username="", is_authenticated=False, is_staff=False, ctx=None)


# -- The events -------------------------------------------------------------------------------------------------------

@receiver.event("project.deleting")
def project_deleting(event) -> None:
    """Its data of the project go (apps.delete_project_data), and it says so (projects/deletion.py)."""
    from .apps import delete_project_data

    if event.project:
        delete_project_data(event.project)
        service.confirm_deletion(event.project, event.id)


@receiver.event("person.deleted")
def person_deleted(event) -> None:
    """The account of a person went: what is only of them goes (retention.delete_personal, which queve asks also before,
    by its retention; not when the administration deletes the account), and what is of a project stays without them."""
    from .models import EmbedCode
    from .retention import delete_personal

    if event.subject:
        delete_personal(event.subject)
        EmbedCode.objects.filter(person=event.subject).delete()
        service.forget_person(event.subject)


@receiver.event("member.removed")
def member_removed(event) -> None:
    """What is personal of who leaves is marked (apps.member_left)."""
    from .apps import member_left

    if event.subject and event.project:
        member_left(event.subject, event.project)


@receiver.event("member.added", "member.activated")
def member_joined(event) -> None:
    """What is personal of who comes back stays (apps.member_back)."""
    from .apps import member_back

    if event.subject and event.project and event.data.get("status", "active") == "active":
        member_back(event.subject, event.project)


# -- The calls back of one answer -----------------------------------------------------------------------------------

@receiver.remaining
def remaining(project: str) -> int:
    """What is left of a project that is deleted: its collections."""
    from .models import Collection

    return Collection.objects.filter(project_id=project).count()


@receiver.inactive_person
def inactive_person(subject: str) -> int:
    from .retention import delete_personal

    return delete_personal(subject)


@receiver.probe
def probe(project: str, subject: str) -> dict:
    return probes.setup(governance.project(project) or governance.Project(project), governance.Person(subject))


receiver.served_models(served.served_models)


@receiver.check("documents-stuck")
def stuck(now) -> tuple[int, str]:
    found = health.stuck(_when(now))
    return found.status, found.text


@receiver.signal
def uncited_experts(now) -> str:
    return health.uncited_experts(_when(now))


@receiver.contribution("custom-cards")
def custom_cards(project: str, subject: str, manage: bool) -> list[dict]:
    found = governance.project(project)
    if found is None:
        return []
    return mine.custom_cards(found, governance.person(subject) or NOBODY, manage)


@receiver.periodic("documents")
def periodic() -> None:
    tasks.run()


def _when(now):
    from datetime import datetime

    from django.utils import timezone

    if isinstance(now, str) and now:
        return datetime.fromisoformat(now)
    return now or timezone.now()


# -- Its types of job -------------------------------------------------------------------------------------------------

def _types() -> None:
    from .batch.hooks import Documents

    for name, cls in {**kinds.TYPES, "documents": Documents}.items():
        receiver.job_type(name, cls)


_types()
