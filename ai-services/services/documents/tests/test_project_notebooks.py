"""The notebooks of the project (docs/design/notebooks.md, 11): an owner shares one of theirs with all the members, who
use it with their own conversations and private notes, read its materials and the notes of the notebook (or only use
its chat), generate their own private materials if the owner lets them, and do not add sources; no longer sharing it,
and the person who leaves."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.db import connections
from django.utils import timezone

from documents import access, notebooks, retention
from documents.models import Collection, Conversation, Material, Note

from .test_notebooks import API, CARDS, boot, call, login, run_parts

QUIZ = {"title": "Mi repaso", "questions": [{"question": "¿Qué describe la ley de Snell?",
                                             "options": ["La reflexión", "La refracción", "El color", "La difracción"],
                                             "answer": 1, "hint": "El cambio de medio", "explanation": "La refracción [1]."}]}

pytestmark = pytest.mark.django_db

# The fixtures of test_notebooks.py.
from .test_notebooks import all_on, notebook, source  # noqa: E402,F401
from .test_experts_api import published  # noqa: E402,F401
from .conftest import INSTALLED, add_member, make_user  # noqa: E402

if INSTALLED:       # what of queve the tests marked in_queve look at
    from projects.models import Membership

MESSAGES = [{"id": "m1", "role": "user", "kind": "ask", "text": "¿Qué es la refracción?", "sources": [], "status": "done"}]


def share(client, world, notebook, **body):  # noqa: F811
    login(client, world.lead)
    response = call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "project", **body})
    assert response.status_code == 200, response.content
    notebook.refresh_from_db()
    return response.json()


def test_an_owner_shares_it_with_the_members(client, world, notebook, source, gateway):  # noqa: F811
    login(client, world.lead)
    mine = call(client, "GET", f"notebooks/{notebook.slug}").json()
    assert mine["scope"] == "personal" and mine["sharing"] is None and mine["can_share"] and mine["edits"]
    shared = share(client, world, notebook)
    assert shared == {"scope": "project", "view": "notebook", "download": True, "materials": True, "can_share": True,
                      "notebook": f"{API}notebooks/{notebook.slug}", "api": f"{API}notebooks/{notebook.slug}/sharing"}
    # A member uses it: it is in their list, they read its sources and ask, at their own expense.
    login(client, world.student)
    listed = call(client, "GET", f"projects/{world.project.slug}/notebooks").json()["data"]
    assert [n["id"] for n in listed] == [notebook.slug]
    got = call(client, "GET", f"notebooks/{notebook.slug}").json()
    assert got["scope"] == "project" and got["sharing"] == {"view": "notebook", "download": True, "materials": True}
    assert not got["manage"] and not got["can_add"] and not got["can_share"] and not got["edits"] and got["studio"]
    assert got["can_make"]
    assert "settings" not in got
    assert [d["id"] for d in call(client, "GET", f"collections/{notebook.slug}/documents").json()["data"]] == [source.pk]
    asked = call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿Qué es la refracción?"})
    assert asked.status_code == 200, asked.content
    assert access.is_member(access.Identity(world.student), notebook)
    # But neither changes it, nor adds sources, nor shares it.
    assert call(client, "PATCH", f"notebooks/{notebook.slug}", {"name": "Mío"}).status_code == 403
    assert call(client, "POST", f"collections/{notebook.slug}/documents",
                {"text": "Otro texto", "title": "Otro"}).status_code in (403, 404)
    assert call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "personal"}).status_code == 403
    assert call(client, "DELETE", f"notebooks/{notebook.slug}", HTTP_QUEVE_CONFIRM=notebook.slug).status_code == 403
    # Outside the project, nobody; a token, neither.
    login(client, world.other_student)
    assert call(client, "GET", f"notebooks/{notebook.slug}").status_code == 404
    token = access.Identity(within=world.project.slug, integration=True)
    assert not access.readable_documents(token).filter(collection=notebook).exists()
    # The administration reads it, as an expert of the project; not a personal notebook.
    assert access.readable_documents(access.Identity(world.admin)).filter(collection=notebook).exists()


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_its_materials_are_for_all_the_members(client, world, notebook, source):  # noqa: F811
    login(client, world.lead)
    asked = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "flashcards"})
    assert asked.status_code == 201, asked.content
    run_parts(CARDS)
    share(client, world, notebook)
    login(client, world.student)
    listed = call(client, "GET", f"notebooks/{notebook.slug}/materials").json()["data"]
    assert [m["title"] for m in listed if m["kind"] == "flashcards"] == ["Óptica en tarjetas"]
    number = listed[0]["id"]
    assert call(client, "GET", f"notebooks/{notebook.slug}/materials/{number}").json()["result"]["cards"]
    assert call(client, "DELETE", f"notebooks/{notebook.slug}/materials/{number}").status_code == 403
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials/{number}/source").status_code == 403
    assert Material.objects.filter(pk=number).exists()


def test_each_person_has_their_conversations_and_their_notes(client, world, notebook, source):  # noqa: F811
    share(client, world, notebook)
    # The same key of conversation, for two people: two conversations.
    assert call(client, "PUT", f"notebooks/{notebook.slug}/conversations/c1abcd", {"messages": MESSAGES}).status_code == 201
    note = call(client, "POST", f"notebooks/{notebook.slug}/notes", {"title": "Del profesor", "text": "Repasad [1]."}).json()
    assert not note["private"] and note["editable"]
    login(client, world.student)
    assert call(client, "GET", f"notebooks/{notebook.slug}/conversations").json()["data"] == []
    assert call(client, "PUT", f"notebooks/{notebook.slug}/conversations/c1abcd", {"messages": MESSAGES}).status_code == 201
    assert Conversation.objects.filter(collection=notebook, key="c1abcd").count() == 2
    # They read the notes of the notebook, without changing them; theirs are private.
    seen = call(client, "GET", f"notebooks/{notebook.slug}/notes").json()["data"]
    assert [(n["title"], n["editable"]) for n in seen] == [("Del profesor", False)]
    assert call(client, "PATCH", f"notebooks/{notebook.slug}/notes/{note['id']}", {"text": "No"}).status_code == 403
    assert call(client, "DELETE", f"notebooks/{notebook.slug}/notes/{note['id']}").status_code == 403
    theirs = call(client, "POST", f"notebooks/{notebook.slug}/notes", {"title": "Mía", "text": "Mi resumen."}).json()
    assert theirs["private"] and theirs["editable"]
    assert call(client, "PATCH", f"notebooks/{notebook.slug}/notes/{theirs['id']}", {"text": "Otro"}).status_code == 200
    assert call(client, "POST", f"notebooks/{notebook.slug}/notes/{theirs['id']}/source").status_code == 403
    login(client, world.lead)
    assert [n["title"] for n in call(client, "GET", f"notebooks/{notebook.slug}/notes").json()["data"]] == ["Del profesor"]
    assert call(client, "GET", f"notebooks/{notebook.slug}/notes/{theirs['id']}").status_code == 404
    assert [c["id"] for c in call(client, "GET", f"notebooks/{notebook.slug}/conversations").json()["data"]] == ["c1abcd"]


def test_only_its_chat(client, world, notebook, source, gateway):  # noqa: F811
    """«Solo el chat», as Gemini Notebook: the members see neither its sources nor «Estudio» in the app, and neither
    its notes nor its materials by the API; they ask, with their conversations."""
    share(client, world, notebook, view="chat", download=False)
    assert not notebook.allow_download and notebook.shared_view == Collection.SharedView.CHAT
    login(client, world.lead)
    assert call(client, "GET", f"notebooks/{notebook.slug}").json()["studio"]
    login(client, world.student)
    got = call(client, "GET", f"notebooks/{notebook.slug}").json()
    assert got["sharing"] == {"view": "chat", "download": False, "materials": True} and not got["studio"]
    assert not got["can_make"]
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "quiz"}).status_code == 403
    for path in ("notes", "materials"):
        refused = call(client, "GET", f"notebooks/{notebook.slug}/{path}")
        assert refused.status_code == 403 and "solo usan el chat" in refused.json()["error"]["message"]
    assert call(client, "POST", f"notebooks/{notebook.slug}/notes", {"title": "Mía", "text": "x"}).status_code == 403
    assert call(client, "PUT", f"notebooks/{notebook.slug}/conversations/c1abcd", {"messages": MESSAGES}).status_code == 201
    assert call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿Qué es?"}).status_code == 200
    data = boot(client, notebook.get_absolute_url())
    assert data["collection"]["notebook"]["shared"] and not data["collection"]["notebook"]["studio"]
    assert not data["collection"]["allowDownload"]


def test_who_shares_it(client, world, notebook, settings):  # noqa: F811
    """An owner who manages it, in a project with members that offers «Cuadernos»: never a member, never in a personal
    project."""
    world.project.member_creation_allowed = ["notebooks"]
    world.project.member_creation_offered = ["notebooks"]
    world.project.save()
    theirs = notebooks.create(world.student, world.project, _form(world))
    assert not notebooks.can_share(world.student, theirs) and notebooks.can_share(world.lead, notebook)
    login(client, world.student)
    assert call(client, "PUT", f"notebooks/{theirs.slug}/sharing", {"scope": "project"}).status_code == 403
    assert call(client, "GET", f"notebooks/{theirs.slug}/sharing").json()["can_share"] is False
    login(client, world.lead)
    bad = call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "everyone"})
    assert bad.status_code == 400 and bad.json()["error"]["param"] == "scope"
    # In a personal project, nobody to share it with; without the service, neither.
    world.project.personal_of = world.lead
    world.project.save()
    assert not notebooks.can_share(world.lead, Collection.objects.get(pk=notebook.pk))
    world.project.personal_of = None
    world.project.services_offered = [s for s in world.project.services_offered if s != "notebooks"]
    world.project.save()
    assert not notebooks.can_share(world.lead, Collection.objects.get(pk=notebook.pk))
    # One already shared stops being shared all the same.
    Collection.objects.filter(pk=notebook.pk).update(scope="project")
    assert notebooks.can_share(world.lead, Collection.objects.get(pk=notebook.pk))
    done = call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "personal"},
                HTTP_QUEVE_CONFIRM=notebook.slug)
    assert done.status_code == 200 and done.json()["scope"] == "personal"


def _form(world):
    from documents.forms import NotebookForm

    form = NotebookForm({"name": "Mío", "chat_goal": "default", "answer_length": "default", "model": "llm-chat"},
                        project=world.project)
    assert form.is_valid(), form.errors
    return form


def test_the_other_owners_manage_it(client, world, notebook, source):  # noqa: F811
    share(client, world, notebook)
    other = make_user("otra@example.org")
    add_member(world.project, other, "owner")
    assert access.can_manage(other, notebook) and notebooks.edits(other, notebook)
    login(client, other)
    assert call(client, "PATCH", f"notebooks/{notebook.slug}", {"name": "Óptica, tema 3"}).status_code == 200
    note = call(client, "POST", f"notebooks/{notebook.slug}/notes", {"title": "Aviso", "text": "x"}).json()
    assert not note["private"]
    # Personal again: only of its author, and the other owner no longer sees it.
    login(client, world.lead)
    assert call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "personal"},
                HTTP_QUEVE_CONFIRM=notebook.slug).status_code == 200
    login(client, other)
    assert call(client, "GET", f"notebooks/{notebook.slug}").status_code == 404


def test_no_longer_sharing_it(client, world, notebook, source):  # noqa: F811
    share(client, world, notebook)
    call(client, "PUT", f"notebooks/{notebook.slug}/conversations/lead01", {"messages": MESSAGES})
    login(client, world.student)
    call(client, "PUT", f"notebooks/{notebook.slug}/conversations/ana001", {"messages": MESSAGES})
    call(client, "POST", f"notebooks/{notebook.slug}/notes", {"title": "Mía", "text": "x"})
    login(client, world.lead)
    unconfirmed = call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "personal"})
    assert unconfirmed.status_code == 400 and unconfirmed.json()["error"]["code"] == "confirmation_required"
    done = call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "personal"},
                HTTP_QUEVE_CONFIRM=notebook.slug)
    assert done.status_code == 200 and done.json()["scope"] == "personal"
    # The conversations and the private notes of the others go; those of its author stay.
    assert list(Conversation.objects.filter(collection=notebook).values_list("key", flat=True)) == ["lead01"]
    assert not Note.objects.filter(collection=notebook, private=True).exists()
    login(client, world.student)
    assert call(client, "GET", f"notebooks/{notebook.slug}").status_code == 404


@pytest.mark.in_queve("who leaves the project, with the events of the real Governance")
def test_what_a_person_who_leaves_keeps_in_it(client, world, notebook, source):  # noqa: F811
    from projects.members import add_members, remove_membership

    from documents.apps import member_back

    share(client, world, notebook)
    login(client, world.student)
    call(client, "PUT", f"notebooks/{notebook.slug}/conversations/ana001", {"messages": MESSAGES})
    call(client, "POST", f"notebooks/{notebook.slug}/notes", {"title": "Mía", "text": "x"})
    # By its number: its title is encrypted, and cannot be looked up (datakeys/fields.py).
    mine = next(n.pk for n in Note.objects.all() if n.title == "Mía")
    remove_membership(None, Membership.objects.get(project=world.project, user=world.student))
    assert Conversation.objects.get(key="ana001").left_at is not None
    assert Note.objects.get(pk=mine).left_at is not None
    # Back before the time: they stay.
    add_members(None, world.project, [world.student.email])
    Membership.objects.filter(project=world.project, user=world.student).update(status="active")
    member_back(world.student.username, world.project.slug)
    assert Conversation.objects.get(key="ana001").left_at is None and Note.objects.get(pk=mine).left_at is None
    # Out again, and the time goes by: they are deleted; the notebook stays.
    remove_membership(None, Membership.objects.get(project=world.project, user=world.student))
    assert retention.apply()["left_members_notebooks"] == 0
    long_ago = timezone.now() - timedelta(days=31)
    Conversation.objects.filter(key="ana001").update(left_at=long_ago)
    Note.objects.filter(pk=mine).update(left_at=long_ago)
    assert retention.apply()["left_members_notebooks"] == 2
    assert Collection.objects.filter(pk=notebook.pk).exists()


@pytest.mark.in_queve("the pages of the shell of queve, which render the app")
def test_the_pages_with_notebooks_of_the_project(client, world, notebook, source):  # noqa: F811
    share(client, world, notebook)
    login(client, world.student)
    assert client.get(f"/p/{world.project.slug}/notebooks/").status_code == 200
    listed = call(client, "GET", f"projects/{world.project.slug}/notebooks").json()
    assert [(c["name"], c["scope"]) for c in listed["data"]] == [("Física", "project")] and not listed["can_create"]
    data = boot(client, notebook.get_absolute_url())
    assert data["collection"]["notebook"]["shared"] and data["collection"]["notebook"]["studio"]
    assert not data["viewer"]["manage"]
    from documents.contributions import custom_cards

    card = {c["id"]: c for c in custom_cards(world.project, world.student, False)}["notebooks"]
    assert card["usable"] == 1 and card["member_summary"] == "1 cuaderno" and not card["can_create"]
    lead = {c["id"]: c for c in custom_cards(world.project, world.lead, True)}["notebooks"]
    assert lead["summary"] == "1 del proyecto"


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_each_member_makes_their_own_materials(client, world, notebook, source, settings):  # noqa: F811
    """The owner puts the sources and the basic materials; each student makes their own, private and at their
    expense, if the owner lets them (by default)."""
    login(client, world.lead)
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "flashcards"}).status_code == 201
    run_parts(CARDS)
    share(client, world, notebook)
    login(client, world.student)
    mine = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "quiz", "options": {"count": "fewer"}})
    assert mine.status_code == 201, mine.content
    assert mine.json()["private"] and mine.json()["deletable"]
    run_parts(QUIZ)
    made = Material.objects.get(pk=mine.json()["id"])
    assert made.private and made.created_by == world.student.username and made.status == "ready"
    from jobs.models import Job

    assert Job.objects.get(pk=made.job_id).membership.user == world.student          # at their expense
    seen = {m["title"]: m for m in call(client, "GET", f"notebooks/{notebook.slug}/materials").json()["data"]}
    assert set(seen) >= {"Óptica en tarjetas", "Mi repaso"}
    assert not seen["Óptica en tarjetas"]["deletable"] and seen["Mi repaso"]["private"]
    # Nobody else sees it, not even the owner; its author deletes it.
    login(client, world.lead)
    assert "Mi repaso" not in [m["title"] for m in call(client, "GET", f"notebooks/{notebook.slug}/materials").json()["data"]]
    assert call(client, "GET", f"notebooks/{notebook.slug}/materials/{made.pk}").status_code == 404
    login(client, world.student)
    assert call(client, "DELETE", f"notebooks/{notebook.slug}/materials/{made.pk}").status_code == 204
    # At most MAX_PENDING at once, each person.
    for _ in range(notebooks.MAX_PENDING):
        assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "faq"}).status_code == 201
    busy = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "faq"})
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "busy"
    login(client, world.lead)
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "faq"}).status_code == 201


def test_the_owner_decides_whether_the_members_make_materials(client, world, notebook, source):  # noqa: F811
    share(client, world, notebook, materials=False)
    assert not notebook.member_materials
    login(client, world.student)
    got = call(client, "GET", f"notebooks/{notebook.slug}").json()
    assert not got["can_make"] and got["sharing"]["materials"] is False
    refused = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "flashcards"})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "forbidden"


@pytest.mark.in_queve("who leaves the project, with the events of the real Governance")
def test_their_materials_go_when_it_is_no_longer_shared_or_they_leave(client, world, notebook, source, settings,  # noqa: F811
                                                                      tmp_path):
    from projects.members import remove_membership

    from documents import storage

    share(client, world, notebook)
    login(client, world.student)
    asked = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "audio"})
    assert asked.status_code == 201, asked.content
    run_parts({"title": "Mi audio", "turns": [{"speaker": "A", "text": "Hola."}, {"speaker": "B", "text": "Adiós."}]})
    audio = Material.objects.get(pk=asked.json()["id"])
    assert audio.status == "ready" and storage.exists(audio.audio_path)
    # Leaving: 30 days later, with its audio.
    remove_membership(None, Membership.objects.get(project=world.project, user=world.student))
    assert Material.objects.get(pk=audio.pk).left_at is not None
    Material.objects.filter(pk=audio.pk).update(left_at=timezone.now() - timedelta(days=31))
    assert retention.apply()["left_members_notebooks"] == 1
    assert not Material.objects.filter(pk=audio.pk).exists() and not storage.exists(audio.audio_path)
    # No longer shared: those of the others go at once.
    from tests.conftest import join

    join(world.project, world.student)
    login(client, world.student)
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "faq"}).status_code == 201
    login(client, world.lead)
    assert call(client, "PUT", f"notebooks/{notebook.slug}/sharing", {"scope": "personal"},
                HTTP_QUEVE_CONFIRM=notebook.slug).status_code == 200
    assert not Material.objects.filter(collection=notebook, private=True).exists()



# -- Those with an expert, kept in the same way ------------------------------------------------------------------

def test_the_conversations_with_an_expert_are_of_each_person_and_go_after_a_time(client, world, published, settings):  # noqa: F811
    slug = published.collection.slug
    login(client, world.student)
    made = call(client, "PUT", f"experts/{slug}/conversations/c1abcd", {"messages": MESSAGES})
    assert made.status_code == 201 and made.json()["title"] == "¿Qué es la refracción?" and made.json()["api"].endswith(f"/experts/{slug}/conversations/c1abcd")
    assert call(client, "GET", f"experts/{slug}/conversations/c1abcd").json()["messages"] == MESSAGES
    with connections[Conversation.objects.db].cursor() as cursor:          # encrypted
        cursor.execute("SELECT title, messages FROM documents_conversation")
        assert "refracci" not in str(cursor.fetchall())
    # Who manages the expert does not see it.
    login(client, world.lead)
    assert call(client, "GET", f"experts/{slug}/conversations").json()["data"] == []
    assert call(client, "GET", f"experts/{slug}/conversations/c1abcd").status_code == 404
    settings.DOCUMENTS_CONVERSATION_DAYS = 10
    Conversation.objects.filter(key="c1abcd").update(updated_at=timezone.now() - timedelta(days=9))
    assert retention.apply()["conversations_unused"] == 0
    Conversation.objects.filter(key="c1abcd").update(updated_at=timezone.now() - timedelta(days=11))
    assert retention.apply()["conversations_unused"] == 1 and not Conversation.objects.exists()


def test_who_is_not_in_the_project_keeps_nothing_in_the_server(client, world, published):  # noqa: F811
    outsider = make_user("fuera")
    for who in (outsider, None):
        if who is not None:
            login(client, who)
        else:
            client.logout()
        assert call(client, "PUT", f"experts/{published.collection.slug}/conversations/c1abcd", {"messages": MESSAGES}).status_code in (401, 403, 404)
    assert not Conversation.objects.exists()
