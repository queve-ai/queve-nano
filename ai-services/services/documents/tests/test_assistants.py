"""Experts (assistants in the code): who creates them and who uses them (personal, of the project,
public), their own instructions, experts without documents, the chat of a project with its assistants only, the
public use at the expense of the project, and the room for the documents of a project."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from documents import ingest, storage
from documents.access import Identity, can_manage, can_use, readable_documents, usable_collections, visible_collection
from documents.models import Collection
from projects import quota, usage
from projects.models import Membership

from .conftest import acting, api, at, boot, boot_answer, cid, experts_api, make_user, page_data, publish_markdown, upload
from tests.conftest import service_cards

pytestmark = pytest.mark.django_db
BACKEND = "accounts.auth.KeycloakBackend"
D = Decimal
TEXT = "# Apuntes\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"
API = {"HTTP_X_REQUESTED_WITH": "documents", "content_type": "application/json"}
FORM = {"default_visibility": "restricted", "template": "study", "model": "llm-chat", "accept_terms": True,
        "allow_download": True}


def login(client, user):
    client.force_login(user, backend=BACKEND)
    return client


def post(client, url, data):
    return client.post(url, json.dumps(data), content_type="application/json")




def events(response) -> list[dict]:
    body = b"".join(response.streaming_content).decode()
    return [json.loads(line[5:]) for line in body.split("\n\n") if line.startswith("data:")]


@pytest.fixture
def second_owner(world):
    user = make_user("codocente@example.org")
    Membership.objects.create(project=world.project, user=user, email=user.email, role=Membership.Role.OWNER,
                              status=Membership.Status.ACTIVE)
    return user


@pytest.fixture
def personal(world, gateway):
    """A personal assistant of the owner, with a document."""
    c = Collection.objects.create(project=world.project, name="Mis notas", created_by=world.lead.username)
    publish_markdown(world.lead, c, "Borrador del examen", TEXT)
    return c


def test_only_the_owners_of_a_project_create_assistants_and_they_start_as_personal(client, world):
    url = reverse("documents_collection_new", args=[world.project.slug])
    create = experts_api(world.project)
    login(client, world.student)
    # A member that is not an owner: none, not even personal (its page is the same for everybody; its bootstrap, not).
    assert boot_answer(client, url).status_code == 403
    assert post(client, create, {**FORM, "name": "Mío", "scope": "personal"}).status_code == 403
    assert not page_data(world.student, world.project)["canCreate"]
    assert client.get(reverse("documents_index")).status_code == 403     # the list of all of them is the administration's
    login(client, world.lead)
    data = client.get(create + "?describe=true").json()
    assert data["can_create"] and next(f for f in data["form"] if f["name"] == "scope")["value"] == "personal"
    r = post(client, create, {**FORM, "name": "Tutor de redes", "scope": "personal",
                              "instructions": "Explica con ejemplos de redes domésticas."})
    assert r.status_code == 201
    c = Collection.objects.get(name="Tutor de redes")
    assert (c.scope, c.created_by, c.project_id) == ("personal", world.lead.username, world.project.slug) and not c.public_requested


def test_a_personal_assistant_is_only_of_its_author(client, world, personal, second_owner):
    def reads(user):
        return set(readable_documents(Identity(user)).values_list("slug", flat=True))

    assert reads(world.lead) == {"borrador-del-examen"}
    for other in (world.student, second_owner, world.other_lead, world.outsider, None):
        assert reads(other) == set()
        assert visible_collection(Identity(other), cid('Mis notas')) is None
    assert can_manage(world.lead, personal) and not can_manage(second_owner, personal)
    assert can_manage(world.admin, personal)                  # the administration manages everything
    assert list(usable_collections(Identity(world.lead))) == [personal]
    assert list(usable_collections(Identity(world.student))) == []
    # Its pages: "not found" for everybody else, without revealing that it exists.
    login(client, world.student)
    assert boot_answer(client, at('', name='Mis notas')).status_code == 404
    login(client, second_owner)
    assert boot_answer(client, at('', name='Mis notas')).status_code == 404
    data = page_data(second_owner, world.project)
    assert "Mis notas" not in {c["name"] for c in data["usable"] + data["managed"]}
    assert "Mis notas" not in {e["name"] for e in client.get(experts_api(world.project)).json()["data"]}
    login(client, world.lead)
    data = page_data(world.lead, world.project)
    assert next(c for c in data["managed"] if c["name"] == "Mis notas")["personal"]
    assert client.get(at('', name='Mis notas')).status_code == 200
    # It can never be public: neither the assistant nor one of its documents.
    forms = client.get(api("documents?describe=true", name="Mis notas")).json()["forms"]
    visibility = next(f for f in forms["upload"] if f["name"] == "visibility")
    assert "public" not in {c[0] for c in visibility["choices"]}
    personal.public_approved = True
    personal.default_visibility = "public"
    personal.save()
    assert reads(None) == set() and not can_use(Identity(None), personal)


def test_the_author_publishes_it_for_the_project(client, world, personal):
    login(client, world.lead)
    values = {f["name"]: f["value"] for f in client.get(api(name="Mis notas") + "?describe=true").json()["form"]}
    changed = client.patch(api(name="Mis notas"), json.dumps({**values, **FORM, "scope": "project"}), content_type="application/json")
    assert changed.status_code == 200
    personal.refresh_from_db()
    assert personal.scope == "project"
    assert visible_collection(Identity(world.student), cid('Mis notas')) == personal
    assert visible_collection(Identity(world.other_student), cid('Mis notas')) is None      # another project
    login(client, world.student)
    assert client.get(at('docs/borrador-del-examen', name='Mis notas')).status_code == 200
    # An owner who stops being one keeps using their personal assistants, but no longer manages them.
    personal.scope = "personal"
    personal.save()
    Membership.objects.filter(project=world.project, user=world.lead).update(role=Membership.Role.MEMBER)
    assert can_use(Identity(world.lead), personal) and not can_manage(world.lead, personal)


def test_own_instructions_and_an_expert_without_documents(client, world, collection, gateway):
    """An expert always answers from its documents: without a published one, the members do not
    see it and nobody can ask it; who manages it opens it, to add them (docs/design/documents.md)."""
    from documents import service

    collection.instructions = "Trata de usted y propón un ejercicio al final."
    collection.save()
    login(client, world.student)
    assert boot_answer(client, at()).status_code == 404  # a member does not see it without documents
    assert client.post(api('ask'), json.dumps({"question": "¿Qué es una subred?"}), **API).status_code == 404
    assert not page_data(world.student, world.project)["usable"]
    login(client, world.lead)
    assert boot_answer(client, at()).status_code == 200  # its owner opens it, to add its documents
    assert not boot(client, at())["assistant"]["hasDocuments"]
    found = events(client.post(api('ask'), json.dumps({"question": "¿Qué es una subred?", "stream": True}), **API))
    assert found[0]["type"] == "error" and "no tiene documentos publicados" in found[0]["message"]
    assert not gateway.calls
    # With documents, its instructions go after the rules of its template.
    publish_markdown(world.lead, collection, "Apuntes", TEXT)
    login(client, world.student)
    gateway.calls.clear()
    found = events(client.post(api('ask'), json.dumps({"question": "¿Cuántas convocatorias hay?", "stream": True}), **API))
    assert found[0]["type"] == "sources"
    system = next(c for c in gateway.calls if c[0] == "stream")[3][0]["content"]
    assert "Responde solo con lo que digan los documentos" in system
    assert system.endswith("Instrucciones de quien ha creado este experto:\nTrata de usted y propón un ejercicio al final.")
    assert boot(client, at())["assistant"]["hasDocuments"]
    assert service.instructions(collection).startswith("Eres «Redes de ordenadores», un experto")


def test_the_public_use_counts_in_the_quota_of_the_project_with_a_cap_of_its_own(world, collection, ledger, settings):
    project = world.project
    project.quota_week, project.renews_weekday, project.renews_time = D("10"), 0, timezone.now().time().replace(hour=0)
    project.gateway_team_id = "team-asig"
    project.save()
    now = quota.week_start(project) + timedelta(days=1)
    public = usage.resolve(ledger.CHAT_KEY, quota.public_end_user(project), "llm-chat")
    assert public.public == project and public.membership is None and public.from_chat
    assert (public.project, public.person, public.priority) == (project.slug, "", "medium")
    assert usage.check(public, now).allow
    assert quota.public_cap(project) == D("2")                 # the fifth part of the quota of the project
    ledger.add("1.5", chat_user=quota.public_end_user(project), at=now)
    assert usage.check(public, now).allow
    assert quota.spent(project, None, quota.week_start(project, now)) == D("1.5")    # it is spend of the project
    ledger.add("0.6", chat_user=quota.public_end_user(project), at=now)
    denied = usage.check(public, now)
    assert not denied.allow and denied.status == 422 and denied.type == "budget_exceeded" and "uso público" in denied.message
    # The members go on: the visitors only took their part.
    m = Membership.objects.get(project=project, user=world.student)
    assert quota.check_interactive(m, now).allow
    # And when the project runs out, the public use stops too.
    ledger.clear()
    ledger.add("10", key="some-key", team="team-asig", at=now)
    assert "ha agotado su cuota semanal" in usage.check(public, now).message
    # A project without a quota: a fixed figure per week.
    ledger.clear()
    project.quota_week = None
    project.save()
    settings.PUBLIC_USE_MAX = D("3")
    public = usage.resolve(ledger.CHAT_KEY, quota.public_end_user(project), "llm-chat")
    assert quota.public_cap(project) == D("3") and usage.check(public, now).allow
    ledger.add("3", chat_user=quota.public_end_user(project), at=now)
    assert not usage.check(public, now).allow
    # What the pages ask is the service of the assistants, not the chat: a project can offer one without the other.
    project.services_offered = ["chat"]
    project.save()
    for end_user in (quota.public_end_user(project), quota.portal_end_user(project, world.student)):
        refused = usage.resolve(ledger.CHAT_KEY, end_user, "llm-chat")
        assert "no ofrece a sus miembros el servicio «expertos»" in refused.deny
    project.services_offered = ["experts"]
    project.save()
    assert not usage.resolve(ledger.CHAT_KEY, quota.portal_end_user(project, world.student), "llm-chat").deny
    assert usage.resolve(ledger.CHAT_KEY, "pub:999999", "llm-chat") is None
    assert usage.resolve(ledger.CHAT_KEY, "pub:x", "llm-chat") is None


def test_the_documents_of_a_project_have_a_room_in_megabytes(client, world, collection, personal, settings):
    project = world.project
    used = storage.project_bytes(project)
    assert used > 0                                           # the personal assistant counts too
    project.storage_mb = 1
    project.save()
    collection.refresh_from_db()                              # its project, read again
    with acting(world.lead, project):                         # the room of the project, as the person sees it
        ingest.create_document(world.lead, collection, upload("a.md", "x" * 1000))
        with pytest.raises(ingest.IngestError, match="superarían su espacio, de 1 MB"):
            ingest.create_document(world.lead, collection, upload("b.md", "x" * (1024 * 1024)))
    project.storage_mb = None                                 # no limit
    project.save()
    collection.refresh_from_db()
    ingest.create_document(world.lead, collection, upload("b.md", "x" * (1024 * 1024)))
    login(client, world.lead)
    project.storage_mb = 2048
    project.save()
    assert page_data(world.lead, project)["project"]["limit"] == 2048
    assert client.get(experts_api(project)).json()["project"]["limit_mb"] == 2048


def test_the_assistants_of_a_project_in_its_page(client, world, collection, personal):
    url = reverse("documents_project", args=[world.project.slug])
    publish_markdown(world.lead, collection, "Apuntes", TEXT)
    login(client, world.student)
    page = client.get(url)
    data = page_data(world.student, world.project)
    # A member: the assistants of the project they can use, not the personal ones of an owner.
    assert [c["name"] for c in data["usable"]] == [collection.name] and not data["canCreate"] and not data["managed"]
    # The page is of the shell, under the tab of the project, with a card for each one that opens it (its component,
    # frontend/src/lists/, with the list of the API).
    html = page.content.decode()
    assert page.status_code == 200 and 'id="queve-app"' in html and 'id="assistant-boot"' not in html
    assert "Mis notas" not in {c["name"] for c in data["usable"]}
    # Whoever manages it also sees those they manage, and creates new ones.
    data = page_data(world.lead, world.project)
    assert data["manage"] and data["canCreate"] and "Mis notas" in {c["name"] for c in data["managed"]}
    login(client, world.student)
    assert list(service_cards(client, world.project.slug).values()).count(url) == 1      # its card
    login(client, world.outsider)
    assert client.get(url).status_code == 404
    # Without the service, its list says so (its component shows it); the owners keep managing what there is.
    world.project.services_offered = ["chat"]
    world.project.save()
    login(client, world.lead)
    assert client.get(url).status_code == 200 and not client.get(experts_api(world.project)).json()["project"]["offered"]
    # The administration has the list of every assistant.
    login(client, world.admin)
    assert client.get(reverse("documents_index")).status_code == 200
    index = {e["name"] for e in client.get("/api/queve/v1/admin/experts").json()["data"]}
    assert collection.name in index and "Mis notas" in index
