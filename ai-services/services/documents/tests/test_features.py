"""The library with its features off (FEATURE_DOCUMENTS, FEATURE_DOCUMENTS_PUBLIC): 404 in the
pages, nothing in the menu, nothing public, and the retention, which goes on."""

from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from documents import retention
from documents.access import Identity, readable_documents
from documents.forms import CollectionForm, UploadForm
from documents.models import Visit as VisitorEvent

from .conftest import api, at, publish_markdown
from .conftest import features_on
from .conftest import INSTALLED

if INSTALLED:       # what of queve the tests marked in_queve look at
    from tests.conftest import service_cards

pytestmark = pytest.mark.django_db
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"


def turn_off(settings, *names):
    features_on(settings, *names)


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


@pytest.fixture
def published(world, collection, gateway):
    collection.public_approved = True
    collection.embed_origins = "https://www.ejemplo.es"
    collection.save(update_fields=["public_approved", "embed_origins"])
    guide = publish_markdown(world.lead, collection, "Guía", TEXT, visibility="public")
    notes = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    return guide, notes


@pytest.mark.in_queve("the menu of the pages of queve")
def test_documents_off_pages_are_not_found_and_the_menu_has_no_entry(client, world, published, settings):
    login(client, world.lead)
    assert client.get(f"/p/{world.project.slug}/experts/").status_code == 200
    assert client.get(at('docs/guia')).status_code == 200
    assert "Expertos" in service_cards(client, world.project.slug)

    turn_off(settings, "documents")
    for path in ("/admin/experts/", f"/p/{world.project.slug}/experts/", "/help/experts", at('manage/'), at(), at('docs/guia'),
                 at('embed'), at('widget.js')):
        assert client.get(path).status_code == 404, path
    assert client.post(at('ask'), "{}", content_type="application/json").status_code == 404
    assert "Expertos" not in service_cards(client, world.project.slug)
    menu = client.get("/api/queve/v1/me/frame").json()["menu"]
    assert "/jobs/" in [item["url"] for item in menu]                                  # the jobs service stays
    # The metrics keep answering (Prometheus scrapes them whatever the features say).
    assert client.get("/internal/documents/metrics").status_code == 200


def test_public_collections_off_nothing_is_read_without_an_account(client, world, published, settings):
    guide, notes = published
    assert client.get(at('docs/guia')).status_code == 200           # public: without an account
    assert client.get(at('embed')).status_code == 200          # and its widget
    assert list(readable_documents(Identity())) == [guide]

    turn_off(settings, "documents_public")
    assert list(readable_documents(Identity())) == []
    assert client.get(api("documents")).status_code == 404                # as a restricted document
    assert b"Hay dos" not in client.get(at('docs/guia')).content and b"Normativa" not in client.get(at('docs/guia')).content
    assert client.get(at('embed')).status_code == 404
    assert client.get(at('widget.js')).status_code == 404
    # The members of the project keep reading its restricted documents.
    login(client, world.student)
    assert len(client.get(api("documents")).json()["data"]) == 2
    login(client, world.outsider)
    assert client.get(api("documents")).status_code == 404
    login(client, world.admin)
    assert client.post(at('manage/approve'), {"approve": "1"}).status_code == 404


def test_public_collections_off_the_forms_do_not_offer_them(world, collection, settings):
    assert "public" in dict(UploadForm().fields["visibility"].choices)
    assert "embed_origins" in CollectionForm(project=world.project).fields
    assert "public" not in dict(UploadForm(personal=True).fields["visibility"].choices)
    turn_off(settings, "documents_public")
    assert "visibility" not in UploadForm().fields
    form = CollectionForm(project=world.project)
    assert "default_visibility" not in form.fields and "embed_origins" not in form.fields
    # Nor speak of what is public, of who approves it nor of the widget.
    said = " ".join(f"{field.label} {field.help_text}" for field in form.fields.values()).lower()
    assert not [word for word in ("públic", "widget", "administración") if word in said], said
    assert form.fields["scope"].help_text.endswith("lo usan todos sus miembros.")
    # A collection that was already public keeps its value in the form.
    collection.default_visibility = "public"
    assert "public" in dict(CollectionForm(instance=collection).fields["default_visibility"].choices)


def test_public_collections_off_a_document_is_added_and_changed_all_the_same(client, world, collection, gateway, settings):
    turn_off(settings, "documents_public")
    login(client, world.lead)
    made = client.post(api("documents"), {"file": SimpleUploadedFile("notas.md", TEXT.encode())}, HTTP_X_REQUESTED_WITH="fetch")
    assert made.status_code == 201, made.content
    assert collection.documents.get().visibility == ""


def test_the_retention_goes_on_with_the_documents_off(settings):
    from documents import tasks
    from documents.receiver import receiver

    turn_off(settings, "documents")
    VisitorEvent.objects.create(visitor="a" * 64, collection_slug="c", at=timezone.now() - timedelta(days=8))
    VisitorEvent.objects.create(visitor="b" * 64, collection_slug="c")
    assert "documents" in receiver.periodics      # its periodic task (hooks/periodic), which queve always calls
    tasks.run()
    assert VisitorEvent.objects.count() == 1
    assert retention.apply() == {"visitor_events": 0, "questions": 0, "left_members_assistants": 0, "left_members_notebooks": 0, "my_documents_unused": 0,
                                 "conversations_unused": 0, "doi_lookups": 0, "superseded_versions": 0}


def test_the_guide_of_the_experts_is_their_part_of_the_guide_of_the_owners(client):
    """/help/experts: the block of the documents of the guide of the owners, in the web of the guides (its heading)."""
    import re
    from pathlib import Path

    from documents.views_manage import GUIDE

    assert client.get("/help/experts")["Location"] == GUIDE
    page, anchor = GUIDE.split("#")
    built = Path(__file__).resolve().parents[3] / "config/guides" / Path(page).name
    if not built.exists():
        import pytest

        pytest.skip("without the working tree (config/guides)")  # the unit layer runs in the image of the portal
    assert re.search(f'id="{anchor}"', built.read_text(encoding="utf-8")), "the heading of the experts in the guide"
