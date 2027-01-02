"""The kinds of collection (docs/design/documents.md, 2.5): the experts; «Mis documentos», only of its person and
not indexed; and the notebooks, only of their author (docs/design/notebooks.md). The addresses and the API of a kind never
serve another; the same routes of the API for any collection, under collections/ (11.1); and the bootstrap with the
kind."""

import json

import pytest
from django.utils import timezone

from documents import access, app, served
from documents.access import RULES, Identity, Kind
from documents.models import Collection
from documents.views_manage import LimitReached, require_creation
from .conftest import Conformance

from .conftest import boot, boot_answer, publish_markdown
from .conftest import feature_off, features_on

pytestmark = pytest.mark.django_db
API = "/api/queve/v1/"
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"
CONFORMANCE = Conformance()
BACKEND = "accounts.auth.KeycloakBackend"


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


@pytest.fixture
def published(world, collection, gateway):
    """The expert of the fixture, with a published document and its conditions accepted."""
    doc = publish_markdown(world.lead, collection, "Normativa", TEXT)
    Collection.objects.filter(pk=collection.pk).update(terms_accepted_at=timezone.now())
    collection.refresh_from_db()
    return doc


def add_mine(user, collection, title: str):
    """A document in «Mis documentos»: published when its conversion ends, without fragments."""
    from documents import ingest

    from .conftest import upload

    doc = ingest.create_document(user, collection, upload(f"{title}.md", TEXT), title=title)
    ingest.start_conversion(user, doc.versions.get().pk)
    doc.refresh_from_db()
    return doc


@pytest.fixture
def others(world, gateway):
    """A personal notebook of the owner, with a published document and everything that would make an expert public
    (only its author uses it all the same), and «Mis documentos» of the student, with a document."""
    notebook = Collection.objects.create(project=world.project, kind=Kind.NOTEBOOK, name="Cuaderno",
                                         created_by=world.lead.username, scope="personal", public_approved=True,
                                         default_visibility="public", api_access=True,
                                         terms_accepted_at=timezone.now())
    publish_markdown(world.lead, notebook, "Tema", TEXT)
    mine = access.my_documents(world.student, world.project)
    add_mine(world.student, mine, "Artículo")
    return notebook, mine


def login(client, user):
    client.force_login(user, backend=BACKEND)
    return client


def call(client, method, path, body=None):
    response = client.generic(method, API + path, json.dumps(body) if body is not None else "",
                              content_type="application/json", HTTP_X_REQUESTED_WITH="documents")
    if not getattr(response, "streaming", False):
        CONFORMANCE.check(method, API + path, response)
    return response


# -- The rules ----------------------------------------------------------------------------------------------

def test_the_rules_of_each_kind():
    """The table of docs/design/documents.md, 2.5."""
    expert, notebook, mine = RULES[Kind.EXPERT], RULES[Kind.NOTEBOOK], RULES[Kind.MY_DOCUMENTS]
    assert expert.available and expert.service == "experts" and not expert.private and expert.shared
    assert expert.public and expert.project_experts and not expert.auto_publish and expert.indexed and expert.chat
    assert notebook.available and notebook.feature == "notebooks" and notebook.service == "notebooks"
    assert notebook.private and notebook.shared and not notebook.public and not notebook.project_experts and notebook.auto_publish
    assert notebook.indexed and notebook.chat
    assert mine.available and mine.feature == "document_processor" and mine.service is None and mine.private and not mine.shared
    assert not mine.public and not mine.project_experts and mine.auto_publish and not mine.indexed and not mine.chat
    assert set(RULES) == set(Kind.values)
    assert access.kinds() == [Kind.EXPERT, Kind.NOTEBOOK, Kind.MY_DOCUMENTS, Kind.TEAM_DOCUMENTS]
    assert access.kinds(project_experts=True) == [Kind.EXPERT]
    assert access.kinds(public=True) == [Kind.EXPERT] and access.kinds(chat=False) == [Kind.MY_DOCUMENTS, Kind.TEAM_DOCUMENTS]


def test_my_documents_need_the_processor(settings):
    feature_off(settings, "document_processor")
    assert not RULES[Kind.MY_DOCUMENTS].available and access.kinds() == [Kind.EXPERT, Kind.NOTEBOOK]


