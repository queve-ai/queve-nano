"""The MCP servers alone, on the double of queve of the SDK (the fixture queve), without queve nor its code: the
project of the double offers them, its person is its owner, and its API takes the token of the double. The domains that the administration allows are those of the settings (CONNECTOR_DOMAINS); without
them, none. What they give the other services is the same: their events (mcp-server.changed, mcp-server.deleted) and
their API for the services (peers.py: the servers as the mcp.json of an Agent Plugin, and their keys only for the
chat)."""

import json

import pytest
from django.conf import settings

from agentplugins.tests.conftest import deleting

from agentplugins import plugins
from agentplugins.models import McpServer

pytestmark = pytest.mark.django_db
PROJECT = settings.STANDALONE_PROJECT
API = f"/api/queve/v1/projects/{PROJECT}/connectors"
SERVER = {"name": "Catálogo de la biblioteca", "description": "Busca libros en el catálogo.",
          "url": "https://catalogo.example.org/mcp", "auth": "key", "key": "secreta"}


@pytest.fixture(autouse=True)
def domains(settings):
    settings.CONNECTOR_DOMAINS = ["example.org"]


@pytest.fixture(autouse=True)
def double(queve):
    """Every test on the double of queve of the SDK."""
    return queve


def bearer() -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {settings.STANDALONE_TOKEN}"}


def call(client, method: str, path: str = "", body: dict | None = None):
    return client.generic(method, API + path, data="" if body is None else json.dumps(body),
                          content_type="application/json", **bearer())


@pytest.fixture
def events(queve, commit_at_once):
    return queve.events


def test_the_owner_adds_one_only_in_the_allowed_domains_and_says_it_by_its_events(client, events):
    listed = call(client, "GET").json()
    assert listed["offered"] is True and listed["domains"] == ["example.org"] and listed["connectors"] == []
    refused = call(client, "POST", body={**SERVER, "url": "https://mcp.example.com/mcp"})
    assert refused.status_code == 400 and "url" in refused.json()["error"]["fields"]["connector"]
    created = call(client, "POST", body=SERVER)
    assert created.status_code == 201 and created.json()["slug"] == "catalogo-de-la-biblioteca"
    assert created.json()["has_key"] is True and "key" not in created.json()
    server = McpServer.objects.get()
    assert (server.project_id, server.created_by, server.key) == (PROJECT, settings.STANDALONE_PERSON, "secreta")
    assert call(client, "PATCH", f"/{server.pk}", {"description": "Otra."}).status_code == 200
    assert McpServer.objects.get().key == "secreta"          # an empty key keeps the one it had
    assert call(client, "DELETE", f"/{server.pk}").status_code == 204 and not McpServer.objects.exists()
    assert [(e["type"], e["project"], e["data"]) for e in events] == [
        ("mcp-server.changed", PROJECT, {"server": server.pk}),
        ("mcp-server.changed", PROJECT, {"server": server.pk}),
        ("mcp-server.deleted", PROJECT, {"server": server.pk, "name": "catalogo-de-la-biblioteca"})]
    assert client.get(API).status_code == 401


def test_without_allowed_domains_none_is_added(client, settings):
    settings.CONNECTOR_DOMAINS = []
    answer = call(client, "POST", body=SERVER)
    assert answer.status_code == 400 and "ninguno" in json.dumps(answer.json(), ensure_ascii=False)


def test_another_service_reads_them_as_the_mcp_json_of_an_agent_plugin_without_their_keys(client, queve):
    """peers.py: the servers as mcp.json (Agent Plugins 1.0), never with their key, which only the services that need
    it get (plugins.KEY_CONSUMERS: the chat), recorded."""
    call(client, "POST", body=SERVER)
    server = McpServer.objects.get()
    process = {"HTTP_X_QUEVE_SERVICE_TOKEN": queve.credential, "HTTP_X_QUEVE_SERVICE": "chat"}
    api = "/internal/agentplugins/v1/api"
    found = client.get(f"{api}/plugins", {"project": PROJECT}, **process).json()["plugins"][PROJECT]
    assert found["mcp"] == {"$schema": plugins.MCP_SCHEMA, "mcpServers": {"catalogo-de-la-biblioteca": {
        "type": "streamable-http", "url": "https://catalogo.example.org/mcp"}}}
    (listed,) = found["mcp_servers"]
    assert (listed["id"], listed["has_key"], listed["domain"]) == (server.pk, True, "catalogo.example.org")
    assert "secreta" not in json.dumps(found)
    key = f"{api}/projects/{PROJECT}/mcp-servers/{server.pk}/key"
    assert client.post(key, **process).json() == {"key": "secreta"}
    assert client.post(key, **{**process, "HTTP_X_QUEVE_SERVICE": "documents"}).status_code == 403
    assert client.post(key.replace(f"/{server.pk}/", "/999/"), **process).status_code == 404
    assert client.post(key, HTTP_X_QUEVE_SERVICE="chat").status_code == 403       # without the credential


def test_the_revision_of_a_server_changes_with_its_key(client):
    """The chat asks the key again only when the server changes: its revision says it, without giving it."""
    call(client, "POST", body=SERVER)
    server = McpServer.objects.get()
    before = plugins.revision(server)
    server.key = "otra"
    assert plugins.revision(server) != before and "otra" not in plugins.revision(server)


def test_its_servers_go_with_the_project_by_the_event_of_queve(client, queve):
    """project.deleting by its call back (hooks/events), as queve sends it; twice, without effect, and it says so."""
    McpServer.objects.create(project_id=PROJECT, name="Uno", description="d", url="https://a.example.org/mcp")
    McpServer.objects.create(project_id="otro", name="Uno", description="d", url="https://a.example.org/mcp")
    for delivery in ("1", "2"):
        assert deleting(client, queve, delivery).status_code == 200
    assert list(McpServer.objects.values_list("project_id", flat=True)) == ["otro"]
    assert [d["project"] for d in queve.deletions] == [PROJECT, PROJECT]
