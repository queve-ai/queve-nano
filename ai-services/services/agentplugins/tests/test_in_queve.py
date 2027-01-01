"""Skills in queve (docs/design/skills.md): those of the platform and those of each project, what their pages in the
shell ask the API of management, and their copy in LibreChat as native skills, with a group per project
(chat/librechat.py, against the fake of chat/tests/fakes.py): made when the chat is opened, after the events that mark
the project (chat/hooks.py), and at once deleted. The service installed in queve: the same code with the
Governance and the chat of queve (test_alone.py, alone)."""

from __future__ import annotations

import json

import pytest
from django.test import Client

from accounts.models import User
from chat import conf, librechat
from identity.models import FederatedIdentity
from chat.integration import api, mongo
from projects.models import Membership
from agentplugins import service
from agentplugins.models import PlatformSkillOff, Skill
from tests.conftest import chat_copy, open_project, service_cards

pytestmark = pytest.mark.django_db
BACKEND = "accounts.auth.KeycloakBackend"
STEPS = "1. Ejecuta el algoritmo con un caso pequeño.\n2. Señala el primer error.\n3. Da una pista, no la solución."


def make_user(email: str, admin: bool = False) -> User:
    return User.objects.create(username=f"sub-{email}", email=email, is_staff=admin, is_superuser=admin)


@pytest.fixture
def world(db):
    class World:
        pass

    w = World()
    w.project = open_project(name="Algoritmos", allowed_models=["llm-chat"])
    w.other = open_project(name="Otro", allowed_models=["llm-chat"])
    w.lead, w.student, w.outsider = make_user("prof@example.org"), make_user("ana@example.org"), make_user("out@example.org")
    w.other_student = make_user("luis@example.org")
    Membership.objects.create(project=w.project, user=w.lead, email=w.lead.email, role=Membership.Role.OWNER,
                              status=Membership.Status.ACTIVE)
    Membership.objects.create(project=w.project, user=w.student, email=w.student.email, status=Membership.Status.ACTIVE)
    Membership.objects.create(project=w.other, user=w.other_student, email=w.other_student.email,
                              status=Membership.Status.ACTIVE)
    return w


def login(client, user):
    client.force_login(user, backend=BACKEND)
    return client


@pytest.fixture(scope="module")
def context_key() -> str:
    from tests.test_context_tokens import new_key

    return new_key()


@pytest.fixture(autouse=True)
def signing(settings, context_key):
    settings.CONTEXT_KEY, settings.CONTEXT_KEY_PREVIOUS = context_key, ""