def test_the_notebooks_need_their_feature(settings):
    feature_off(settings, "notebooks")
    assert not RULES[Kind.NOTEBOOK].available and access.kinds() == [Kind.EXPERT, Kind.MY_DOCUMENTS, Kind.TEAM_DOCUMENTS]


def test_every_collection_until_now_is_an_expert(world, collection):
    assert collection.kind == Kind.EXPERT
    assert list(Collection.objects.experts()) == [collection]


def test_a_personal_notebook_is_only_of_its_author(world, collection, published, others):
    """Even public and approved: only its author, never the other members nor the administration nor a token. One of
    the project, in test_notebooks.py."""
    c = others[0]
    who = Identity(world.lead)
    assert access.can_use(who, c) and access.can_manage(world.lead, c) and access.is_member(who, c)
    assert access.visible_collection(who, c.slug) == c
    assert access.readable_documents(who).filter(collection=c).exists()
    assert c not in access.usable_collections(who)            # the list of the experts
    for user in (world.student, world.admin, world.other_student):
        who = Identity(user)
        assert not access.can_use(who, c) and not access.can_manage(user, c)
        assert access.visible_collection(who, c.slug) is None
        assert not access.readable_documents(who).filter(collection=c).exists()
    assert not access.is_public(c) and not access.can_use(Identity(), c)
    assert not access.readable_documents(Identity()).filter(collection=c).exists()
    token = Identity(within=world.project.slug, integration=True)
    assert not access.readable_documents(token).filter(collection=c).exists()
    # The expert of the same project, as before.
    assert access.can_use(Identity(world.student), collection) and access.can_manage(world.lead, collection)
    assert access.visible_collection(Identity(world.admin), collection.slug) == collection


def test_my_documents_are_only_of_their_person(world, others):
    mine = others[1]
    doc = mine.documents.get()
    assert doc.current_version and doc.current_version.status == "published" and not doc.current_version.chunks.exists()
    who = Identity(world.student)
    assert access.can_use(who, mine) and access.can_manage(world.student, mine)
    assert access.readable_documents(who).filter(pk=doc.pk).exists()
    for user in (world.lead, world.admin, world.other_student, world.outsider):
        assert not access.can_use(Identity(user), mine) and not access.can_manage(user, mine)
        assert not access.readable_documents(Identity(user)).filter(pk=doc.pk).exists()
    assert not access.is_public(mine) and mine not in access.usable_collections(Identity(world.lead))
    # One for each person and project, created at its first use; none outside one's projects.
    assert access.my_documents(world.student, world.project) == mine
    assert access.my_documents(world.lead, world.project) != mine
    assert access.my_documents(world.outsider, world.project) is None


def test_the_room_of_my_documents(world, others, settings):
    from documents import ingest

    settings.DOCUMENTS_MY_DOCUMENTS_MB = 0
    with pytest.raises(ingest.IngestError, match="Mis documentos"):
        ingest.check_space(others[1], 10)


def test_the_pages_of_my_documents(client, world, others):
    mine = others[1]
    doc = mine.documents.get()
    page = f"/p/{world.project.slug}/documents/"
    assert mine.get_absolute_url() == page
    assert client.get(page).status_code == 200                     # the same page for everybody
    login(client, world.student)
    data = boot(client, page)
    assert data["collection"]["kind"] == "my_documents" and data["collection"]["id"] == mine.slug
    for path in (f"docs/{doc.slug}", "manage/"):
        assert boot(client, page + path)["collection"]["id"] == mine.slug
    login(client, world.lead)                                       # the owner gets their own, empty
    assert boot(client, page)["collection"]["id"] != mine.slug
    assert client.get(f"/api/queve/v1/collections/{mine.slug}/documents/{doc.pk}").status_code == 404
    login(client, world.outsider)
    assert boot_answer(client, page).status_code == 404


# -- The addresses ------------------------------------------------------------------------------------------

