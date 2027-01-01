"""The pages of an expert and what its app asks the public API with the session (docs/design/documents.md,
3 and 11): permissions, login or "not found", original, the questions (who pays, streaming, limits), the
search without model, the widget and the management pages."""

import json

import pytest

from documents.models import Collection, QuestionLog
from documents.models import Visit as VisitorEvent

from .conftest import api, at, boot, cid, own_page, publish_markdown

pytestmark = pytest.mark.django_db
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"
API = {"HTTP_X_REQUESTED_WITH": "documents", "content_type": "application/json"}


@pytest.fixture
def published(world, collection, gateway):
    guide = publish_markdown(world.lead, collection, "Guía", TEXT, visibility="public")
    notes = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    return guide, notes


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


def events(response) -> list[dict]:
    body = b"".join(response.streaming_content).decode()
    return [json.loads(line[5:]) for line in body.split("\n\n") if line.startswith("data:")]


def test_restricted_is_not_found_but_for_who_reads_it(client, world, published):
    """The page is the same for everybody (documents/pages.py): what is restricted does not travel in it, and its
    document in the API is not found for who does not read it, also without an account (the API never asks to log in)."""
    notes = published[1]
    r = client.get(at('docs/apuntes?hl=1'))
    assert r.status_code == 200 and b'id="convocatorias"' not in r.content
    assert client.get(api(f"documents/{notes.pk}")).status_code == 404
    login(client, world.other_student)
    assert client.get(api(f"documents/{notes.pk}")).status_code == 404
    login(client, world.student)
    assert 'id="convocatorias"' in client.get(api(f"documents/{notes.pk}")).json()["html"]


def test_public_documents_without_account_once_approved(client, world, collection, published):
    guide = published[0]
    assert client.get(api("documents")).status_code == 404
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    viewer = boot(client, at())["viewer"]
    assert viewer["restrictedHidden"] and viewer["anonymous"]
    assert [d["title"] for d in client.get(api("documents")).json()["data"]] == ["Guía"]
    # A public document carries its text in the page, for the search engines.
    assert b'id="convocatorias"' in client.get(at('docs/guia')).content
    original = client.get(api(f"documents/{guide.pk}")).json()["original"]
    assert client.get(original + ("&" if "?" in original else "?") + "download=1").status_code == 200
    Collection.objects.filter(pk=collection.pk).update(allow_download=False)
    assert client.get(api(f"documents/{guide.pk}")).json()["original"] is None


def test_ask_streams_an_answer_with_sources_paid_by_the_person(client, world, published, gateway):
    login(client, world.student)
    guide, notes = published
    r = client.post(api('ask'), json.dumps({"question": "¿Cuántas convocatorias hay?", "stream": True,
                                             "documents": [notes.pk]}), **API)
    assert r["Content-Type"].startswith("text/event-stream")
    found = events(r)
    sources = next(e for e in found if e["type"] == "sources")["sources"]
    assert sources and all(s["url"].startswith("http://testserver" + at('docs/apuntes?hl=')) for s in sources)
    assert "".join(e["text"] for e in found if e["type"] == "delta").strip() == gateway.answer
    _, payer, model, messages = next(c for c in gateway.calls if c[0] == "stream")
    # Paid from the part of the person in the quota of the project of the collection.
    assert (payer.project, payer.subject, payer.public) == (world.project.slug, world.student.username, False)
    assert model == "llm-chat"
    assert "[1]" in messages[1]["content"] and "No resuelvas ejercicios" in messages[0]["content"]
    log = QuestionLog.objects.get()
    assert log.outcome == "answered" and not log.anonymous and log.input_tokens == 100


def test_ask_without_answer_in_the_documents(client, world, published, gateway):
    login(client, world.student)
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "horario de la cafetería"}), **API))
    text = "".join(e.get("text", "") for e in found)
    assert "No consta" in text and "el profesor" in text
    assert not any(c[0] == "stream" for c in gateway.calls)


def test_ask_respects_the_scope(client, world, published):
    # With the token of context of the page, the header of the page is not needed: there is no cookie to protect.
    login(client, world.student)
    assert client.post(api('ask'), json.dumps({"question": "x"}), content_type="application/json").status_code == 200
    login(client, world.other_student)
    guide, notes = published
    r = client.post(api('ask'), json.dumps({"question": "x", "documents": [notes.pk]}), **API)
    assert r.status_code == 404


