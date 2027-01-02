"""The public API of the experts (documents/api/; docs/design/documents.md, 11): who calls (the key of a
member, a token of management, the session, nothing and another web), «Acceso por API», CORS, the rules of
the web (who reads what, the limits, the errors of the forms) and the questions, in JSON and streamed. Each
response is checked against the OpenAPI (openapi.yaml of this service)."""

import json
from datetime import timedelta

import pytest
from django.core.cache import caches
from django.test import Client
from django.utils import timezone

from documents.models import Collection, Document, DocumentVersion, QuestionLog
from documents.sdk import service

from .conftest import Conformance, add_member, key_of, publish_markdown, run_queue, upload
from .conftest import feature_off, features_on

pytestmark = pytest.mark.django_db
API = "/api/queve/v1/"
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"
CONFORMANCE = Conformance()
WEB = "https://campus.example.org"
# The tests that look at what queve puts around the documents (docs/service-development-guide.md, 8): they run only
# installed; the others, alone, on the double (a key of a member, a token of context, nobody and another web).
TOKENS = "the tokens of management of queve, their reach and their audit"
AUDIT = "the audit of queve"


@pytest.fixture(autouse=True)
def app_on(settings):
    features_on(settings)
    if "stats" in settings.CACHES:            # installed: the counts of queve (the rate of its keys)
        caches["stats"].clear()


def token_of(creator, project=None, scopes=("experts:read", "experts:write"), origin="secretaria", own=True):
    from projects import tokens

    return tokens.create(creator, name="Pruebas", scopes=list(scopes), project=project, origin=origin,
                         own_origin_only=own, expires_at=timezone.now() + timedelta(days=30))[1]


class Api:
    """The API with a key, a token or nothing; each JSON response is checked against the OpenAPI."""

    def __init__(self, client, secret: str = ""):
        self.client, self.secret = client, secret

    def __call__(self, method, path, body=None, *, multipart=None, check=True, **headers):
        extra = {f"HTTP_{k.upper().replace('-', '_')}": v for k, v in headers.items()}
        if self.secret:
            extra["HTTP_AUTHORIZATION"] = f"Bearer {self.secret}"
        if multipart is not None:
            response = self.client.post(API + path, multipart, **extra)
        else:
            response = self.client.generic(method, API + path, json.dumps(body) if body is not None else "",
                                           content_type="application/json", **extra)
        if check and not getattr(response, "streaming", False):
            CONFORMANCE.check(method, API + path, response)
        return response


def code(response):
    return response.json()["error"]["code"]


@pytest.fixture
def published(world, collection, gateway):
    """The expert of the fixture, of the project, with a published document and «Acceso por API»."""
    doc = publish_markdown(world.lead, collection, "Normativa", TEXT)
    Collection.objects.filter(pk=collection.pk).update(api_access=True, terms_accepted_at=timezone.now())
    collection.refresh_from_db()
    return doc


def events(response) -> list[dict]:
    text = b"".join(response.streaming_content).decode()
    return [json.loads(line[5:]) for line in text.split("\n\n") if line.startswith("data:")]


# -- The routes -----------------------------------------------------------------------------------------

@pytest.mark.in_queve("the routes of the portal against its OpenAPI")
def test_the_openapi_has_the_routes_of_the_portal():
    from tests.openapi import check_routes

    check_routes()


# -- A key of a member ----------------------------------------------------------------------------------

def test_a_member_key_reads_searches_and_asks(client, world, collection, published, gateway):
    api = Api(client, key_of(world.student, world.project))
    listed = api("GET", "experts").json()["data"]
    assert [e["id"] for e in listed] == [collection.slug] and listed[0]["manage"] is False
    expert = api("GET", f"experts/{collection.slug}").json()
    assert expert["name"] == "Redes de ordenadores" and expert["api_access"] and "settings" not in expert
    assert expert["url"] == "http://testserver" + collection.get_absolute_url()     # the address it was reached by
    docs = api("GET", f"experts/{collection.slug}/documents").json()["data"]
    assert [d["id"] for d in docs] == [published.pk] and docs[0]["kind"] == "md" and "last" not in docs[0]
    one = api("GET", f"experts/{collection.slug}/documents/{published.pk}").json()
    assert "Convocatorias" in one["html"] and one["outline"][0]["title"] == "Normativa"
    found = api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias por curso"}).json()
    assert found["results"] and found["results"][0]["document_id"] == published.pk
    assert found["results"][0]["url"].startswith("http://testserver/p/")
    chunk = api("GET", f"experts/{collection.slug}/documents/{published.pk}/chunks/{found['results'][0]['chunk']}")
    assert "convocatorias" in chunk.json()["text"]
    answer = api("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"}).json()
    assert answer["found"] and answer["answer"].startswith("Hay dos convocatorias") and answer["sources"]
    assert answer["usage"] == {"input_tokens": 100, "output_tokens": 10}
    payer = [c for c in gateway.calls if c[0] == "stream"][-1][1]
    assert (payer.project, payer.subject) == (world.project.slug, world.student.username)      # their part of the quota, as in the web
    assert set(QuestionLog.objects.values_list("channel", flat=True)) == {"api"}