class Page:
    """What the component of the pages of the skills (frontend/src/SkillsPage.tsx) asks the API of management, with
    the token of context of the person in the project, without the session."""

    def __init__(self, user, project):
        from identity import context
        from identity.context import ADMIN, Grant

        m = Membership.objects.filter(user=user, project=project).first()
        self.token = context.issue(m or Grant(user, ADMIN, project))[0]
        self.base = f"/api/queve/v1/projects/{project.slug}/skills"
        self.client = Client(enforce_csrf_checks=True)

    def call(self, method: str, path: str = "", body: dict | None = None):
        return self.client.generic(method, self.base + path, data=None if body is None else json.dumps(body),
                                   content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {self.token}")

    def new(self, **fields):
        return self.call("POST", "", {"name": "corregir-algoritmo", "title": "Corregir un algoritmo",
                                      "description": "Corrige un algoritmo de la persona. Úsala cuando pida corregir su código.",
                                      "instructions": STEPS, **fields})


def test_a_new_project_offers_the_three_skills_of_the_platform(world):
    assert [s.name for s in service.available(world.project.slug)] == ["resumir", "revisar-estilo", "generar-preguntas"]
    assert all(s.description and s.instructions for s in service.available(world.project.slug))


def test_the_owners_create_and_edit_the_skills_of_their_project(world):
    assert Page(world.student, world.project).new().status_code == 403          # a member does not create them
    lead = Page(world.lead, world.project)
    form = lead.call("GET", "?describe=true").json()["form"]
    assert [f["name"] for f in form] == ["name", "title", "description", "instructions", "only_when_asked"]
    for name, error in (("Corregir algoritmo", "Solo minúsculas"), ("resumir", "habilidad de la plataforma"),
                        ("new", "reservado")):
        r = lead.new(name=name)
        assert r.status_code == 400 and error in " ".join(r.json()["error"]["fields"]["skill"]["name"])
    r = lead.new()
    assert r.status_code == 201 and "chat_synced" not in r.json()
    skill = Skill.objects.get(project_id=world.project.slug)
    assert skill.created_by == world.lead.username and skill.instructions == STEPS
    assert "Ya hay una habilidad" in " ".join(lead.new().json()["error"]["fields"]["skill"]["name"])
    described = lead.call("GET", f"/{skill.name}?describe=true").json()
    assert {f["name"]: f["value"] for f in described["form"]}["instructions"] == STEPS
    lead.call("PATCH", f"/{skill.name}", {"title": "Corregir", "instructions": "Otra."})
    skill.refresh_from_db()
    assert skill.title == "Corregir" and skill.instructions == "Otra."
    assert lead.call("DELETE", f"/{skill.name}").status_code == 204
    assert not Skill.objects.exists()


def test_the_skills_of_a_project_are_not_shared_with_another(world):
    Page(world.lead, world.project).new()
    assert service.find(world.project.slug, "corregir-algoritmo") is not None
    assert service.find(world.other.slug, "corregir-algoritmo") is None
    # The same name in another project is another skill.
    Skill.objects.create(project_id=world.other.slug, name="corregir-algoritmo", title="Otra", description="d", instructions="i")
    assert service.find(world.other.slug, "corregir-algoritmo").title == "Otra"


def test_the_owners_choose_the_skills_of_the_platform(world):
    Page(world.lead, world.project).call("PUT", "/platform", {"on": ["resumir"]})
    assert [s.name for s in service.available(world.project.slug)] == ["resumir"]
    assert [s.name for s in service.available(world.other.slug)] == ["resumir", "revisar-estilo", "generar-preguntas"]
    assert Page(world.student, world.project).call("PUT", "/platform", {"on": []}).status_code == 403


def test_the_members_see_how_to_ask_for_them(client, world):
    Skill.objects.create(project_id=world.project.slug, name="corregir-algoritmo", title="Corregir un algoritmo",
                         description="Corrige.", instructions=STEPS)
    url = f"/p/{world.project.slug}/skills/"
    login(client, world.student)
    assert 'id="queve-app"' in client.get(url).content.decode()            # the page is of the shell
    student = Page(world.student, world.project)
    seen = student.call("GET").json()
    assert seen["manage"] is False and seen["offered"] is True
    assert [s["name"] for s in seen["available"]] == ["resumir", "revisar-estilo", "generar-preguntas", "corregir-algoritmo"]
    assert STEPS not in json.dumps(seen, ensure_ascii=False)     # the members see what it is for, not its instructions
    assert service_cards(client, world.project.slug)["Habilidades"] == f"/p/{world.project.address}/skills/"
    login(client, world.outsider)
    assert client.get(url).status_code == 404
    # Its token does not count in the project: what queve refuses, as it says it (the context of the SDK).
    assert Page(world.outsider, world.project).call("GET").status_code == 403
    # A project that does not offer the chat, which the skills need: no skills for its members; its owners keep them,
    # with the reason.
    world.project.services_offered = ["image", "skills"]
    world.project.save()
    assert student.call("GET").status_code == 404
    assert "necesita «chat genérico»" in Page(world.lead, world.project).call("GET").json()["not_offered"]
    # Nor if it offers the chat but not the skills.
    world.project.services_offered = ["chat"]
    world.project.save()
    assert student.call("GET").status_code == 404


def test_with_the_feature_off_there_are_no_skills(client, world, settings):
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, "agentplugins": False}
    login(client, world.lead)
    assert client.get(f"/p/{world.project.slug}/skills/").status_code == 404
    assert Page(world.lead, world.project).call("GET").status_code == 404
    assert "Habilidades" not in service_cards(client, world.project.slug)