def test_the_questions_of_who_is_not_a_member_are_the_public_use_of_the_project(client, world, collection, published,
                                                                                 gateway, settings):
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    settings.DOCUMENTS_VISITOR_PER_MINUTE = 2
    for _ in range(2):
        found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "¿Cuántas convocatorias hay?"}), **API))
        sources = next(e for e in found if e["type"] == "sources")["sources"]
        assert {s["document"] for s in sources} == {"Guía"}
    _, payer, *_ = next(c for c in gateway.calls if c[0] == "stream")
    assert (payer.project, payer.subject, payer.public) == (world.project.slug, "", True)
    r = client.post(api('ask'), json.dumps({"question": "otra"}), **API)
    assert r.status_code == 429 and "Espera un minuto" in r.json()["error"]["message"]
    assert VisitorEvent.objects.count() == 2 and len(VisitorEvent.objects.first().visitor) == 64
    # Somebody with an account who is not a member of the project (with a token of visitor): its public use too,
    # and only what is public, without the limits of an anonymous visitor.
    gateway.calls.clear()
    login(client, world.other_student)
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "¿Cuántas convocatorias hay?"}), **API))
    assert {s["document"] for s in next(e for e in found if e["type"] == "sources")["sources"]} == {"Guía"}
    _, payer, *_ = next(c for c in gateway.calls if c[0] == "stream")
    assert payer.project == world.project.slug and payer.public
    # When the part of the quota for the public use runs out, it is said so.
    from documents.llm import GatewayError

    # As the door says it: 422 budget_exceeded, as LiteLLM 1.114.1 answers a budget that ran out.
    gateway.fail_with = GatewayError("El proyecto «Redes» ha agotado la parte de su cuota para el uso público. "
                                     "Se renueva el martes 01/12 a las 10:15.", 422, 7200)
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "¿Cuántas convocatorias hay?"}), **API))
    error = next(e for e in found if e["type"] == "error")
    assert "ha agotado por esta semana las preguntas de quien no es miembro" in error["message"]
    assert (error["status"], error["code"]) == (422, "quota_exhausted")
    # Too many questions at a time is another thing: the limit per minute, or a saturated model.
    for failure in (GatewayError("Rate limit exceeded for customer", 429), GatewayError("Servicio saturado", 503)):
        gateway.fail_with = failure
        found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "¿Cuántas convocatorias hay?"}), **API))
        assert "muchas preguntas a la vez" in next(e for e in found if e["type"] == "error")["message"]
    # And a model whose machine is off is neither of them.
    gateway.fail_with = GatewayError("No GPU has that model now", 503, code="model_stopped")
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "¿Cuántas convocatorias hay?"}), **API))
    error = next(e for e in found if e["type"] == "error")
    assert "no hay ninguna GPU" in error["message"] and (error["status"], error["code"]) == (503, "model_stopped")


def test_limit_of_the_chat_quota_is_shown(client, world, published, gateway):
    from documents.llm import GatewayError

    gateway.fail_with = GatewayError("Has alcanzado tu límite de 5 horas de uso del chat. Se renueva hoy a las 18:00.", 422,
                                     7200)
    login(client, world.student)
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "¿Cuántas convocatorias hay?"}), **API))
    error = next(e for e in found if e["type"] == "error")
    assert "Has alcanzado" in error["message"] and "seguir leyendo" in error["message"]
    assert (error["status"], error["code"]) == (422, "quota_exhausted")
    # Without a stream, the same refusal, as LiteLLM 1.114.1 gives it: 422 budget_exceeded, with when it renews.
    r = client.post(api('ask'), json.dumps({"question": "¿Cuántas convocatorias hay?"}), **API)
    assert (r.status_code, r.json()["error"]["code"], r.json()["error"]["type"], r["Retry-After"]) == \
        (422, "quota_exhausted", "budget_exceeded", "7200")


def test_closed_chat_and_search_without_model(client, world, collection, published, gateway):
    from django.utils import timezone

    Collection.objects.filter(pk=collection.pk).update(chat_closes_at=timezone.now())
    login(client, world.student)
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "convocatorias"}), **API))
    assert found[0]["type"] == "error" and "cerrado" in found[0]["message"]
    r = client.post(api('search'), json.dumps({"query": "convocatorias"}), **API)
    assert r.status_code == 200 and r.json()["results"]


def test_summary_of_a_document_reads_it_whole(client, world, published, gateway):
    login(client, world.student)
    guide, notes = published
    found = events(client.post(api('ask'), json.dumps({"stream": True, "question": "Resume este documento",
                                                           "documents": [notes.pk]}), **API))
    assert any(e["type"] == "delta" for e in found)
    _, _, _, messages = next(c for c in gateway.calls if c[0] == "stream")
    assert "Resume el texto" in messages[0]["content"] and "Hay dos convocatorias" in messages[1]["content"]