def test_the_answer_streamed(client, world, collection, published):
    api = Api(client, key_of(world.student, world.project))
    r = api("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?", "stream": True})
    assert r.status_code == 200 and r["Content-Type"].startswith("text/event-stream")
    seen = events(r)
    assert [e["type"] for e in seen][0] == "sources" and seen[-1] == {
        "type": "done", "found": True, "usage": {"input_tokens": 100, "output_tokens": 10}}
    assert seen[0]["sources"][0]["url"].startswith("http://testserver/p/")
    assert "".join(e["text"] for e in seen if e["type"] == "delta").startswith("Hay dos convocatorias")


def test_the_rules_of_the_questions(client, world, collection, published, settings):
    api = Api(client, key_of(world.student, world.project))
    long = api("POST", f"experts/{collection.slug}/ask", {"question": "x" * (settings.DOCUMENTS_MAX_QUESTION + 1)})
    assert (long.status_code, code(long)) == (400, "invalid_question")
    turns = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}] * settings.DOCUMENTS_MAX_TURNS
    assert code(api("POST", f"experts/{collection.slug}/ask", {"question": "¿Y?", "history": turns})) == "invalid_question"
    assert code(api("POST", f"experts/{collection.slug}/ask", {"question": "¿Y?", "extra": 1})) == "invalid_body"
    Collection.objects.filter(pk=collection.pk).update(chat_closes_at=timezone.now() - timedelta(hours=1))
    closed = api("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"})
    assert (closed.status_code, code(closed)) == (409, "chat_closed")
    assert api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias"}).status_code == 200


def test_a_key_reaches_only_its_project(client, world, collection, published, gateway):
    add_member(world.other, world.student)
    other = Api(client, key_of(world.student, world.other))
    for path in (f"experts/{collection.slug}", f"experts/{collection.slug}/documents"):
        assert other("GET", path).status_code == 404
    assert other("POST", f"experts/{collection.slug}/ask", {"question": "¿Hay convocatorias?"}).status_code == 404
    assert other("GET", "experts").json()["data"] == []
    outsider = Api(client, key_of(world.other_student, world.other))
    assert outsider("GET", f"experts/{collection.slug}").status_code == 404


def test_without_api_access_the_programs_get_404(client, world, collection, published):
    Collection.objects.filter(pk=collection.pk).update(api_access=False)
    student = Api(client, key_of(world.student, world.project))
    assert student("GET", f"experts/{collection.slug}").status_code == 404
    assert student("POST", f"experts/{collection.slug}/ask", {"question": "¿Hay convocatorias?"}).status_code == 404
    assert student("GET", "experts").json()["data"] == []
    # Who manages it still manages it (and reads it), but does not ask nor search.
    lead = Api(client, key_of(world.lead, world.project))
    assert lead("GET", f"experts/{collection.slug}").json()["manage"] is True
    assert lead("GET", f"experts/{collection.slug}/documents").status_code == 200
    assert lead("POST", f"experts/{collection.slug}/ask", {"question": "¿Hay convocatorias?"}).status_code == 404
    assert lead("PATCH", f"experts/{collection.slug}", {"api_access": True}).json()["api_access"] is True
    # The app of queve (with the token of context of its page) does not depend on it.
    Collection.objects.filter(pk=collection.pk).update(api_access=False)
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    assert Api(client)("GET", f"experts/{collection.slug}").status_code == 200


