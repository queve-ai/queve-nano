"""The management that the app of the experts does, with the session of the portal, through the public API
(documents/api/; docs/design/documents.md, 3.6 and 11): the permissions of each role, without an account,
with the app off, the CSRF token, and the errors of the forms of today, which stay the validators."""

import json

import pytest
from django.test import Client

from documents.models import Collection, Document, DocumentVersion

from .conftest import api, at, boot, boot_answer, experts_api, own_page, publish_markdown, run_queue, upload
from .conftest import feature_off, features_on

pytestmark = pytest.mark.django_db
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"
JSON = "application/json"


@pytest.fixture(autouse=True)
def app_on(settings):
    features_on(settings)


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


def send(client, method, url, data=None, **extra):
    return client.generic(method, url, json.dumps(data if data is not None else {}), content_type=JSON, **extra)


def fields(response, group: str) -> dict:
    return response.json()["error"]["fields"][group]


def test_who_can_see_the_management(client, world, collection, gateway, settings):
    publish_markdown(world.lead, collection, "Guía", TEXT)
    assert client.get(api()).status_code == 404                       # restricted: nothing without an account
    login(client, world.student)
    assert client.get(api()).json()["manage"] is False
    assert send(client, "PATCH", api(), {"name": "Otro"}).status_code == 403
    login(client, world.other_lead)
    assert client.get(api()).status_code == 404
    for user in (world.lead, world.admin):
        login(client, user)
        expert = client.get(api() + "?describe=true").json()
        docs = client.get(api("documents?describe=true")).json()
        assert expert["manage"] and expert["id"] == collection.slug and docs["data"][0]["title"] == "Guía"
        assert docs["data"][0]["last"]["status"] == "published" and docs["data"][0]["version"] == 1
        form = {f["name"]: f for f in expert["form"]}
        assert form["name"]["value"] == "Redes de ordenadores" and form["scope"]["type"] == "select"
        assert form["chat_closes_at"]["type"] == "datetime" and form["allow_download"]["type"] == "checkbox"
        assert {f["name"] for f in docs["forms"]["upload"]} >= {"file", "title", "visibility", "source"}
        assert expert["can_add"] and expert["space"]["max_file_mb"] == 50
    feature_off(settings, "documents")
    assert client.get(api()).status_code == 404


@pytest.mark.in_queve("the session of the web of queve, which the API does not take")
def test_the_settings_are_validated_by_the_form_of_today(world, collection):
    from django.utils import timezone

    Collection.objects.filter(pk=collection.pk).update(terms_accepted_at=timezone.now())
    from tests.app_client import AppClient

    # The app, with the token of context of its page and without the token of Django: there is no cookie to protect.
    client = AppClient(enforce_csrf_checks=True)
    login(client, world.lead)
    values = {f["name"]: f["value"] for f in client.get(api() + "?describe=true").json()["form"]}
    # The session alone is nobody: the expert is not found.
    bare = login(Client(enforce_csrf_checks=True), world.lead)
    assert send(bare, "PATCH", api(), {**values, "name": "Otro"}).status_code == 404
    r = send(client, "PATCH", api(), {**values, "name": "Redes II", "chat_opens_at": "2026-12-01T10:00",
                                      "chat_closes_at": "2026-11-01T10:00"})
    assert r.status_code == 400 and fields(r, "expert")["chat_closes_at"] == ["El cierre debe ser posterior a la apertura."]
    r = send(client, "PATCH", api(), {**values, "name": "Redes II", "allow_download": False})
    assert r.status_code == 200 and r.json()["name"] == "Redes II"
    collection.refresh_from_db()
    assert collection.name == "Redes II" and not collection.allow_download
    # The default assistant of the project.
    r = send(client, "PUT", experts_api(world.project) + "/default", {"expert": collection.slug})
    assert r.json() == {"expert": collection.slug}
    assert Collection.default_of(world.project) == collection