def test_the_pages_of_the_experts_do_not_open_another_kind(client, world, collection, published, others):
    login(client, world.lead)
    expert = collection.get_absolute_url()
    assert client.get(expert).status_code == 200
    assert client.get(f"{expert}docs/{published.slug}").status_code == 200
    for c in others:
        doc = c.documents.get()
        base = f"/p/{world.project.slug}/experts/{c.slug}/"
        for path in ("", f"docs/{doc.slug}", "manage/", f"manage/docs/{doc.slug}/",
                     "embed", "manage/settings"):
            assert client.get(base + path).status_code == 404, path
    login(client, world.admin)
    assert client.get(f"/p/{world.project.slug}/experts/{others[0].slug}/").status_code == 404


def test_the_addresses_of_a_kind_serve_only_that_kind(client, world, collection, published, others):
    """The same pages under the prefix of another kind (collection_urls): an expert is not found there, and the
    notebook, which is found by its prefix, only by its author."""
    login(client, world.lead)
    notebooks = f"/p/{world.project.slug}/notebooks/"
    assert client.get(f"{notebooks}{collection.slug}/").status_code == 404
    assert client.get(f"{notebooks}{collection.slug}/docs/{published.slug}").status_code == 404
    assert others[0].get_absolute_url() == f"{notebooks}{others[0].slug}/"
    assert client.get(f"{notebooks}{others[0].slug}/").status_code == 200
    assert client.get(collection.get_absolute_url()).status_code == 200
    login(client, world.student)
    assert boot_answer(client, f"{notebooks}{others[0].slug}/").status_code == 404


# -- The API ------------------------------------------------------------------------------------------------

@pytest.mark.in_queve("the token of the administration of the portal (tests/app_client.py)")
def test_the_routes_of_the_experts_do_not_serve_another_kind(client, world, collection, published, others):
    """Under experts/, only the experts; under collections/, the notebook of the owner for them (its author), and the
    «Mis documentos» of the student for nobody else."""
    login(client, world.lead)
    for c, family in ((others[0], "experts"), (others[1], "experts"), (others[1], "collections")):
        doc = c.documents.get()
        for path in ("", "/documents", f"/documents/{doc.pk}", f"/documents/{doc.pk}/chunks/1"):
            response = call(client, "GET", f"{family}/{c.slug}{path}")
            assert response.status_code == 404, (family, path)
        assert call(client, "POST", f"{family}/{c.slug}/search", {"query": "convocatorias"}).status_code == 404
        assert call(client, "POST", f"{family}/{c.slug}/ask", {"question": "¿Cuántas?"}).status_code == 404
    for c in others:
        assert call(client, "GET", f"experts/{c.slug}").json()["error"]["message"] == "Ese experto no existe."
    assert call(client, "GET", f"collections/{others[1].slug}").json()["error"]["message"] == "Esa colección no existe."
    assert call(client, "GET", f"collections/{others[0].slug}/documents").status_code == 200
    # The lists of the experts do not take them (the list of all of them, with the token of context of the project).
    from tests.app_client import token_for

    token = token_for(world.lead, f"{API}projects/{world.project.slug}/experts")
    listed = client.get(API + "experts", HTTP_AUTHORIZATION=f"Bearer {token}").json()["data"]
    assert [e["id"] for e in listed] == [collection.slug]
    listed = call(client, "GET", f"projects/{world.project.slug}/experts").json()["data"]
    assert [e["id"] for e in listed] == [collection.slug]