@pytest.mark.in_queve("the limit of rate of the keys of queve (projects.tokens)")
def test_bad_keys_and_rate(client, world, collection, published, monkeypatch):
    from projects import tokens

    # The limit counts per minute of the clock: with the machine loaded, the requests could cross a minute and
    # start again from zero. The clock stays still for the whole test.
    from web import rates

    monkeypatch.setattr(rates, "minute", lambda: 1000)
    assert code(Api(client, "sk-nope")("GET", "experts")) == "invalid_api_key"
    api = Api(client, key_of(world.student, world.project))
    for _ in range(tokens.RATE_LIMIT):
        api("GET", "experts", check=False)
    limited = api("GET", "experts")
    assert limited.status_code == 429 and limited["Retry-After"] == "60"


# -- A token of management ------------------------------------------------------------------------------

@pytest.mark.in_queve(TOKENS)
def test_a_token_creates_an_expert_uploads_publishes_and_a_member_asks(client, world, gateway, django_capture_on_commit_callbacks):
    from audit.models import AuditEvent
    from projects import tokens  # noqa: F401
    from projects.models import Project  # noqa: F401

    world.project.origin = "secretaria"
    world.project.save(update_fields=["origin"])
    office = Api(client, token_of(world.admin))
    base = {"name": "Normativa de la escuela", "description": "Las normas", "template": "norms",
            "instructions": "Responde con las normas.", "contact": "la Secretaría"}
    refused = office("POST", f"projects/{world.project.slug}/experts", base)
    assert (refused.status_code, code(refused)) == (400, "invalid_fields")
    assert "accept_terms" in refused.json()["error"]["fields"]["expert"]
    personal = office("POST", f"projects/{world.project.slug}/experts", {**base, "accept_terms": True, "scope": "personal"})
    assert "scope" in personal.json()["error"]["fields"]["expert"]
    checked = office("POST", f"projects/{world.project.slug}/experts?validate=true", {**base, "accept_terms": True})
    assert checked.json() == {"valid": True, "fields": {}} and not Collection.objects.filter(name=base["name"]).exists()
    created = office("POST", f"projects/{world.project.slug}/experts", {**base, "accept_terms": True, "api_access": True})
    assert created.status_code == 201, created.content
    expert = created.json()
    assert created["Location"] == f"/api/queve/v1/experts/{expert['id']}" and expert["manage"]
    assert expert["settings"]["scope"] == "project" and expert["settings"]["api_access"] is True
    collection = Collection.objects.get(slug=expert["id"])
    assert collection.created_by == world.admin.username and collection.terms_accepted_at is not None
    event = AuditEvent.objects.get(action="documents.collection.create", target=collection.slug)
    assert event.actor == world.admin and event.details["via"] == "token"

    with django_capture_on_commit_callbacks(execute=True):
        added = office("POST", f"experts/{collection.slug}/documents",
                       multipart={"file": upload("reglamento.md", TEXT), "title": "Reglamento", "folder": "Normas"})
    assert added.status_code == 201, added.content
    doc = added.json()["data"][0]
    assert doc["title"] == "Reglamento" and doc["folder"] == "Normas" and not doc["published"]
    version = office("GET", f"experts/{collection.slug}/documents/{doc['id']}/versions/1").json()
    assert version["status"] == "review" and "Convocatorias" in version["markdown"]
    published = office("POST", f"experts/{collection.slug}/documents/{doc['id']}/versions/1/publish").json()
    assert published["status"] == "indexing"
    run_queue()
    assert office("GET", f"experts/{collection.slug}/documents/{doc['id']}/versions/1").json()["status"] == "published"

    student = Api(client, key_of(world.student, world.project))
    answer = student("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"})
    assert answer.status_code == 200 and answer.json()["found"]
    # The token searches, but does not ask: nobody would pay.
    assert office("POST", f"experts/{collection.slug}/search", {"query": "convocatorias"}).status_code == 200
    asked = office("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"})
    assert (asked.status_code, code(asked)) == (403, "not_allowed_for_token")