def test_upload_import_order_and_batches(client, world, collection, gateway):
    login(client, world.lead)
    r = client.post(api("documents"), {"file": upload("tema-1.md", TEXT), "title": "Tema 1"})
    assert r.status_code == 201 and r.json()["data"][0]["slug"] == "tema-1"
    r = client.post(api("documents"), {"title": "Sin fichero"})
    assert r.status_code == 400 and "file" in fields(r, "upload")
    r = client.post(api("documents"), {"file": upload("x.exe", b"MZ"), "title": "X"})
    assert r.status_code == 400 and "Formato no admitido" in r.json()["error"]["message"]
    r = send(client, "POST", api("documents"), {"url": "no es una dirección"})
    assert r.status_code == 400 and "url" in fields(r, "import")
    client.post(api("documents"), {"file": upload("tema-2.md", TEXT), "title": "Tema 2"})
    ids = list(Document.objects.filter(collection=collection).order_by("title").values_list("pk", flat=True))
    for doc in Document.objects.filter(collection=collection):
        from documents import ingest

        ingest.start_conversion(world.lead, doc.versions.get().pk)
    r = send(client, "PUT", api("documents/order"), {"documents": list(reversed(ids))})
    assert [d["title"] for d in r.json()["data"]] == ["Tema 2", "Tema 1"]
    r = send(client, "POST", api("documents/batch"), {"action": "publish", "documents": ids})
    assert all(x["ok"] for x in r.json()["results"])
    run_queue()
    assert DocumentVersion.objects.filter(document__collection=collection, status="published").count() == 2
    r = send(client, "POST", api("documents/batch"), {"action": "public", "documents": ids[:1]})
    assert r.json()["results"] == [{"id": ids[0], "ok": True}] and client.get(api()).json()["public"]["requested"]
    r = send(client, "POST", api("documents/batch"), {"action": "publish", "documents": ids[:1]})
    assert r.json()["results"][0]["ok"] is False
    send(client, "POST", api("documents/batch"), {"action": "remove", "documents": ids[1:]})
    assert [d["title"] for d in client.get(api("documents")).json()["data"]] == ["Tema 1"]
    # A personal assistant has nothing public.
    personal = Collection.objects.create(project=world.project, name="Mío", created_by=world.lead.username)
    r = send(client, "POST", api("documents/batch", name="Mío"), {"action": "public", "documents": ids[:1]})
    assert r.json()["results"] == []
    r = client.post(api("documents", name="Mío"), {"file": upload("a.md", TEXT), "visibility": "public"})
    assert r.status_code == 400 and "visibility" in fields(r, "upload")
    assert personal.pk


def test_a_document_its_versions_and_its_review(client, world, collection, gateway):
    doc = publish_markdown(world.lead, collection, "Guía", TEXT)
    path = api(f"documents/{doc.pk}")
    login(client, world.student)
    assert "versions" not in client.get(path).json()                 # who uses it reads it, without managing it
    assert send(client, "PATCH", path, {"title": "Otro"}).status_code == 403
    login(client, world.lead)
    data = client.get(path + "?describe=true").json()
    assert data["versions"][0]["published"] and {f["name"] for f in data["forms"]["document"]} >= {"title", "slug", "visibility"}
    assert next(f for f in data["forms"]["document"] if f["name"] == "slug")["disabled"]
    r = send(client, "PATCH", path, {"title": "", "visibility": ""})
    assert r.status_code == 400 and "title" in fields(r, "document")
    r = send(client, "PATCH", path, {"title": "Guía docente", "visibility": "", "position": 3})
    assert r.json()["title"] == "Guía docente"
    # The review: the text, its preview and the correction.
    review = client.get(path + "/versions/1").json()
    assert review["markdown"].startswith("# Normativa") and review["editable"] and 'id="convocatorias"' in review["html"]
    r = send(client, "POST", path + "/versions/1/preview", {"markdown": "# Otro\n\n## Plazos\n\nTexto."})
    assert 'id="plazos"' in r.json()["html"] and r.json()["outline"][1]["anchor"] == "plazos"
    r = send(client, "PATCH", path + "/versions/1", {"markdown": TEXT + "\nUna nota.\n"})
    assert r.json()["corrected"] and "Una nota." in r.json()["markdown"]
    r = send(client, "POST", path + "/versions/1/publish")
    assert r.status_code == 200 and r.json()["status"] == "indexing"
    # A new version, and the retirement.
    r = client.post(path + "/versions", {})
    assert r.status_code == 400 and r.json()["error"]["message"] == "Elige un fichero o una dirección."
    r = client.post(path + "/versions", {"file": upload("guia.md", TEXT + "\nOtra.\n")})
    assert r.status_code == 201 and r.json()["number"] == 2
    assert [v["number"] for v in client.get(path).json()["versions"]][:2] == [2, 1]
    assert client.delete(path).status_code == 204 and not Document.objects.filter(pk=doc.pk).exists()


