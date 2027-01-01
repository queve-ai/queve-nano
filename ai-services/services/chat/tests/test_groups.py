"""The users of the chat in the group of their project, lazily (docs/design/skills.md, 3.3; chat/
hooks.py, group_membership_changed), alone: on the double of queve, whose events (emit) say what changes of the
members and the project, as queve sends them. Who gains access joins the group when they enter the chat or in the next
pass of the periodic task (who is in the group is in the fingerprint), not at each event of a member; who loses it
leaves it now, and their sessions of the chat end now."""

from __future__ import annotations

import pytest

from chat import librechat, tasks

pytestmark = pytest.mark.django_db
P = "0000000201"
LEAD, ANA = "sub-prof", "sub-ana"


@pytest.fixture
def world(queve, plugins):
    queve.open_project(queve.project, services=[])       # the project of the double, without the chat: only this one
    queve.open_project(P, "Algoritmos", services=["chat", "skills", "connectors"], api=["chat"])
    queve.join(LEAD, P, "owner", name="Prof")
    queve.join(ANA, P, name="Ana")
    assert librechat.customises_chat(P)
    return queve


def enter(fake_chat, person) -> tuple[str, str]:
    """The person enters the chat of the project: their identity, and their user in LibreChat."""
    from chat.sdk import service

    subject = service.identities.identity(P, person).identity
    return subject, fake_chat.enter(subject)


def in_group(fake_skills_chat, user_id: str) -> bool:
    group = librechat.state_of(P).group_id
    return bool(group) and user_id in fake_skills_chat.groups.get(group, set())


def status(queve, person, value: str, event: str) -> None:
    """The membership of the person changes of state in queve, which says it with its event."""
    queve.join(person, P, status=value)
    assert queve.emit(event, P, {"subject": person})[0] == 200


def test_who_gains_access_joins_the_group_when_they_enter_or_in_the_periodic_task(world, fake_chat, fake_skills_chat):
    subject, ana = enter(fake_chat, ANA)
    librechat.sync_project(P)
    assert in_group(fake_skills_chat, ana)
    status(world, ANA, "suspended", "member.suspended")         # loses access: out now
    assert not in_group(fake_skills_chat, ana)
    assert fake_chat.ended == [subject]
    asked = len(fake_skills_chat.calls)
    status(world, ANA, "active", "member.activated")            # gains it again: not at the event
    assert not in_group(fake_skills_chat, ana)
    assert len(fake_skills_chat.calls) == asked                 # nothing asked of LibreChat
    librechat.sync_member(ANA, P)                               # when they enter (views.ready)
    assert in_group(fake_skills_chat, ana)
    # Or the next pass of the periodic task, without waiting for its pass of repair (CHAT_SYNC_REPAIR_HOURS): who is in
    # the group is in the fingerprint of the project (chat/librechat.py), and a member back in it is not there yet.
    status(world, ANA, "suspended", "member.suspended")
    status(world, ANA, "active", "member.activated")
    assert not in_group(fake_skills_chat, ana)
    assert tasks.run()["projects"] == 1
    assert in_group(fake_skills_chat, ana)
    assert tasks.run() == {"projects": 0, "unchanged": 1, "failed": 0}     # and then the project is left alone


def test_the_periodic_task_puts_back_in_the_group_who_was_taken_out_by_hand(world, fake_chat, fake_skills_chat):
    _, ana = enter(fake_chat, ANA)
    librechat.sync_project(P)
    group = librechat.state_of(P).group_id
    fake_skills_chat.groups[group].discard(ana)                 # in LibreChat, by its administration
    assert tasks.run()["projects"] == 1
    assert in_group(fake_skills_chat, ana)


def test_who_never_entered_the_chat_costs_nothing_at_the_events(world, fake_chat, fake_skills_chat):
    world.join("sub-leo", P, status="suspended", name="Leo")
    status(world, "sub-leo", "active", "member.activated")
    assert ("0000000201", "sub-leo") not in world.identities and fake_skills_chat.groups == {}


def test_who_leaves_or_whose_project_closes_is_out_now(world, fake_chat, fake_skills_chat):
    subject, ana = enter(fake_chat, ANA)
    librechat.sync_project(P)
    assert in_group(fake_skills_chat, ana)
    world.leave(ANA, P)
    assert world.emit("member.removed", P, {"subject": ANA})[0] == 200
    assert not in_group(fake_skills_chat, ana) and subject in fake_chat.ended
    # The project closes: every member out of the group now, with their sessions ended.
    lead_subject, prof = enter(fake_chat, LEAD)
    librechat.sync_project(P)
    assert in_group(fake_skills_chat, prof)
    world.open_project(P, "Algoritmos", status="closed", services=["chat", "skills", "connectors"], api=["chat"])
    assert world.emit("project.closed", P, {"slug": P})[0] == 200
    assert not in_group(fake_skills_chat, prof) and lead_subject in fake_chat.ended


def test_the_sessions_end_when_the_account_is_turned_off_though_the_membership_is_as_it_was(world, fake_chat):
    """queve says member.suspended too then (projects/accounts.py of the portal), and the state of the membership is still active."""
    subject, _ = enter(fake_chat, ANA)
    status(world, ANA, "active", "member.suspended")
    assert fake_chat.ended == [subject]