@pytest.mark.in_queve(TOKENS)
def test_the_permissions_and_the_reach_of_the_tokens(client, world, collection, published):
    from audit.models import AuditEvent  # noqa: F401
    from projects import tokens  # noqa: F401
    from projects.models import Project

    reader = Api(client, token_of(world.lead, world.project, scopes=("experts:read",)))
    assert reader("GET", f"experts/{collection.slug}").json()["manage"] is True
    refused = reader("PATCH", f"experts/{collection.slug}", {"name": "Otro"})
    assert (refused.status_code, code(refused)) == (403, "not_allowed_for_token")
    # A token of a project reaches only its project, and not the personal experts.
    personal = Collection.objects.create(project=world.project, name="Mío", created_by=world.lead.username, scope="personal")
    assert reader("GET", f"experts/{personal.slug}").status_code == 404
    other = Collection.objects.create(project=world.other, name="Ajeno", created_by=world.other_lead.username, scope="project")
    assert reader("GET", f"experts/{other.slug}").status_code == 404
    assert reader("GET", f"projects/{world.other.slug}/experts").status_code == 404
    listed = reader("GET", f"projects/{world.project.slug}/experts").json()
    assert [e["id"] for e in listed["data"]] == [collection.slug] and listed["can_create"] is True
    # A token of the administration with its own origin: only the projects of its origin.
    office = Api(client, token_of(world.admin))
    assert office("GET", f"experts/{collection.slug}").status_code == 404
    Project.objects.filter(pk=world.project.pk).update(origin="secretaria")
    assert office("GET", f"experts/{collection.slug}").status_code == 200
    # A closed project: only reading.
    Project.objects.filter(pk=world.project.pk).update(status="closed")
    writer = Api(client, token_of(world.lead, world.project))
    closed = writer("PATCH", f"experts/{collection.slug}", {"name": "Otro"})
    assert (closed.status_code, code(closed)) == (409, "invalid_status")
    assert writer("GET", f"experts/{collection.slug}").status_code == 200


@pytest.mark.in_queve(TOKENS)
def test_settings_default_order_batch_and_delete(client, world, collection, published, gateway):
    from audit.models import AuditEvent
    from projects import tokens  # noqa: F401
    from projects.models import Project  # noqa: F401

    api = Api(client, token_of(world.lead, world.project))
    second = publish_markdown(world.lead, collection, "Guía", "# Guía\n\nTexto de la guía.\n")
    expert = api("GET", f"experts/{collection.slug}?describe=true").json()
    assert {f["name"] for f in expert["form"]} >= {"name", "api_access", "embed_origins"}
    bad = api("PATCH", f"experts/{collection.slug}", {"chat_opens_at": "2026-12-01T10:00",
                                                       "chat_closes_at": "2026-11-01T10:00"})
    assert code(bad) == "invalid_fields" and "chat_closes_at" in bad.json()["error"]["fields"]["expert"]
    assert api("PATCH", f"experts/{collection.slug}?validate=true", {"name": ""}).json()["valid"] is False
    changed = api("PATCH", f"experts/{collection.slug}", {"name": "Redes II", "allow_download": False}).json()
    assert changed["name"] == "Redes II" and changed["settings"]["allow_download"] is False
    assert changed["settings"]["contact"] == "el profesor"            # what is not sent stays
    unknown = api("PATCH", f"experts/{collection.slug}", {"colour": "red"})
    assert code(unknown) == "invalid_body"
    assert api("PUT", f"projects/{world.project.slug}/experts/default", {"expert": collection.slug}).json() == {
        "expert": collection.slug}
    assert Collection.default_of(world.project) == collection
    assert api("PUT", f"projects/{world.project.slug}/experts/default", {"expert": None}).json() == {"expert": None}
    ordered = api("PUT", f"experts/{collection.slug}/documents/order", {"documents": [second.pk, published.pk]})
    assert [d["id"] for d in ordered.json()["data"]] == [second.pk, published.pk]
    moved = api("POST", f"experts/{collection.slug}/documents/batch",
                {"action": "folder", "documents": [second.pk], "folder": "Guías"}).json()
    assert moved["results"] == [{"id": second.pk, "ok": True}]
    assert Document.objects.get(pk=second.pk).folder == "Guías"
    assert code(api("POST", f"experts/{collection.slug}/documents/batch", {"action": "x", "documents": []})) == "invalid_body"
    patched = api("PATCH", f"experts/{collection.slug}/documents/{second.pk}", {"title": "Guía docente"}).json()
    assert patched["title"] == "Guía docente" and patched["settings"]["title"] == "Guía docente"
    assert api("DELETE", f"experts/{collection.slug}/documents/{second.pk}").status_code == 204
    assert not Document.objects.filter(pk=second.pk).exists()
    unconfirmed = api("DELETE", f"experts/{collection.slug}")
    assert code(unconfirmed) == "confirmation_required" and Collection.objects.filter(pk=collection.pk).exists()
    assert api("DELETE", f"experts/{collection.slug}", **{"Queve-Confirm": collection.slug}).status_code == 204
    assert not Collection.objects.filter(pk=collection.pk).exists()
    assert AuditEvent.objects.filter(action="documents.collection.delete", target=collection.slug).exists()