def test_an_expert_under_collections(client, world, collection, published, gateway):
    """The same answers by both families, with their links under the one used, and the kind."""
    login(client, world.lead)
    by_expert = call(client, "GET", f"experts/{collection.slug}").json()
    by_collection = call(client, "GET", f"collections/{collection.slug}").json()
    assert by_collection["kind"] == by_expert["kind"] == "expert"
    assert by_expert["api"] == f"{API}experts/{collection.slug}"
    assert by_collection["api"] == f"{API}collections/{collection.slug}"
    assert {**by_collection, "api": ""} == {**by_expert, "api": ""}
    docs = call(client, "GET", f"collections/{collection.slug}/documents").json()["data"]
    assert docs[0]["api"] == f"{API}collections/{collection.slug}/documents/{published.pk}"
    assert docs[0]["pdf"] is None or docs[0]["pdf"].startswith(f"{API}collections/")
    assert call(client, "GET", f"experts/{collection.slug}/documents").json()["data"][0]["api"].startswith(f"{API}experts/")
    # The review of a version says its collection, with its kind; the name of before stays.
    review = call(client, "GET", f"collections/{collection.slug}/documents/{published.pk}/versions/1").json()
    assert review["collection"] == {"id": collection.slug, "kind": "expert", "name": collection.name,
                                    "url": f"http://testserver{collection.get_absolute_url()}"}
    assert review["expert"]["id"] == collection.slug and review["api"].startswith(f"{API}collections/")
    # Searching and asking, as by the experts.
    found = call(client, "POST", f"collections/{collection.slug}/search", {"query": "convocatorias"}).json()
    assert found["results"] and found["results"][0]["document_id"] == published.pk
    answer = call(client, "POST", f"collections/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"})
    assert answer.status_code == 200 and answer.json()["answer"]
    # What is only of an expert is only under experts.
    assert client.post(f"{API}collections/{collection.slug}/public", "{}", content_type="application/json").status_code == 404
    assert client.get(f"{API}collections").status_code == 404


def test_changing_an_expert_under_collections(client, world, collection, published):
    login(client, world.lead)
    changed = call(client, "PATCH", f"collections/{collection.slug}", {"name": "Redes"})
    assert changed.status_code == 200 and changed.json()["name"] == "Redes"
    assert changed.json()["api"] == f"{API}collections/{collection.slug}"
    assert call(client, "PATCH", f"collections/{collection.slug}/documents/{published.pk}",
                {"folder": "Teoría"}).json()["folder"] == "Teoría"


# -- The bootstrap and the lists ------------------------------------------------------------------------------

def test_the_bootstrap_says_the_kind(client, world, collection, published):
    login(client, world.student)
    data = boot(client, collection.get_absolute_url())
    assert data["collection"] == {**data["assistant"], "kind": "expert"}
    login(client, world.lead)
    assert boot(client, f"/p/{world.project.slug}/experts/new")["collection"] is None


def test_the_other_kinds_are_not_experts_of_the_project(world, collection, published, others):
    """Neither in «Todos los expertos del proyecto», nor as models of the API, nor in the list of the
    administration, nor in the limit of the experts of a member."""
    assert app.project_experts(Identity(world.lead), collection) == [collection]
    Collection.objects.filter(pk=collection.pk).update(api_access=True)
    assert served._served() == [Collection.objects.get(pk=collection.pk)]


def test_the_limit_of_the_experts_of_a_member_counts_only_experts(world, others, settings):
    world.project.member_creation_allowed = ["experts"]
    world.project.member_creation_offered = ["experts"]
    world.project.save()
    settings.DOCUMENTS_MEMBER_MAX_EXPERTS = 1
    require_creation(world.student, world.project)       # their «Mis documentos» does not count
    Collection.objects.create(project=world.project, name="Mío", created_by=world.student.username, scope="personal")
    with pytest.raises(LimitReached):
        require_creation(world.student, world.project)


@pytest.mark.in_queve("the pages of the administration of queve")
def test_the_list_of_the_administration_is_of_experts(client, world, collection, others):
    login(client, world.admin)
    assert client.get("/admin/experts/").status_code == 200
    assert [e["id"] for e in client.get("/api/queve/v1/admin/experts").json()["data"]] == [collection.slug]


def test_my_documents_go_after_their_days_without_use(client, world, others, settings):
    from datetime import timedelta

    from documents import retention
    from documents.models import Document

    mine = others[1]
    doc = mine.documents.get()
    old = timezone.now() - timedelta(days=settings.DOCUMENTS_MY_DOCUMENTS_DAYS + 1)
    Document.objects.filter(pk=doc.pk).update(used_at=old)
    login(client, world.student)
    assert client.get(f"/api/queve/v1/collections/{mine.slug}/documents/{doc.pk}").status_code == 200  # used again
    assert retention.apply()["my_documents_unused"] == 0
    Document.objects.filter(pk=doc.pk).update(used_at=old)
    assert retention.apply()["my_documents_unused"] == 1 and not mine.documents.exists()

