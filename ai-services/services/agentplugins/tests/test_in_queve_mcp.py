"""Connectors (docs/design/connectors.md): the owners add them in the allowed domains, the members
see where each one sends the data, and the portal copies them to LibreChat as MCP servers of the
technical author of the project, shared with its group (against the fake of chat/tests/fakes.py)."""

import json

import pytest
from django.test import Client

from chat import librechat
from agentplugins.models import McpServer
from identity.models import FederatedIdentity
from chat.integration import api, mongo
from projects.models import Membership
from tests.conftest import chat_copy, make_user, open_project, services_tab

pytestmark = pytest.mark.django_db
BACKEND = "accounts.auth.KeycloakBackend"
DATA = {"name": "Catálogo de la biblioteca", "description": "Busca libros en el catálogo.",
        "url": "https://catalogo.example.org/mcp", "auth": "none", "key": ""}


@pytest.fixture(autouse=True)
def domains(settings):
    settings.CONNECTOR_DOMAINS = ["example.org"]


@pytest.fixture
def world(db):
    class World:
        pass

    w = World()
    w.project = open_project(name="Redes", allowed_models=["llm-chat"])
    w.other = open_project(name="Otro", allowed_models=["llm-chat"])
    w.lead, w.student, w.other_student = make_user("prof@example.org"), make_user("ana@example.org"), make_user("luis@example.org")
    Membership.objects.create(project=w.project, user=w.lead, email=w.lead.email, role="owner", status="active")
    Membership.objects.create(project=w.project, user=w.student, email=w.student.email, status="active")
    Membership.objects.create(project=w.other, user=w.other_student, email=w.other_student.email, status="active")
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
    """What the component of the pages of the MCP servers (frontend/src/ConnectorsPage.tsx) asks the API of
    management, with the token of context of the person in the project."""

    def __init__(self, user, project):
        from identity import context

        self.token = context.issue(Membership.objects.get(user=user, project=project))[0]
        self.base = f"/api/queve/v1/projects/{project.slug}/connectors"
        self.client = Client(enforce_csrf_checks=True)

    def call(self, method: str, path: str = "", body: dict | None = None):
        return self.client.generic(method, self.base + path, data=None if body is None else json.dumps(body),
                                   content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {self.token}")

    def errors(self, body: dict) -> str:
        r = self.call("POST", "", body)
        assert r.status_code == 400, r.content
        return " ".join(m for messages in r.json()["error"]["fields"]["connector"].values() for m in messages)


def enter(fake_chat, user, project) -> str:
    subject = FederatedIdentity.objects.get_or_create(user=user, project=project)[0].subject
    fake_chat.enter(subject)
    return subject


def test_the_owner_adds_a_connector_only_in_the_allowed_domains(client, world):
    lead = Page(world.lead, world.project)
    assert "no está entre los dominios que permite la administración: example.org" in lead.errors({**DATA, "url": "https://ejemplo.com/mcp"})
    assert "tiene que ser https://" in lead.errors({**DATA, "url": "http://catalogo.example.org/mcp"})
    assert "Escribe la dirección completa" in lead.errors({**DATA, "url": "catalogo.example.org"})
    assert "Escribe la clave" in lead.errors({**DATA, "auth": "key"})
    assert lead.call("POST", "", DATA).status_code == 201
    assert McpServer.objects.get().domain == "catalogo.example.org"
    # The form of a new one, as the page paints it: its key is never given back.
    form = {f["name"]: f for f in lead.call("GET", f"/{McpServer.objects.get().pk}?describe=true").json()["form"]}
    assert form["key"]["type"] == "password" and form["key"]["value"] == "" and form["auth"]["type"] == "radio"
    # Members see it, with where it sends the data, and not its address; they cannot add one.
    login(client, world.student)
    assert 'id="queve-app"' in client.get(f"/p/{world.project.slug}/connectors/").content.decode()
    student = Page(world.student, world.project)
    seen = student.call("GET").json()
    assert seen["connectors"][0]["name"] == "Catálogo de la biblioteca" and seen["connectors"][0]["domain"] == "catalogo.example.org"
    assert "url" not in seen["connectors"][0] and seen["manage"] is False
    assert student.call("POST", "", {**DATA, "name": "Otro"}).status_code == 403
    # The card of «Servicios IA», and the Chat card says it carries it.
    detail = services_tab(client, world.project.slug)
    cards = {c["id"]: c for c in detail["custom"]["cards"]}
    assert "connectors" in cards and "1 servidor MCP" in [b["note"] for b in detail["buttons"] if b["id"] == "chat"][0]


def test_the_short_name_is_proposed_from_the_name_and_unique_in_the_project(world):
    lead = Page(world.lead, world.project)
    assert lead.call("POST", "", DATA).status_code == 201
    assert McpServer.objects.get().slug == "catalogo-de-la-biblioteca"
    # Another with a name of the same short name: the next one; one written by hand, as it is.
    second = McpServer.objects.create(project_id=world.project.slug, name="Catálogo de la Biblioteca ", description="x",
                                      url="https://b.example.org/mcp")
    assert second.slug == "catalogo-de-la-biblioteca-2"
    assert lead.call("POST", "", {**DATA, "name": "Normativa", "slug": "normas"}).status_code == 201
    assert McpServer.objects.filter(slug="normas").exists()
    assert "Ya hay un servidor MCP con el nombre corto «normas»" in lead.errors({**DATA, "name": "Otra", "slug": "normas"})
    assert "Solo minúsculas, números y guiones" in lead.errors({**DATA, "name": "Otra más", "slug": "Con Espacios"})
    # The same name in another project: its own.
    other = McpServer.objects.create(project_id=world.other.slug, name="Normativa", description="x", url="https://n.example.org/mcp")
    assert other.slug == "normativa"


def test_the_short_name_in_the_management_api(client, world):
    from datetime import timedelta

    from django.utils import timezone

    from projects import tokens

    secret = tokens.create(world.lead, name="t", scopes=["projects:read", "projects:write"], project=world.project,
                           origin="pruebas", expires_at=timezone.now() + timedelta(days=1))[1]
    api = f"/api/queve/v1/projects/{world.project.slug}/connectors"
    auth = {"HTTP_AUTHORIZATION": f"Bearer {secret}"}
    created = client.post(api, {**DATA, "slug": "catalogo"}, content_type="application/json", **auth)
    assert created.status_code == 201, created.content
    assert created.json()["slug"] == "catalogo"
    changed = client.patch(f"{api}/{created.json()['id']}", {"description": "Otra."}, content_type="application/json",
                           **auth)
    assert changed.json()["slug"] == "catalogo"                         # what is not sent does not change
    assert client.post(api, {**DATA, "name": "Otro", "slug": "catalogo"}, content_type="application/json",
                       **auth).json()["error"]["fields"]["connector"]["slug"]


def test_the_connector_goes_to_librechat_shared_only_with_its_project(world, fake_chat, fake_skills_chat):
    ana, luis = enter(fake_chat, world.student, world.project), enter(fake_chat, world.other_student, world.other)
    lead = Page(world.lead, world.project)
    lead.call("POST", "", {**DATA, "auth": "key", "key": "secreta"})
    librechat.sync_project(world.project)
    librechat.sync_project(world.other)
    connector = McpServer.objects.get()
    server = fake_skills_chat.servers[chat_copy(connector).chat_name]
    assert server["author"] == "tech-" + librechat.author_name(world.project)
    assert server["config"]["title"] == "Catalogo de la biblioteca"          # LibreChat: no accents
    assert server["config"]["apiKey"] == {"key": "secreta", "source": "admin", "authorization_type": "bearer"}
    assert fake_skills_chat.connectors(ana) == ["Catalogo de la biblioteca"] and fake_skills_chat.connectors(luis) == []
    # A change goes to the same server, and keeps the key if it is left empty.
    lead.call("PATCH", f"/{connector.pk}", {**DATA, "description": "Otra.", "auth": "key", "key": ""})
    assert librechat.stale(world.project) and librechat.sync_if_stale(world.project)
    assert fake_skills_chat.servers[chat_copy(connector).chat_name]["config"]["description"] == "Otra."
    assert fake_skills_chat.servers[chat_copy(connector).chat_name]["config"]["apiKey"]["key"] == "secreta"
    # Its key, only when it changed (agentplugins records each one it gives).
    from audit.models import AuditEvent

    given = AuditEvent.objects.filter(action="agentplugins.mcp-key").count()
    librechat.sync_project(world.project)
    assert AuditEvent.objects.filter(action="agentplugins.mcp-key").count() == given
    # The project stops offering the connectors: no longer shared with its group.
    world.project.services_offered = [s for s in world.project.services_offered if s != "connectors"]
    world.project.save()
    librechat.sync_project(world.project)
    assert fake_skills_chat.connectors(ana) == []
    world.project.services_offered = [*world.project.services_offered, "connectors"]
    world.project.save()
    librechat.sync_project(world.project)
    assert fake_skills_chat.connectors(ana) == ["Catalogo de la biblioteca"]
    # Deleted in the portal, deleted in LibreChat.
    assert lead.call("DELETE", f"/{connector.pk}").status_code == 204
    assert not fake_skills_chat.servers and not McpServer.objects.exists()


def test_the_copy_makes_again_what_was_deleted_in_librechat(world, fake_chat, fake_skills_chat):
    """docs/design/skills.md, 3.3: the group of the project deleted by hand in LibreChat is made again with the
    servers shared with it, and a server deleted there is made again, although nothing changed in the portal (E42,
    E43)."""
    from chat.models import ProjectChat

    ana = enter(fake_chat, world.student, world.project)
    connector = McpServer.objects.create(project_id=world.project.slug, name="Catálogo", description="Libros.",
                                         url="https://catalogo.example.org/mcp")
    librechat.sync_project(world.project)
    assert fake_skills_chat.connectors(ana) == ["Catalogo"]
    group = ProjectChat.objects.get(project_id=world.project.slug).group_id
    fake_skills_chat.call(api.admin(), "DELETE", f"/api/admin/groups/{group}")
    assert fake_skills_chat.connectors(ana) == []
    assert librechat.sync_project(world.project)
    assert fake_skills_chat.connectors(ana) == ["Catalogo"]
    fake_skills_chat.call(mongo.existing_user(librechat.author_name(world.project)), "DELETE",
                          f"/api/mcp/servers/{chat_copy(connector).chat_name}")
    assert fake_skills_chat.connectors(ana) == []
    assert librechat.sync_project(world.project)
    assert chat_copy(connector).chat_name in fake_skills_chat.servers and fake_skills_chat.connectors(ana) == ["Catalogo"]


def test_the_page_of_the_chat_lists_the_connectors(client, world):
    McpServer.objects.create(project_id=world.project.slug, name="Catálogo", description="Libros.",
                             url="https://catalogo.example.org/mcp")
    login(client, world.student)
    from agentplugins.tests.test_in_queve import page_token

    chat = client.get(f"/api/queve/v1/projects/{world.project.slug}/chat",
                      **page_token(world.student, world.project)).json()     # what <queve-chat> paints
    assert chat["carries"] == "3 habilidades · 1 servidor MCP"
    assert chat["connectors"] == [{"name": "Catálogo", "description": "Libros.", "domain": "catalogo.example.org"}]


def test_with_the_feature_off_there_are_no_connectors(client, world, settings):
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, "agentplugins": False}
    login(client, world.lead)
    assert client.get(f"/p/{world.project.slug}/connectors/").status_code == 404
    assert Page(world.lead, world.project).call("GET").status_code == 404
    assert "connectors" not in [c["id"] for c in services_tab(client, world.project.slug)["custom"]["cards"]]


def test_deleting_the_data_of_a_project_deletes_its_connectors(world, fake_skills_chat):
    from projects import services

    McpServer.objects.create(project_id=world.project.slug, name="Catálogo", description="Libros.",
                             url="https://catalogo.example.org/mcp")
    librechat.sync_project(world.project)
    assert fake_skills_chat.servers
    services.delete_project(None, world.project)        # project.deleting, to the chat and the connectors
    assert not McpServer.objects.exists() and not fake_skills_chat.servers
