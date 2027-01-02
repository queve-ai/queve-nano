"""What a pass of the periodic task of the copy in LibreChat (chat/tasks.py) costs, alone, on the double of queve. The
button «Ejecutar ahora las tareas periódicas» and portal-worker wait for it, with the other tasks: with some 600
projects where nothing changed it took 50 s, and 170 s when the names of the models changed (22/12/2026)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from chat import conf, librechat, tasks
from chat.models import ProjectChat
from chat.sdk import service

pytestmark = pytest.mark.django_db
OFFER = {"services": ["chat", "skills", "connectors"], "api": ["chat"]}


def slug(n: int) -> str:
    return f"{n:010d}"


@pytest.fixture
def world(queve, plugins):
    queve.open_project(queve.project, services=[])       # the project of the double, without the chat
    for n in range(4):
        opened(queve, n)
    return queve


def opened(queve, n: int, **changes) -> None:
    queve.open_project(slug(n), f"Proyecto {n}", **{**OFFER, **changes})
    queve.join("sub-ana", slug(n), "owner", name="Ana")


def asked() -> int:
    """The requests that the chat has made to queve (its internal API and the public one)."""
    counts = service.connection.counts
    return counts["internal"] + counts["queve"]


def test_a_pass_where_nothing_changed_does_not_ask_for_each_project(world, fake_chat, fake_skills_chat):
    assert tasks.run()["projects"] == 4
    before = asked()
    assert tasks.run() == {"projects": 0, "unchanged": 4, "failed": 0}
    few = asked() - before
    for n in range(4, 24):
        opened(world, n)
    assert tasks.run()["projects"] == 20
    before = asked()
    assert tasks.run() == {"projects": 0, "unchanged": 24, "failed": 0}
    assert asked() - before == few


def test_the_models_of_a_project_without_agents_do_not_copy_it_again(world, fake_chat, fake_skills_chat):
    """A name of a model that changes (a new version of the catalog) changes every project of the deployment: only an
    agent of the chat by API carries a model to LibreChat."""
    assert tasks.run()["projects"] == 4
    for n in range(4):
        opened(world, n, models=["llm-of-another-name"], services=[*OFFER["services"], "transcription"])
    assert tasks.run() == {"projects": 0, "unchanged": 4, "failed": 0}


def test_a_pass_copies_for_a_while_and_the_next_ones_go_on(world, fake_chat, fake_skills_chat, monkeypatch):
    """A version that changes the fingerprint changes every project at once (850 in a slot of the tests: five minutes),
    and the other tasks wait for the pass: it stops after its time, what was just touched first."""
    assert tasks.run()["projects"] == 4
    now = timezone.now()
    state = ProjectChat.objects
    due = now - timedelta(hours=conf.sync_repair_hours() + 1)
    state.filter(project_id=slug(0)).update(synced_at=due)                                       # only its repair
    state.filter(project_id=slug(1)).update(synced_at=now - timedelta(hours=2), fingerprint="of-before")
    state.filter(project_id=slug(2)).update(synced_at=now - timedelta(hours=1), fingerprint="of-before")
    state.filter(project_id=slug(3)).update(synced_at=now - timedelta(hours=3), fingerprint="")  # an event
    copied = []
    real = librechat.sync_project
    monkeypatch.setattr(librechat, "sync_project", lambda p, **kw: copied.append(p.id) or real(p, **kw))
    times = iter(range(100))
    monkeypatch.setattr(tasks, "clock", lambda: next(times))              # each look at it, a second later
    monkeypatch.setattr(tasks, "SECONDS", 3)
    assert tasks.run() == {"projects": 2, "unchanged": 0, "failed": 0, "waiting": 2}
    assert copied == [slug(3), slug(2)]
    assert tasks.run() == {"projects": 2, "unchanged": 2, "failed": 0}
    assert copied == [slug(3), slug(2), slug(1), slug(0)]
    assert tasks.run() == {"projects": 0, "unchanged": 4, "failed": 0}


def test_a_project_that_breaks_the_copy_does_not_keep_the_others_waiting(world, fake_chat, fake_skills_chat, monkeypatch):
    """Those never copied go first: one that raised ended every pass there."""
    sync = librechat.sync_project

    def one(project, **kwargs):
        if project.id == slug(0):
            raise KeyError("what nobody expected")
        return sync(project, **kwargs)

    monkeypatch.setattr(librechat, "sync_project", one)
    assert tasks.run()["projects"] == 3
