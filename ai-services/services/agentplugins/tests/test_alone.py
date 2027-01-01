"""The skills alone, on the double of queve of the SDK (the fixture queve), without queve nor its code: the project of
the double offers them, its person is its owner, and its API takes the token of the double. What they give the other services is the same: their events (skill.changed, skill.deleted) and their API for the
services (peers.py: the skills as an Agent Plugin), which the chat asks."""

import json

import pytest
from django.conf import settings

from agentplugins.tests.conftest import deleting

from agentplugins import plugins
from agentplugins.models import PlatformSkillOff, Skill
from agentplugins.platform import PLATFORM

pytestmark = pytest.mark.django_db
PROJECT = settings.STANDALONE_PROJECT
API = f"/api/queve/v1/projects/{PROJECT}/skills"
SKILL = {"name": "corregir-algoritmo", "title": "Corregir un algoritmo", "description": "Para corregir algoritmos.",
         "instructions": "1. Ejecútalo con un caso pequeño.\n2. Señala el primer error."}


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
    """The events that the service emits (the double keeps them): what the services that use the skills (the chat, in
    queve) hear of their changes."""
    return queve.events


def test_the_project_offers_those_of_the_platform_and_none_of_its_own(client):
    answer = call(client, "GET")
    assert answer.status_code == 200
    data = answer.json()
    assert data["offered"] is True and data["manage"] is True and data["skills"] == []
    assert [s["name"] for s in data["platform"]] == [s.name for s in PLATFORM] and all(s["on"] for s in data["platform"])
    assert client.get(API).status_code == 401


def test_the_owner_creates_changes_and_deletes_a_skill_and_says_it_by_its_events(client, events):
    created = call(client, "POST", body=SKILL)
    assert created.status_code == 201 and "chat_synced" not in created.json()
    skill = Skill.objects.get()
    pk = skill.pk
    assert (skill.project_id, skill.name, skill.created_by) == (PROJECT, "corregir-algoritmo", settings.STANDALONE_PERSON)
    changed = call(client, "PATCH", "/corregir-algoritmo", {"only_when_asked": True})
    assert changed.status_code == 200 and Skill.objects.get().only_when_asked is True
    assert call(client, "PATCH", "/corregir-algoritmo", {"only_when_asked": "sí"}).status_code == 400
    assert call(client, "DELETE", "/corregir-algoritmo").status_code == 204 and not Skill.objects.exists()
    assert [(e["type"], e["project"], e["data"]) for e in events] == [
        ("skill.changed", PROJECT, {"skill": f"p:{pk}"}), ("skill.changed", PROJECT, {"skill": f"p:{pk}"}),
        ("skill.deleted", PROJECT, {"skill": f"p:{pk}", "name": "corregir-algoritmo"})]


def test_a_skill_with_a_name_that_is_not_valid_is_refused_with_its_fields(client):
    answer = call(client, "POST", body={**SKILL, "name": "Con Espacios"})
    assert answer.status_code == 400 and "name" in answer.json()["error"]["fields"]["skill"]
    assert not Skill.objects.exists()


def test_the_owner_chooses_those_of_the_platform(client, events):
    first = PLATFORM[0].name
    answer = call(client, "PUT", "/platform", {"on": [first]})
    assert answer.status_code == 200 and [s["name"] for s in answer.json()["platform"] if s["on"]] == [first]
    assert set(PlatformSkillOff.objects.values_list("name", flat=True)) == {s.name for s in PLATFORM[1:]}
    assert call(client, "PUT", "/platform", {"on": ["no-existe"]}).status_code == 400
    assert [(e["type"], e["project"], e["data"]) for e in events] == [("skill.changed", PROJECT, {"skill": ""})]


def test_another_service_reads_them_as_an_agent_plugin(client, queve):
    """peers.py, as the chat asks it: the skills of the platform that the project offers and its own, each one with its
    SKILL.md."""
    call(client, "POST", body=SKILL)
    call(client, "PUT", "/platform", {"on": [PLATFORM[0].name]})
    process = {"HTTP_X_QUEVE_SERVICE_TOKEN": queve.credential, "HTTP_X_QUEVE_SERVICE": "chat"}
    found = client.get("/internal/agentplugins/v1/api/plugins", {"project": PROJECT}, **process).json()["plugins"][PROJECT]
    assert found["offered"]["skills"] is True and found["plugin"]["$schema"] == plugins.PLUGIN_SCHEMA
    assert [(s["name"], s["platform"]) for s in found["skills"]] == [(PLATFORM[0].name, True),
                                                                      ("corregir-algoritmo", False)]
    own = found["skills"][1]
    assert own["id"] == f"p:{Skill.objects.get().pk}" and own["files"]["SKILL.md"].startswith(
        '---\nname: corregir-algoritmo\ndescription: "Para corregir algoritmos."\n')
    assert own["files"]["SKILL.md"].endswith(SKILL["instructions"] + "\n")
    everything = client.get("/internal/agentplugins/v1/api/platform", **process).json()
    assert [s["name"] for s in everything["skills"]] == [s.name for s in PLATFORM]


