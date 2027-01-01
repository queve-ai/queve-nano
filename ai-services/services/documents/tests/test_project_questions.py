"""The folders of the documents of an expert, and the questions to all the experts of a project at
once from the page of one of them (docs/design/documents.md, 2.1 and 2.3)."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from documents.models import Collection, Document

from .conftest import api, at, boot, publish_markdown, upload

pytestmark = pytest.mark.django_db
API = {"HTTP_X_REQUESTED_WITH": "documents", "content_type": "application/json"}
NETWORKS = "# Redes\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"
LABS = "# Prácticas\n\n## Entregas\n\nLas convocatorias de las prácticas tienen dos entregas por curso.\n"


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


def post(client, url, data):
    return client.post(url, json.dumps(data), content_type="application/json")


def events(response) -> list[dict]:
    body = b"".join(response.streaming_content).decode()
    return [json.loads(line[5:]) for line in body.split("\n\n") if line.startswith("data:")]


def test_the_folders_of_the_documents(client, world, collection, gateway):
    login(client, world.lead)
    r = client.post(api("documents"), {"file": upload("tema-1.md", NETWORKS), "folder": "  Teoría   y  más "})
    assert r.status_code == 201 and r.json()["data"][0]["folder"] == "Teoría y más"
    tema = Document.objects.get(slug="tema-1")
    other = publish_markdown(world.lead, collection, "Calendario", NETWORKS)
    publish_markdown(world.lead, collection, "Guía", NETWORKS)
    # Several at once to a folder; empty, out of the folders.
    r = post(client, api("documents/batch"), {"action": "folder", "folder": "Organización", "documents": [other.pk]})
    assert r.json()["results"] == [{"id": other.pk, "ok": True}]
    assert client.get(api("documents")).json()["folders"] == ["Organización", "Teoría y más"]
    post(client, api("documents/batch"), {"action": "folder", "folder": "", "documents": [tema.pk]})
    assert client.get(api("documents")).json()["folders"] == ["Organización"]
    # And one by one, in its page.
    form = client.get(api(f"documents/{other.pk}?describe=true")).json()["forms"]["document"]
    assert any(f["name"] == "folder" and f["value"] == "Organización" for f in form)
    values = {f["name"]: f["value"] for f in form if f["name"] != "slug"}
    r = client.patch(api(f"documents/{other.pk}"), json.dumps({**values, "folder": "Calendarios"}),
                     content_type="application/json")
    assert r.status_code == 200 and r.json()["folder"] == "Calendarios"
    # Whoever asks sees them in their folders.
    login(client, world.student)
    folders = {d["title"]: d["folder"] for d in client.get(api("documents")).json()["data"]}
    assert folders == {"Calendario": "Calendarios", "Guía": ""}


@pytest.fixture
def experts(world, collection, gateway):
    """Two experts of the project for all its members, a personal one of its owner, and one of another project."""
    labs = Collection.objects.create(project=world.project, name="Prácticas", contact="el laboratorio",
                                     created_by=world.lead.username, scope="project")
    mine = Collection.objects.create(project=world.project, name="Mis notas", created_by=world.lead.username)
    foreign = Collection.objects.create(project=world.other, name="Ajeno", created_by=world.other_lead.username, scope="project")
    docs = {"redes": publish_markdown(world.lead, collection, "Redes", NETWORKS),
            "labs": publish_markdown(world.lead, labs, "Entregas", LABS),
            "mine": publish_markdown(world.lead, mine, "Notas", LABS),
            "foreign": publish_markdown(world.other_lead, foreign, "Ajeno", LABS)}
    Collection.objects.create(project=world.project, name="Vacío", created_by=world.lead.username, scope="project")
    return type("Experts", (), dict(labs=labs, mine=mine, foreign=foreign, docs=docs))


def test_the_tree_of_the_experts_of_the_project(client, world, collection, experts):
    login(client, world.student)
    # The page says how many others the person can ask (not the personal one, nor the empty one).
    assert boot(client, at())["assistant"]["otherExperts"] == 1
    data = client.get(api("documents?experts=all")).json()
    assert [(e["name"], [d["title"] for d in e["documents"]]) for e in data["experts"]] == [
        ("Redes de ordenadores", ["Redes"]), ("Prácticas", ["Entregas"])]
    assert data["experts"][1]["url"] == "http://testserver" + at(name="Prácticas") and data["experts"][1]["chat_open"]
    # Its owner also asks its personal expert, from any of them.
    login(client, world.lead)
    names = [e["name"] for e in client.get(api("documents?experts=all", name="Prácticas")).json()["experts"]]
    assert names == ["Prácticas", "Mis notas", "Redes de ordenadores"]
    # Never inside another web.
    assert client.get(api("documents?experts=all&widget=1")).status_code == 404


def test_ask_all_the_experts_at_once(client, world, collection, experts, gateway):
    login(client, world.student)
    r = client.post(api("ask"), json.dumps({"question": "¿Cuántas convocatorias hay?", "experts": "all", "stream": True}),
                    **API)
    found = events(r)
    sources = next(e for e in found if e["type"] == "sources")["sources"]
    assert {s["collection"] for s in sources} == {collection.slug, experts.labs.slug}
    _, payer, model, messages = next(c for c in gateway.calls if c[0] == "stream")
    # This expert leads: its instructions and its model; the project pays, from the part of the person.
    assert "Eres «Redes de ordenadores»" in messages[0]["content"]
    assert "varios expertos del proyecto: «Redes de ordenadores», «Prácticas»" in messages[0]["content"]
    assert "«Prácticas» · Entregas" in messages[1]["content"]
    assert (payer.project, payer.subject) == (world.project.slug, world.student.username) and model == "llm-chat"
    # The documents marked, only of those experts that the person can ask.
    gateway.calls.clear()
    events(client.post(api("ask"), json.dumps({"question": "¿Cuántas convocatorias hay?", "experts": "all", "stream": True,
                                                 "documents": [experts.docs["labs"].pk]}), **API))
    _, _, _, messages = next(c for c in gateway.calls if c[0] == "stream")
    assert "Entregas" in messages[1]["content"] and "Redes ·" not in messages[1]["content"]
    for doc in ("mine", "foreign"):
        r = client.post(api("ask"), json.dumps({"question": "x", "experts": "all", "documents": [experts.docs[doc].pk]}),
                        **API)
        assert r.status_code == 404
    # An expert whose chat is closed is searched, but it does not answer.
    Collection.objects.filter(pk=experts.labs.pk).update(chat_closes_at=timezone.now() - timedelta(hours=1))
    r = client.post(api("ask"), json.dumps({"question": "x", "experts": "all", "documents": [experts.docs["labs"].pk]}), **API)
    assert r.status_code == 409 and "chat cerrado" in r.json()["error"]["message"]
    r = client.post(api("search"), json.dumps({"query": "convocatorias", "experts": "all"}), **API)
    assert {s["collection"] for s in r.json()["results"]} == {collection.slug, experts.labs.slug}
    # Not inside another web; with the token of context of the page, without its header (nothing to protect).
    assert client.post(api("ask?widget=1"), json.dumps({"question": "x", "experts": "all"}), **API).status_code == 404
    assert client.post(api("search"), json.dumps({"query": "x", "experts": "all"}),
                       content_type="application/json").status_code == 200


def test_who_is_not_a_member_does_not_reach_the_others(client, world, collection, experts):
    login(client, world.other_student)
    assert client.get(api("documents?experts=all")).status_code == 404
    r = client.post(api("search"), json.dumps({"query": "convocatorias", "experts": "all"}), **API)
    assert r.status_code == 404