def test_what_is_public_is_approved_by_the_administration(client, world, collection, gateway):
    Collection.objects.filter(pk=collection.pk).update(public_requested=True, default_visibility="public")
    login(client, world.lead)
    assert send(client, "POST", api("public"), {"decision": "approve"}).status_code == 403
    login(client, world.admin)
    # An expert without published documents cannot be public.
    r = send(client, "POST", api("public"), {"decision": "approve"})
    assert r.status_code == 409 and "no tiene documentos publicados" in r.json()["error"]["message"]
    publish_markdown(world.lead, collection, "Guía", "# Guía\n\nTexto.\n")
    r = send(client, "POST", api("public"), {"decision": "approve"})
    assert r.json()["public"]["approved"] and not r.json()["public"]["requested"]


def test_the_assistants_of_a_project_and_a_new_one(client, world, collection, gateway):
    publish_markdown(world.lead, collection, "Guía", "# Guía\n\nTexto.\n")
    Collection.objects.create(project=world.project, name="Personal de Ana", created_by=world.admin.username)
    project = experts_api(world.project)
    assert client.get(project).status_code == 404
    login(client, world.student)
    data = client.get(project + "?describe=true").json()
    assert [(e["name"], e["manage"]) for e in data["data"]] == [("Redes de ordenadores", False)]
    assert not data["can_create"] and "form" not in data
    assert send(client, "POST", project, {"name": "X", "accept_terms": True}).status_code == 403
    login(client, world.outsider)
    assert client.get(project).status_code == 404
    login(client, world.lead)
    data = client.get(project + "?describe=true").json()
    assert data["can_create"] and [(e["name"], e["manage"]) for e in data["data"]] == [("Redes de ordenadores", True)]
    values = {f["name"]: f["value"] for f in data["form"] if f["name"] != "accept_terms"}
    r = send(client, "POST", project, {**values, "name": "Tutor"})
    assert r.status_code == 400 and "accept_terms" in fields(r, "expert")
    r = send(client, "POST", project, {**values, "name": "Tutor", "accept_terms": True})
    assert r.status_code == 201
    created = Collection.objects.get(name="Tutor")
    # The page proposes it for the project; who does not say it, by the API, gets a personal one.
    assert not created.is_personal and created.created_by == world.lead.username
    assert send(client, "POST", project, {"name": "Sin decirlo", "accept_terms": True}).status_code == 201
    assert Collection.objects.get(name="Sin decirlo").is_personal
    assert r.json()["url"].endswith(created.get_absolute_url()) and r["Location"] == f"/api/queve/v1/experts/{created.slug}"


def test_the_pages_of_the_management_are_the_app(client, world, collection):
    login(client, world.lead)
    for path in ("manage/", "manage/settings"):
        r = client.get(at(path))
        assert r.status_code == 200 and own_page(r)["attributes"] == {"collection": collection.slug}
    assert boot(client, at("manage/"))["viewer"]["manage"]
    assert boot(client, f"/p/{world.project.address}/experts/new")["page"] == "new"
    login(client, world.student)
    answer = boot_answer(client, at("manage/"))          # without documents, a member does not see it
    assert answer.status_code == 404 or not answer.json()["viewer"]["manage"]


def test_the_settings_say_what_is_wrong_while_typing_without_saving(client, world, collection):
    from django.utils import timezone

    Collection.objects.filter(pk=collection.pk).update(terms_accepted_at=timezone.now())
    login(client, world.lead)
    values = {f["name"]: f["value"] for f in client.get(api() + "?describe=true").json()["form"]}
    r = send(client, "PATCH", api() + "?validate=true", {**values, "name": "Otro nombre", "embed_origins": "http://x"})
    assert r.status_code == 200 and not r.json()["valid"] and list(r.json()["fields"]) == ["embed_origins"]
    collection.refresh_from_db()
    assert collection.name == "Redes de ordenadores"           # nothing saved
    assert send(client, "PATCH", api() + "?validate=true", values).json() == {"valid": True, "fields": {}}
    r = send(client, "POST", experts_api(world.project) + "?validate=true", {"name": ""})
    assert {"name", "accept_terms"} <= set(r.json()["fields"]) and not Collection.objects.filter(name="").exists()
    login(client, world.student)          # without published documents, they do not even see it
    assert send(client, "PATCH", api() + "?validate=true", values).status_code == 404