def enter(fake_chat, user, project) -> str:
    """The person enters the chat of the project: its identity, and its user in LibreChat."""
    subject = FederatedIdentity.objects.get_or_create(user=user, project=project)[0].subject
    fake_chat.enter(subject)
    return subject


def test_the_skills_of_each_project_go_to_librechat_shared_with_its_group(world, fake_chat, fake_skills_chat):
    ana_here, ana_there = enter(fake_chat, world.student, world.project), None
    luis = enter(fake_chat, world.other_student, world.other)
    lead = Page(world.lead, world.project)
    assert lead.new().status_code == 201
    skill = Skill.objects.get(name="corregir-algoritmo")
    assert not chat_copy(skill).chat_id                  # not yet: when the chat is opened
    assert librechat.stale(world.project) and librechat.sync_if_stale(world.project)
    assert not librechat.stale(world.project)
    assert chat_copy(skill).chat_id and chat_copy(skill).chat_hash
    copy = fake_skills_chat.skills[chat_copy(skill).chat_id]
    assert copy["author"] == "tech-" + librechat.author_name(world.project) and copy["body"] == STEPS
    assert copy["frontmatter"]["disable-model-invocation"] is False
    # Who enters the chat joins the group of the project and sees its skills and those of the platform.
    librechat.sync_project(world.project)
    librechat.sync_project(world.other)
    assert fake_skills_chat.visible(ana_here) == ["corregir-algoritmo", "generar-preguntas", "resumir", "revisar-estilo"]
    assert "corregir-algoritmo" not in fake_skills_chat.visible(luis)
    # The same person in another project: another user of the chat, without them.
    Membership.objects.create(project=world.other, user=world.student, email=world.student.email,
                              status=Membership.Status.ACTIVE)
    ana_there = enter(fake_chat, world.student, world.other)
    librechat.sync_member(world.student, world.other)
    assert "corregir-algoritmo" not in fake_skills_chat.visible(ana_there)
    # A change goes to the same copy; one of the platform left out, out of the group of the project.
    lead.call("PATCH", "/corregir-algoritmo", {"title": "Corregir", "description": "Corrige.", "instructions": "Otro.",
                                               "only_when_asked": True})
    assert librechat.stale(world.project) and librechat.sync_if_stale(world.project)
    assert fake_skills_chat.skills[chat_copy(skill).chat_id]["body"] == "Otro."
    assert fake_skills_chat.skills[chat_copy(skill).chat_id]["frontmatter"]["disable-model-invocation"] is True
    lead.call("PUT", "/platform", {"on": ["resumir"]})
    librechat.sync_if_stale(world.project)
    assert fake_skills_chat.visible(ana_here) == ["corregir-algoritmo", "resumir"]
    assert "revisar-estilo" in fake_skills_chat.visible(luis)
    # Deleted in the portal, deleted in LibreChat at once (skill.deleted), with its copy.
    chat_id = chat_copy(skill).chat_id
    lead.call("DELETE", "/corregir-algoritmo")
    assert chat_id not in fake_skills_chat.skills and fake_skills_chat.visible(ana_here) == ["resumir"]
    assert not chat_copy(skill).pk


