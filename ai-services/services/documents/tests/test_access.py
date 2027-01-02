"""Who reads what: visibility per document, approval of the public, members of the project, dates."""

import pytest

from documents.access import Identity, readable_documents, visible_collection
from documents.models import Document

from .conftest import cid, publish_markdown

pytestmark = pytest.mark.django_db

TEXT = "# Tema\n\nContenido del tema con suficiente texto para indexar. " * 3


@pytest.fixture
def docs(world, collection, gateway):
    guide = publish_markdown(world.lead, collection, "Guía docente", TEXT, visibility="public")
    notes = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    return guide, notes


def readable(user):
    return set(readable_documents(Identity(user)).values_list("slug", flat=True))


def test_restricted_only_for_the_members_of_the_project(world, docs):
    assert readable(world.student) == {"guia-docente", "apuntes"}
    assert readable(world.other_student) == set()          # a member of another project
    assert readable(world.outsider) == set()
    assert readable(world.lead) == {"guia-docente", "apuntes"}
    assert readable(world.other_lead) == set()             # lead of another project
    assert readable(world.admin) == {"guia-docente", "apuntes"}


def test_public_needs_the_approval_of_the_administration(world, collection, docs):
    assert readable(None) == set()
    collection.public_approved = True
    collection.save()
    assert readable(None) == {"guia-docente"}
    assert readable(world.other_student) == {"guia-docente"}
    # A change of visibility applies at once.
    Document.objects.filter(slug="guia-docente").update(visibility="restricted")
    assert readable(None) == set()


@pytest.mark.in_queve("the memberships of the real Governance and their dates")
def test_membership_and_project_dates_apply_at_once(world, collection, docs):
    from projects.models import Membership

    m = Membership.objects.create(project=world.project, user=world.other_student, email=world.other_student.email)
    assert readable(world.other_student) == set()          # added, but not active yet
    m.status = Membership.Status.ACTIVE
    m.save()
    assert readable(world.other_student) == {"guia-docente", "apuntes"}
    world.project.status = "closed"
    world.project.save()
    assert readable(world.student) == set() and readable(world.admin) == set()
    assert visible_collection(Identity(world.student), cid()) is None
    assert visible_collection(Identity(world.lead), cid()) is None   # no longer a lead of an active project
    assert visible_collection(Identity(world.admin), cid()) is not None   # administration can still manage it


def test_unpublished_versions_are_not_readable(world, collection, gateway):
    from documents import ingest

    from .conftest import upload

    doc = ingest.create_document(world.lead, collection, upload("borrador.md", TEXT), title="Borrador")
    assert doc not in readable_documents(Identity(world.student))
    assert doc not in readable_documents(Identity(world.lead))   # nothing to read until it is published