def test_their_api_for_the_services_on_the_sdk(client, queve):
    """The same API on the SDK (peers.py, /internal/agentplugins/v1/api/): several projects in one request, as the
    process (for a person too) or on behalf of the person of a delegated token; the key of a server, only for the chat."""
    call(client, "POST", body=SKILL)
    process = {"HTTP_X_QUEVE_SERVICE_TOKEN": queve.credential, "HTTP_X_QUEVE_SERVICE": "chat"}
    api = "/internal/agentplugins/v1/api"
    many = client.get(f"{api}/plugins", {"project": [PROJECT, "otro"]}, **process)
    assert many.status_code == 200, many.content
    assert list(many.json()["plugins"]) == [PROJECT]
    assert [s["name"] for s in many.json()["plugins"][PROJECT]["skills"]][-1] == "corregir-algoritmo"
    seen = client.get(f"{api}/plugins", {"project": PROJECT, "person": settings.STANDALONE_PERSON}, **process).json()
    assert [s["name"] for s in seen["plugins"][PROJECT]["skills"]][-1] == "corregir-algoritmo"
    assert client.get(f"{api}/plugins", {"project": [f"p{n}" for n in range(101)]}, **process).status_code == 400
    # On behalf of the person of the delegated token that the caller sent: their project, as they see it.
    token = f"delegated-{queve.person}-{queve.project}"
    mine = client.get(f"{api}/plugins", {"project": PROJECT}, HTTP_AUTHORIZATION=f"Bearer {token}", **process)
    assert mine.status_code == 200 and list(mine.json()["plugins"]) == [PROJECT], mine.content
    assert client.get(f"{api}/plugins", {"project": [PROJECT, "otro"]}, HTTP_AUTHORIZATION=f"Bearer {token}",
                      **process).status_code == 400
    assert [s["name"] for s in client.get(f"{api}/platform", **process).json()["skills"]] == [s.name for s in PLATFORM]
    # Without the credential, or as a service that may not have the key of a server.
    assert client.get(f"{api}/platform", HTTP_X_QUEVE_SERVICE="chat").status_code == 403
    other = {**process, "HTTP_X_QUEVE_SERVICE": "hello"}
    assert client.post(f"{api}/projects/{PROJECT}/mcp-servers/1/key", **other).status_code == 403
    assert client.post(f"{api}/projects/{PROJECT}/mcp-servers/999/key", **process).status_code == 404


def test_its_skills_go_with_the_project_by_the_event_of_queve(client, queve):
    """project.deleting by its call back (hooks/events), as queve sends it; twice, without effect, and it says so."""
    Skill.objects.create(project_id=PROJECT, name="mia", title="Mía", description="d", instructions="i")
    Skill.objects.create(project_id="otro", name="mia", title="Mía", description="d", instructions="i")
    PlatformSkillOff.objects.create(project_id=PROJECT, name=PLATFORM[0].name)
    for delivery in ("1", "2"):
        assert deleting(client, queve, delivery).status_code == 200
    assert list(Skill.objects.values_list("project_id", flat=True)) == ["otro"]
    assert not PlatformSkillOff.objects.exists()
    assert [d["project"] for d in queve.deletions] == [PROJECT, PROJECT]


def test_the_skills_and_the_servers_stay_without_the_person_whose_account_was_deleted(queve):
    from queve_service.ids import rows_of_person

    from agentplugins.models import McpServer, Skill

    for n, person in enumerate(("kc-ana", "kc-luis")):
        Skill.objects.create(project_id=queve.project, name=f"s{n}", title="S", description="d", instructions="i",
                             created_by=person)
        McpServer.objects.create(project_id=queve.project, slug=f"m{n}", name=f"M{n}", url="https://mcp.example.org",
                                 created_by=person)
    for _ in range(2):
        assert queve.emit("person.deleted", "", {"subject": "kc-ana", "person": 7})[0] == 200
    assert Skill.objects.count() == McpServer.objects.count() == 2
    assert rows_of_person("agentplugins", "kc-ana") == 0 and rows_of_person("agentplugins", "kc-luis") == 2


def test_the_skills_of_the_platform_are_the_same_ones_in_each_language():
    from agentplugins.platform import ENGLISH, SPANISH

    assert len(ENGLISH) == len(SPANISH) == len({s.name for s in ENGLISH}) and all(len(s.name) <= 64 and len(s.description) <= 1024 for s in ENGLISH)