def test_who_leaves_or_cannot_use_them_is_out_of_the_group(world, fake_chat, fake_skills_chat):
    from projects.members import remove_membership

    ana = enter(fake_chat, world.student, world.project)
    librechat.sync_project(world.project)
    assert "resumir" in fake_skills_chat.visible(ana)
    m = Membership.objects.get(project=world.project, user=world.student)
    m.status = Membership.Status.SUSPENDED
    m.save()
    librechat.sync_member(world.student, world.project)
    assert fake_skills_chat.visible(ana) == []
    m.status = Membership.Status.ACTIVE
    m.save()
    librechat.sync_member(world.student, world.project)
    assert "resumir" in fake_skills_chat.visible(ana)
    # The project stops offering the skills (or the chat, which they need): nobody in its group.
    world.project.services_offered = [s for s in world.project.services_offered if s != "skills"]
    world.project.save()
    librechat.sync_project(world.project)
    assert fake_skills_chat.visible(ana) == []
    world.project.services_offered = [*world.project.services_offered, "skills"]
    world.project.save()
    librechat.sync_project(world.project)
    remove_membership(None, m)                     # the hook of the app takes them out
    assert fake_skills_chat.visible(ana) == []


def test_the_members_who_may_create_get_a_role_of_their_own(world, fake_chat, fake_skills_chat, settings):
    settings.MEMBER_MAX_SKILLS = 1
    ana, prof = enter(fake_chat, world.student, world.project), enter(fake_chat, world.lead, world.project)
    users = fake_skills_chat.chat_users([ana, prof])
    librechat.sync_project(world.project)
    # The owners create their own personal ones in the chat; the members, only if an owner lets them.
    assert fake_skills_chat.roles[users[prof]["_id"]] == librechat.CREATOR_ROLE
    assert users[ana]["_id"] not in fake_skills_chat.roles
    world.project.member_creation_allowed = world.project.member_creation_offered = ["skills"]
    world.project.save()
    librechat.sync_project(world.project)
    assert fake_skills_chat.roles[users[ana]["_id"]] == librechat.CREATOR_ROLE
    # At their limit, no more.
    fake_skills_chat.skills["mine"] = {"name": "mia", "author": users[ana]["_id"], "version": 1}
    librechat.sync_member(world.student, world.project)
    assert users[ana]["_id"] not in fake_skills_chat.roles
    assert {librechat.AUTHOR_ROLE, librechat.CREATOR_ROLE} <= fake_skills_chat.custom_roles


def test_when_the_chat_does_not_answer_the_page_goes_on_and_the_task_repairs_it(world, fake_skills_chat):
    from chat import tasks

    fake_skills_chat.down = True
    response = Page(world.lead, world.project).new()
    assert response.status_code == 201                  # the page does not wait for the chat
    skill = Skill.objects.get(name="corregir-algoritmo")
    assert not librechat.sync_if_stale(world.project)   # the chat is opened: it does not answer
    assert not chat_copy(skill).chat_id and librechat.state_of(world.project).error
    fake_skills_chat.down = False
    assert tasks.run()["projects"] >= 1
    assert chat_copy(skill).chat_id in fake_skills_chat.skills and librechat.state_of(world.project).error == ""