def test_chunk_text_for_the_highlight(client, world, published):
    guide, notes = published
    login(client, world.student)
    chunk = notes.current_version.chunks.first()
    assert client.get(api(f"documents/{notes.pk}/chunks/{chunk.pk}")).json()["anchor"] == "convocatorias"
    other_chunk = guide.current_version.chunks.first()
    assert client.get(api(f"documents/{notes.pk}/chunks/{other_chunk.pk}")).status_code == 404


def test_widget_only_for_approved_collections_inside_their_webs(client, world, collection, published):
    assert client.get(at('embed')).status_code == 404
    Collection.objects.filter(pk=collection.pk).update(public_approved=True, embed_origins="https://www.ejemplo.es")
    r = client.get(at('embed'))
    assert r.status_code == 200 and r["Content-Security-Policy"] == "frame-ancestors 'self' https://www.ejemplo.es"
    assert "X-Frame-Options" not in r and own_page(r)["frame"] == "1"
    js = client.get(at('widget.js'))
    assert js.status_code == 200 and at('embed').encode() in js.content


@pytest.mark.in_queve("the pages of the shell of queve, which render the app")
def test_management_pages(client, world, collection, published):
    assert not boot(login(client, world.student), at('manage/'))["viewer"]["manage"]
    login(client, world.lead)
    assert client.get(f"/p/{world.project.slug}/experts/").status_code == 200
    # The pages of the management are the app, at each address (also after a reload).
    for path in ("manage/", "manage/settings", "manage/public", "manage/docs/apuntes/", "manage/docs/apuntes/v/1/review"):
        assert boot(client, at(path))["viewer"]["manage"], path
    # The forms that they had are gone, and so is their JSON: the app uses the public API.
    for path in ("manage/upload", "manage/import", "manage/default", "manage/docs/apuntes/replace",
                 "manage/docs/apuntes/remove", "manage/docs/apuntes/v/1/publish", "manage.json", "documents.json",
                 "ask", "search", "manage/upload.json", "docs/apuntes.json"):
        assert client.post(at(path), {}).status_code == 404, path


def test_public_needs_approval_by_the_administration(client, world, collection, gateway):
    login(client, world.lead)
    data = {"name": "Normativa", "default_visibility": "public", "template": "norms",
            "model": "llm-chat", "accept_terms": True, "allow_download": True, "scope": "personal"}
    create = f"/api/queve/v1/projects/{world.project.slug}/experts"
    # What is personal cannot be public.
    r = client.post(create, json.dumps(data), content_type="application/json")
    assert r.status_code == 400 and "Un experto personal no puede tener documentos públicos" in \
        r.json()["error"]["fields"]["expert"]["scope"][0]
    r = client.post(create, json.dumps({**data, "scope": "project"}), content_type="application/json")
    assert r.status_code == 201
    new = Collection.objects.get(name="Normativa")
    assert new.public_requested and not new.public_approved and new.terms_accepted_at
    refused = client.post(api("public", name="Normativa"), json.dumps({"decision": "approve"}), content_type="application/json")
    assert refused.status_code == 403
    login(client, world.admin)
    # The list of the administration (/admin/experts/, of the shell, with GET admin/experts): it waits, without
    # published documents (P17: it is seen at a glance).
    listed = client.get("/api/queve/v1/admin/experts").json()
    row = next(e for e in listed["pending"] if e["name"] == "Normativa")
    assert row["published"] == 0 and row["public"] == {"wanted": True, "approved": False}
    # Not without published documents: an expert always has them.
    approve = json.dumps({"decision": "approve"})
    assert client.post(api("public", name="Normativa"), approve, content_type="application/json").status_code == 409
    new.refresh_from_db()
    assert not new.public_approved and new.public_requested
    publish_markdown(world.lead, new, "Reglamento", "# Reglamento\n\n## Artículo 1\n\nTexto.\n")
    assert client.post(api("public", name="Normativa"), approve, content_type="application/json").status_code == 200
    new.refresh_from_db()
    assert new.public_approved and not new.public_requested
    assert not client.get("/api/queve/v1/admin/experts").json()["pending"]


def test_the_list_of_the_administration_asks_for_a_credential(client, world, collection):
    """Without a credential, 401, as every route of the session of the administration (a member has no token of
    context without a project either)."""
    refused = client.get("/api/queve/v1/admin/experts")
    assert refused.status_code == 401, refused.content


def test_no_menu_entry_and_metrics(client, world, published):
    login(client, world.student)
    # The assistants are in the page of each project, not in the menu.
    assert b'href="/admin/experts/"' not in client.get("/").content
    metrics = client.get("/internal/documents/metrics").content.decode()
    assert f'documents_published{{collection="{cid()}"}} 2.0' in metrics