def test_the_review_of_a_version(client, world, collection, published):
    api = Api(client, key_of(world.lead, world.project))
    path = f"experts/{collection.slug}/documents/{published.pk}/versions/1"
    preview = api("POST", path + "/preview", {"markdown": "# Otro título\n\nTexto."}).json()
    assert "<h1" in preview["html"] and preview["outline"][0]["title"] == "Otro título"
    corrected = api("PATCH", path, {"markdown": TEXT + "\nAñadido.\n"}).json()
    assert corrected["corrected"] and "Añadido." in corrected["markdown"]
    assert api("GET", path.replace("/1", "/9")).status_code == 404


def test_the_limits_of_the_web(client, world, collection, published, settings):
    api = Api(client, key_of(world.lead, world.project))
    big = api("POST", f"experts/{collection.slug}/documents", multipart={"file": upload("x.exe", "x")})
    assert (big.status_code, code(big)) == (400, "unsupported_format")
    world.project.storage_mb = 0
    world.project.save()
    service.connection.cache.clear()        # what queve says of the project, as the event of its change would
    full = api("POST", f"experts/{collection.slug}/documents", multipart={"file": upload("a.md", TEXT)})
    assert (full.status_code, code(full)) == (409, "limit_reached")
    # A member who creates their own experts: as many as DOCUMENTS_MEMBER_MAX_EXPERTS.
    world.project.member_creation_allowed = world.project.member_creation_offered = ["experts"]
    world.project.save()
    settings.DOCUMENTS_MEMBER_MAX_EXPERTS = 1
    student = Api(client, key_of(world.student, world.project))
    new = {"name": "Mis apuntes", "accept_terms": True}
    first = student("POST", f"projects/{world.project.slug}/experts", new)
    assert first.status_code == 201, first.content
    assert first.json()["personal"] is True and "scope" not in first.json()["settings"]
    again = student("POST", f"projects/{world.project.slug}/experts", new)
    assert (again.status_code, code(again)) == (409, "limit_reached")


# -- Nothing, the session and another web ---------------------------------------------------------------

def make_public(collection, origins=WEB):
    Collection.objects.filter(pk=collection.pk).update(default_visibility="public", public_approved=True,
                                                       embed_origins=origins)


def test_nobody_reads_only_what_is_public(client, world, collection, published):
    api = Api(client)
    assert api("GET", "experts").json()["data"] == []                   # no public directory
    assert api("GET", f"experts/{collection.slug}").status_code == 404
    make_public(collection)
    assert api("GET", f"experts/{collection.slug}").status_code == 200
    assert api("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"}).status_code == 200
    assert api("GET", f"projects/{world.project.slug}/experts").status_code == 404


@pytest.mark.in_queve("the session of the portal and the app of queve (tests/app_client.py)")
def test_the_session_of_the_portal_alone_is_nobody(world, collection, published):
    """The app of queve calls with the token of context of its page (frontend/src/app/page.ts): the session, with or
    without the CSRF token, is nobody (callers.identify), so a form of another web gets nothing from it."""
    from tests.app_client import AppClient

    client = Client(enforce_csrf_checks=True)
    client.force_login(world.lead, backend="accounts.auth.KeycloakBackend")
    client.cookies["portal_csrftoken"] = "x" * 32      # a valid token of Django, as a page of the portal would set
    csrf = {"X-CSRFToken": "x" * 32, "X-Requested-With": "documents"}
    api = Api(client)
    assert api("GET", f"experts/{collection.slug}").status_code == 404
    assert api("PATCH", f"experts/{collection.slug}", {"name": "Otro"}, **csrf).status_code == 404
    assert api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias"}, **csrf).status_code == 404
    assert api("GET", f"projects/{world.project.slug}/experts").status_code == 404
    assert api("GET", "experts").json()["data"] == []
    # What is public, as anybody uses it: it is found, but not managed.
    make_public(collection)
    assert api("GET", f"experts/{collection.slug}").json()["manage"] is False
    refused = api("PATCH", f"experts/{collection.slug}", {"name": "Otro"}, **csrf)
    assert (refused.status_code, code(refused)) == (403, "forbidden")
    # The app, with its token and without the token of Django.
    app = Api(AppClient(enforce_csrf_checks=True))
    app.client.force_login(world.lead, backend="accounts.auth.KeycloakBackend")
    changed = app("PATCH", f"experts/{collection.slug}", {"name": "Redes II"})
    assert changed.status_code == 200 and changed.json()["name"] == "Redes II"