def test_the_task_syncs_only_what_changed_and_repairs_the_rest_every_so_often(world, fake_chat, fake_skills_chat,
                                                                             settings):
    from datetime import timedelta

    from django.utils import timezone

    from chat import tasks
    from chat.models import ProjectChat

    def syncs():
        """What the task did, and how many projects it synced (those whose group members it read)."""
        before = len(fake_skills_chat.calls)
        result = tasks.run()
        return result, sum(1 for m, p in fake_skills_chat.calls[before:] if m == "GET" and p.endswith("/members"))

    first, _ = syncs()
    assert first["projects"] == 2 and first["failed"] == 0
    roles = sum(1 for m, p in fake_skills_chat.calls if p == "/api/admin/roles/USER")
    again, reads = syncs()
    assert again == {"projects": 0, "unchanged": 2, "failed": 0} and reads == 0
    assert sum(1 for m, p in fake_skills_chat.calls if p == "/api/admin/roles/USER") == roles + 1   # the roles, once
    # A new skill, a member who enters the chat, a group deleted by hand in LibreChat: that project, again.
    Skill.objects.create(project_id=world.project.slug, name="corregir", title="Corregir", description="Corrige.",
                         instructions="Hazlo.")
    assert syncs()[0] == {"projects": 1, "unchanged": 1, "failed": 0}
    assert chat_copy(Skill.objects.get(name="corregir")).chat_id in fake_skills_chat.skills
    enter(fake_chat, world.student, world.project)
    assert syncs()[0]["projects"] == 1
    group = ProjectChat.objects.get(project_id=world.project.slug).group_id
    assert fake_chat.user_of(FederatedIdentity.objects.get(user=world.student).subject)["_id"] in fake_skills_chat.groups[group]
    del fake_skills_chat.groups[ProjectChat.objects.get(project_id=world.other.slug).group_id]
    assert syncs()[0] == {"projects": 1, "unchanged": 1, "failed": 0}
    # The rest, every CHAT_SYNC_REPAIR_HOURS; and those that failed, at the next run.
    ProjectChat.objects.update(synced_at=timezone.now() - timedelta(hours=conf.sync_repair_hours() + 1))
    assert syncs()[0]["projects"] == 2
    ProjectChat.objects.filter(project_id=world.project.slug).update(error="the chat did not answer")
    assert syncs()[0] == {"projects": 1, "unchanged": 1, "failed": 0}


def test_the_task_reads_the_projects_of_agentplugins_in_bulk(world, fake_chat, fake_skills_chat):
    """The periodic task of the chat asks agentplugins for the plugins of every active project: agentplugins reads
    them of the public API in a few requests for all of them, not one (or more) for each project. With some hundred
    projects, one request each took the task some minutes (the e2e that wait for the periodic tasks, out of time)."""
    from chat import tasks
    from chat.models import ProjectChat
    from projects.models import Project
    from agentplugins.sdk import service as agentplugins

    def requests(again: bool) -> int:
        if again:
            ProjectChat.objects.update(fingerprint="")    # every project synced again, as every CHAT_SYNC_REPAIR_HOURS
        before = agentplugins.connection.counts["queve"]
        result = tasks.run()
        assert result["failed"] == 0 and (result["projects"] if again else result["unchanged"]) == Project.objects.count()
        return agentplugins.connection.counts["queve"] - before

    few = requests(True), requests(False)
    for n in range(8):
        open_project(name=f"Otro {n}", allowed_models=["llm-chat"])
    assert (requests(True), requests(False)) == few and max(few) <= 1


def test_the_copy_makes_again_what_was_deleted_in_librechat(world, fake_chat, fake_skills_chat):
    """docs/design/skills.md, 3.3: the group of the project and a skill of the project deleted by hand in LibreChat
    are made again by the next copy, with what was shared with the group, although nothing changed in the portal
    (E42, E44)."""
    from chat.models import ProjectChat

    ana = enter(fake_chat, world.student, world.project)
    skill = Skill.objects.create(project_id=world.project.slug, name="corregir", title="Corregir", description="Corrige.",
                                 instructions="Hazlo.")
    librechat.sync_project(world.project)
    seen = fake_skills_chat.visible(ana)
    assert "corregir" in seen and "resumir" in seen
    group = ProjectChat.objects.get(project_id=world.project.slug).group_id
    fake_skills_chat.call(api.admin(), "DELETE", f"/api/admin/groups/{group}")
    assert fake_skills_chat.visible(ana) == []
    assert librechat.sync_project(world.project)
    assert ProjectChat.objects.get(project_id=world.project.slug).group_id != group and fake_skills_chat.visible(ana) == seen
    fake_skills_chat.call(mongo.existing_user(librechat.author_name(world.project)), "DELETE",
                          f"/api/skills/{chat_copy(skill).chat_id}")
    assert "corregir" not in fake_skills_chat.visible(ana)
    assert librechat.sync_project(world.project)
    assert chat_copy(skill).chat_id in fake_skills_chat.skills and fake_skills_chat.visible(ana) == seen


