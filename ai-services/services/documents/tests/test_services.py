"""The assistants follow the service of their project, and go with the project."""

import pytest
from django.urls import reverse

from documents.models import Collection
from projects import services

pytestmark = pytest.mark.django_db
BACKEND = "accounts.auth.KeycloakBackend"


def test_new_collections_and_documents_need_the_service(client, world, collection):
    client.force_login(world.lead, backend=BACKEND)
    new = f"/api/queve/v1/projects/{world.project.slug}/app?page=new"
    assert client.get(new).status_code == 200
    world.project.services_offered = ["chat"]
    world.project.save()
    # No new collections nor uploads; what was published stays readable and manageable.
    assert client.get(new).status_code == 403
    assert client.post(f"/api/queve/v1/experts/{collection.slug}/documents", {}).status_code == 403
    assert client.get(reverse("documents_collection", args=[collection.project_id, collection.slug])).status_code == 200
    from .conftest import page_data

    data = page_data(world.lead, world.project)
    assert not data["offered"] and not data["canCreate"] and data["managed"]


def test_deleting_the_project_deletes_its_collections(world, collection):
    assert Collection.objects.filter(project_id=world.project.slug).exists()
    services.delete_project(None, world.project)
    assert not Collection.objects.filter(project_id=world.project.slug).exists()
    world.project.refresh_from_db()
    assert world.project.status == "deleted"


def test_the_cards_of_a_project_ask_queve_only_about_that_project(world, collection):
    """The cards of «Servicios IA» of a project (contributions.py), which the portal waits for 5 s: what the person uses
    there, asked about that project only, not about every project with a collection (a request each: dozens in a
    deployment, and the card of the experts did not arrive in time)."""
    from tests.conftest import open_project

    from documents.contributions import custom_cards
    from documents.sdk import service

    others = [open_project(name=f"Otro {n}") for n in range(4)]
    for n, other in enumerate(others):
        Collection.objects.create(project=other, name=f"Experto {n}", created_by=world.lead.username, scope="project")
    asked = []
    real = service.connection.send

    def send(kind, method, url, **kwargs):
        asked.append(f"{url} {kwargs.get('params')}")
        return real(kind, method, url, **kwargs)

    service.connection.send = send
    try:
        cards = {c["id"]: c for c in custom_cards(world.project, world.student, False)}
    finally:
        del service.connection.send
    assert "experts" in cards and asked
    assert not [a for a in asked if any(o.slug in a for o in others)], asked