def test_cors_only_for_the_webs_of_the_expert(client, world, collection, published):
    api = Api(client)
    path = f"experts/{collection.slug}/ask"
    assert client.options(API + path, HTTP_ORIGIN=WEB).status_code == 404
    make_public(collection)
    preflight = client.options(API + path, HTTP_ORIGIN=WEB, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
    assert preflight.status_code == 204 and preflight["Access-Control-Allow-Origin"] == WEB
    assert "Access-Control-Allow-Credentials" not in preflight and "Authorization" not in preflight[
        "Access-Control-Allow-Headers"]
    answered = api("POST", path, {"question": "¿Cuántas convocatorias hay?"}, Origin=WEB)
    assert answered.status_code == 200 and answered["Access-Control-Allow-Origin"] == WEB
    assert api("POST", path, {"question": "¿Hay?"}, Origin="https://evil.example").status_code == 404
    # A person never goes with another web: only what is public.
    client.force_login(world.lead, backend="accounts.auth.KeycloakBackend")
    assert api("PATCH", f"experts/{collection.slug}", {"name": "Otro"}, Origin=WEB).status_code == 403
    Collection.objects.filter(pk=collection.pk).update(api_access=False)
    assert api("POST", path, {"question": "¿Hay?"}, Origin=WEB).status_code == 404


def test_anonymous_visitors_keep_their_limits(client, world, collection, published, settings):
    make_public(collection)
    settings.DOCUMENTS_VISITOR_SEARCH_PER_MINUTE = 1
    api = Api(client)
    assert api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias"}).status_code == 200
    limited = api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias"})
    assert (limited.status_code, code(limited)) == (429, "rate_limited")


def test_several_experts_at_once(client, world, collection, published, gateway):
    other = Collection.objects.create(project=world.project, name="Guías", created_by=world.lead.username, scope="project",
                                      api_access=True)
    publish_markdown(world.lead, other, "Guía", "# Guía\n\nLas convocatorias se piden en la secretaría.\n")
    api = Api(client, key_of(world.student, world.project))
    assert api("GET", f"experts/{collection.slug}").json()["other_experts"] == 1
    found = api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias", "experts": "all"}).json()
    assert {r["collection"] for r in found["results"]} == {collection.slug, other.slug}
    asked = api("POST", f"experts/{collection.slug}/ask", {"question": "¿Convocatorias?", "experts": [other.slug]})
    assert asked.status_code == 200
    missing = api("POST", f"experts/{collection.slug}/ask", {"question": "¿Convocatorias?", "experts": ["nope"]})
    assert code(missing) == "not_found"


def test_the_feature_off(client, world, collection, published, settings):
    feature_off(settings, "documents")
    off = Api(client, key_of(world.student, world.project))("GET", "experts")
    assert (off.status_code, code(off)) == (404, "feature_disabled")


def test_the_versions_and_the_files(client, world, collection, published, django_capture_on_commit_callbacks):
    api = Api(client, key_of(world.lead, world.project))
    with django_capture_on_commit_callbacks(execute=True):
        added = api("POST", f"experts/{collection.slug}/documents/{published.pk}/versions",
                    multipart={"file": upload("v2.md", TEXT + "\nNueva.\n")})
    assert added.status_code == 201, added.content
    assert added.json()["number"] == 2 and added.json()["status"] == "converting"     # deferred, as in the web
    assert api("GET", f"experts/{collection.slug}/documents/{published.pk}/versions/2").json()["status"] == "review"
    assert DocumentVersion.objects.filter(document=published).count() == 2
    student = Api(client, key_of(world.student, world.project))
    original = student("GET", f"experts/{collection.slug}/documents/{published.pk}/original")
    assert original.status_code == 200
    assert student("GET", f"experts/{collection.slug}/documents/{published.pk}/pdf").status_code == 404
    Collection.objects.filter(pk=collection.pk).update(allow_download=False)
    assert student("GET", f"experts/{collection.slug}/documents/{published.pk}/original").status_code == 404


def test_the_embedded_app_with_an_account(client, world, collection, published):
    """?widget=1, inside another web: nobody until the person enters in the frame (/frame-login, of the portal), then
    the person, with the token of context that it hands the frame."""
    from django.test import Client

    Collection.objects.filter(pk=collection.pk).update(embed_members=True, public_approved=True,
                                                       embed_origins=WEB)
    assert Api(Client())("GET", f"experts/{collection.slug}?widget=1").status_code == 404     # restricted, nobody
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    api = Api(client)
    docs = api("GET", f"experts/{collection.slug}/documents?widget=1").json()["data"]
    assert [d["id"] for d in docs] == [published.pk]
    asked = api("POST", f"experts/{collection.slug}/ask?widget=1", {"question": "¿Cuántas convocatorias hay?"})
    assert asked.status_code == 200
    several = api("POST", f"experts/{collection.slug}/ask?widget=1", {"question": "¿Hay?", "experts": "all"})
    assert several.status_code == 404                                                    # not inside another web
    assert QuestionLog.objects.filter(channel="widget").count() == 1


@pytest.mark.in_queve(AUDIT)
def test_a_member_key_manages_what_its_person_manages(client, world, collection, published):
    from audit.models import AuditEvent

    lead = Api(client, key_of(world.lead, world.project))
    changed = lead("PATCH", f"experts/{collection.slug}", {"description": "Por la API"})
    assert changed.status_code == 200 and changed.json()["description"] == "Por la API"
    event = AuditEvent.objects.get(action="documents.collection.update", target=collection.slug)
    assert event.actor == world.lead and event.details["via"] == "api-key"
    student = Api(client, key_of(world.student, world.project))
    refused = student("PATCH", f"experts/{collection.slug}", {"description": "No"})
    assert (refused.status_code, code(refused)) == (403, "forbidden")
    listed = student("GET", f"projects/{world.project.slug}/experts").json()
    assert [(e["id"], e["manage"]) for e in listed["data"]] == [(collection.slug, False)] and not listed["can_create"]


def test_who_only_uses_an_expert_is_not_told_how_many_drafts_it_has(client, world, collection, published):
    Document.objects.create(collection=collection, slug="borrador", title="Borrador")
    for person, count in ((world.lead, 2), (world.student, 1)):
        listed = Api(client, key_of(person, world.project))("GET", f"projects/{world.project.slug}/experts").json()["data"]
        assert [e["documents"] for e in listed] == [count]


# -- What the app needs too (delivery 2) -----------------------------------------------------------------

@pytest.mark.in_queve(TOKENS)
def test_the_administration_approves_what_is_public(client, world, collection, published):
    from audit.models import AuditEvent
    from projects import tokens
    from projects.models import Project  # noqa: F401

    Collection.objects.filter(pk=collection.pk).update(default_visibility="public", public_requested=True)
    student = Api(client, key_of(world.student, world.project))
    refused = student("POST", f"experts/{collection.slug}/public", {"decision": "approve"})
    assert (refused.status_code, code(refused)) == (403, "forbidden")
    writer = Api(client, token_of(world.admin, origin="secretaria", own=False))
    assert code(writer("POST", f"experts/{collection.slug}/public", {"decision": "approve"})) == "not_allowed_for_token"
    approver = Api(client, token_of(world.admin, scopes=("experts:read", "experts:approve"), own=False))
    approved = approver("POST", f"experts/{collection.slug}/public", {"decision": "approve"})
    assert approved.status_code == 200 and approved.json()["public"] == {"requested": False, "approved": True, "embed": None,
                                                                         "wanted": True}
    assert AuditEvent.objects.get(action="documents.public.approve", target=collection.slug).details["via"] == "token"
    assert code(approver("POST", f"experts/{collection.slug}/public", {"decision": "maybe"})) == "invalid_body"
    # With the session of the administration (the app), and back.
    client.force_login(world.admin, backend="accounts.auth.KeycloakBackend")
    taken = Api(client)("POST", f"experts/{collection.slug}/public", {"decision": "reject"})
    assert taken.status_code == 200 and taken.json()["public"]["approved"] is False
    # Without published documents, or personal, nothing to approve.
    empty = Collection.objects.create(project=world.project, name="Vacío", created_by=world.lead.username, scope="project")
    assert code(Api(client)("POST", f"experts/{empty.slug}/public", {"decision": "approve"})) == "invalid_status"
    with pytest.raises(tokens.TokenError):
        tokens.create(world.lead, name="x", scopes=["experts:approve"], project=world.project,
                      expires_at=timezone.now() + timedelta(days=1))     # never in a token of a project


def test_the_experts_of_the_project_with_their_documents(client, world, collection, published, gateway):
    other = Collection.objects.create(project=world.project, name="Guías", created_by=world.lead.username, scope="project",
                                      api_access=True)
    guide = publish_markdown(world.lead, other, "Guía", "# Guía\n\nTexto.\n")
    api = Api(client, key_of(world.student, world.project))
    tree = api("GET", f"experts/{collection.slug}/documents?experts=all").json()["experts"]
    assert [(e["id"], [d["id"] for d in e["documents"]]) for e in tree] == [
        (collection.slug, [published.pk]), (other.slug, [guide.pk])]
    assert api("GET", f"experts/{collection.slug}/documents").json().get("experts") is None


def test_the_files_of_a_version_and_its_review(client, world, collection, published):
    api = Api(client, key_of(world.lead, world.project))
    review = api("GET", f"experts/{collection.slug}/documents/{published.pk}/versions/1").json()
    assert review["document"]["slug"] == published.slug and review["expert"]["id"] == collection.slug
    assert review["original"].endswith("/versions/1/original") and review["pdf"] is None
    original = api("GET", f"experts/{collection.slug}/documents/{published.pk}/versions/1/original")
    assert original.status_code == 200 and b"Convocatorias" in b"".join(original.streaming_content)
    assert api("GET", f"experts/{collection.slug}/documents/{published.pk}/versions/1/pdf").status_code == 404
    student = Api(client, key_of(world.student, world.project))
    assert student("GET", f"experts/{collection.slug}/documents/{published.pk}/versions/1/original").status_code == 403


def test_what_the_page_of_a_new_expert_needs(client, world, collection, settings):
    lead = Api(client, key_of(world.lead, world.project)).__call__
    owner = lead("GET", f"projects/{world.project.slug}/experts?describe=true").json()
    assert owner["member"] is False and owner["project"]["used_mb"] == 0 and owner["project"]["member_limit_mb"] is None
    assert owner["can_create"] and {f["name"] for f in owner["form"]} >= {"name", "scope", "accept_terms"}
    world.project.member_creation_allowed = world.project.member_creation_offered = ["experts"]
    world.project.save()
    member = Api(client, key_of(world.student, world.project))("GET", f"projects/{world.project.slug}/experts").json()
    assert member["member"] and member["members_create"]
    assert member["project"]["member_limit_mb"] == getattr(settings, "MEMBER_STORAGE_MB", 100)
    assert member["project"]["used_mb"] is None


@pytest.mark.in_queve(TOKENS)
def test_the_list_of_the_administration_only_with_its_session(client, world, collection, published, settings):
    from audit.models import AuditEvent  # noqa: F401
    from projects import tokens  # noqa: F401
    from projects.models import Project  # noqa: F401

    """GET admin/experts (the page «Expertos» of the administration, of the shell): with the session of the
    administration only, as its rows carry the e-mails of the people; and 404 without the experts."""
    Collection.objects.filter(pk=collection.pk).update(default_visibility="public", public_requested=True)
    personal = Collection.objects.create(project=world.project, name="Mis notas", created_by=world.lead.username, scope="personal")
    token = Api(client, token_of(world.admin, scopes=("experts:read",), own=False))
    assert token("GET", "admin/experts").status_code == 403
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    assert Api(client)("GET", "admin/experts").status_code in (401, 403)   # no token of context of no project
    client.force_login(world.admin, backend="accounts.auth.KeycloakBackend")
    listed = Api(client)("GET", "admin/experts").json()
    rows = {e["id"]: e for e in listed["data"]}
    assert rows[personal.slug]["author"] == world.lead.email and rows[personal.slug]["personal"]
    assert rows[collection.slug]["published"] == 1 and rows[collection.slug]["public"] == {"wanted": True, "approved": False}
    assert [e["id"] for e in listed["pending"]] == [collection.slug]
    first = Api(client)("GET", "admin/experts?limit=1").json()
    assert len(first["data"]) == 1 and first["has_more"]
    assert Api(client)("GET", f"admin/experts?cursor={first['next_cursor']}").json()["data"][0]["id"] != first["data"][0]["id"]
    features_on(settings, "documents")
    assert code(Api(client)("GET", "admin/experts")) == "feature_disabled"