def test_a_skill_of_the_platform_deleted_in_librechat_is_made_again_for_every_project(world, fake_chat,
                                                                                    fake_skills_chat):
    """docs/design/skills.md, 3.3: a skill of the platform deleted by hand in LibreChat is made again by the next copy,
    from a page or from the periodic task, and shared again with the group of every project that offers it."""
    from chat import tasks
    from chat.models import PlatformChatSkill

    ana = enter(fake_chat, world.student, world.project)
    luis = enter(fake_chat, world.other_student, world.other)
    assert tasks.run()["failed"] == 0
    assert "resumir" in fake_skills_chat.visible(ana) and "resumir" in fake_skills_chat.visible(luis)
    old = PlatformChatSkill.objects.get(name="resumir").chat_id
    fake_skills_chat.call(mongo.existing_user(librechat.PLATFORM_AUTHOR), "DELETE", f"/api/skills/{old}")
    assert "resumir" not in fake_skills_chat.visible(ana) and "resumir" not in fake_skills_chat.visible(luis)
    # A copy of one of the projects (its owner saves something in it) makes it again, shared with its group…
    assert librechat.sync_project(world.project)
    assert PlatformChatSkill.objects.get(name="resumir").chat_id != old and "resumir" in fake_skills_chat.visible(ana)
    # …and the periodic task shares it with the group of the other one, whose copy had not changed.
    assert tasks.run()["failed"] == 0
    assert "resumir" in fake_skills_chat.visible(luis)


def page_token(user, project) -> dict:
    """What the page of the chat sends to its API (the chat, a service of the SDK): the token of context of its
    project, which the shell asks with the session (services/chat/frontend/src/chat_frame/element.ts)."""
    from identity import context

    return {"HTTP_AUTHORIZATION": "Bearer " + context.issue(context.holder(user, project, project.slug))[0]}


def test_the_page_of_the_chat_lists_the_skills_and_says_when_it_is_open(client, world, fake_chat, fake_skills_chat):
    Skill.objects.create(project_id=world.project.slug, name="corregir-algoritmo", title="Corregir un algoritmo",
                         description="Corrige.", instructions=STEPS)
    login(client, world.student)
    chat = client.get(f"/api/queve/v1/projects/{world.project.slug}/chat",
                      **page_token(world.student, world.project)).json()     # what <queve-chat> paints
    assert chat["carries"] == "4 habilidades" and "corregir-algoritmo" in {s["name"] for s in chat["skills"]}
    # Once open, the user of the chat (which exists from its first entry) joins the group.
    ana = enter(fake_chat, world.student, world.project)
    librechat.sync_skills(world.project)
    assert client.post(chat["ready"], **page_token(world.student, world.project)).json() == {"ready": True}
    assert "corregir-algoritmo" in fake_skills_chat.visible(ana)
    assert client.post(chat["ready"], **page_token(world.outsider, world.project)).status_code in (401, 403)  # not a member


def test_deleting_the_data_of_a_project_deletes_its_skills(world, fake_skills_chat):
    from chat import hooks as chat
    from agentplugins.sdk import delete_project_data

    Skill.objects.create(project_id=world.project.slug, name="x1", title="X", description="d", instructions="i")
    librechat.sync_project(world.project)
    group = librechat.state_of(world.project).group_id
    service.set_platform(world.project.slug, [])
    chat.delete_project_data(world.project.slug)     # in LibreChat (docs/design/skills.md, 3.3)
    delete_project_data(world.project.slug)
    assert not Skill.objects.filter(project_id=world.project.slug).exists() \
        and not PlatformSkillOff.objects.filter(project_id=world.project.slug).exists()
    # In LibreChat, its group and its author, with its skills; those of the platform stay.
    assert group not in fake_skills_chat.groups
    assert librechat.author_name(world.project) not in fake_skills_chat.tech
    assert {k["name"] for k in fake_skills_chat.skills.values()} == {"resumir", "revisar-estilo", "generar-preguntas"}
