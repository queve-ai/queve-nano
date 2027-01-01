"""The chat of each project by the API compatible with OpenAI (chat/served.py; docs/design/custom-services.md, 4.16), in
queve: its models in the keys of the project, the door that lets only those keys ask it, and the names of the projects
of queve. The chat itself (its answer, its agents, LibreChat) is in test_api.py, alone."""

import pytest

from chat import librechat, served
from agentplugins.models import McpServer as Connector
from projects import catalog, keys, usage
from projects.models import ApiKey, Membership
from agentplugins.models import Skill
from tests.conftest import make_user, open_project

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def on(settings, monkeypatch):
    settings.CONNECTOR_DOMAINS = ["example.org"]
    monkeypatch.setenv("CHAT_JWT_SECRET", "secret")


@pytest.fixture
def world(db, fake_skills_chat):
    class World:
        pass

    w = World()
    w.project = open_project(name="Programación", allowed_models=["llm-chat", "llm-reasoning"])
    w.other = open_project(name="Otro", allowed_models=["llm-chat"])
    w.lead, w.student, w.mate = make_user("prof@example.org"), make_user("ana@example.org"), make_user("eva@example.org")
    for user, role in ((w.lead, "owner"), (w.student, "member"), (w.mate, "member")):
        Membership.objects.create(project=w.project, user=user, email=user.email, role=role, status="active")
    w.outsider = make_user("luis@example.org")
    Membership.objects.create(project=w.other, user=w.outsider, email=w.outsider.email, status="active")
    w.skill = Skill.objects.create(project_id=w.project.slug, name="corregir", title="Corregir", description="Corrige código.",
                                   instructions="1. Lee el código.\n2. Señala el error.")
    w.lab = Connector.objects.create(project_id=w.project.slug, name="Laboratorio", description="Da el código.",
                                     url="https://lab.example.org/mcp")
    assert librechat.sync_project(w.project)
    w.lab.refresh_from_db()
    w.skill.refresh_from_db()
    return w


def member(w, user, project=None):
    return Membership.objects.get(project=project or w.project, user=user)


def test_the_chat_is_a_model_of_the_keys_of_its_project(world, settings):
    from projects import names

    p = world.project
    assert served.models_of(p) == [f"chat/{p.slug}", f"chat/{p.slug}*"]
    assert f"chat/{p.slug}*" in keys.key_models(member(world, world.student))
    names.grant(None, p, "programacion-1")
    assert served.models_of(p) == ["chat/programacion-1", f"chat/{p.slug}*", "chat/programacion-1*"]
    m = member(world, world.student)
    assert catalog.serves(m, "chat/programacion-1+skill:corregir") and catalog.serves(m, f"chat/{p.slug}")
    assert not catalog.serves(m, f"chat/{world.other.slug}") and not catalog.serves(m, f"chat/{p.slug}x")
    # Without the chat by API, or without the skills in the service (its copy in LibreChat): no chat/….
    p.api_offered = [s for s in p.api_offered if s != catalog.CHAT]
    p.save()
    assert served.models_of(p) == [] and not catalog.serves(member(world, world.student), f"chat/{p.slug}")
    p.api_offered = [*p.api_offered, catalog.CHAT]
    p.save()
    settings.FEATURE_FLAGS = {"agentplugins": False}
    assert served.models_of(p) == []


def test_the_gateway_lets_only_the_keys_of_the_project_ask_it(world):
    ApiKey.objects.create(membership=member(world, world.student), token_hash="tok-ana", hint="sk-ana")
    ApiKey.objects.create(membership=member(world, world.outsider, world.other), token_hash="tok-luis", hint="sk-l")
    model = f"chat/{world.project.slug}+skill:corregir"
    ana = usage.resolve("tok-ana", None, model)
    assert ana.deny == "" and ana.project == world.project.slug
    assert usage.resolve("tok-luis", None, model).deny_status == 404
    assert usage.resolve("tok-ana", None, f"chat/{world.other.slug}").deny_status == 404


def test_a_new_name_is_in_the_models_of_the_keys_at_once(world):
    """The door asks the portal about each request: the keys have the chat by its new name at once, with nothing to
    apply in the gateway."""
    from projects import names

    def models():
        return keys.key_models(Membership.objects.get(project=world.project, user=world.student))

    member(world, world.student)
    names.grant(None, world.project, "programacion-1")
    assert "chat/programacion-1" in models()
    names.retire(None, world.project)
    assert "chat/programacion-1" not in models() and f"chat/{world.project.slug}" in models()
