"""The signals of the documents for the detection of errors (documents/health.py): an expert that answers without citing,
how the citations of an answer are counted, and the versions that stay without fragments. queve calls them back and
shows them with its own (portal/health; their registry: portal/tests/test_registries.py)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from documents import health
from documents.models import Collection, Document, DocumentVersion, QuestionLog
from documents.service import cited_count

from .conftest import features_on

pytestmark = pytest.mark.django_db


def test_an_expert_that_answers_without_citing():
    for n in range(10):
        QuestionLog.objects.create(collection_slug="leyes", channel="page", outcome="answered", citations=0 if n < 3 else 2)
    for _ in range(10):
        QuestionLog.objects.create(collection_slug="fisica", channel="page", outcome="answered", citations=1)
    text = health.uncited_experts(timezone.now())
    assert "leyes (3 de 10)" in text and "fisica" not in text


def test_the_citations_of_an_answer_are_counted():
    assert cited_count("Según [1] y [2, 3], y otra vez [1].") == 3
    assert cited_count("Sin citas.") == 0


def test_my_documents_are_published_without_fragments_by_design(world, settings):
    features_on(settings)
    old = timezone.now() - timedelta(hours=2)
    for kind, name in (("my_documents", "mine"), ("expert", "expert")):
        collection = Collection.objects.create(project=world.project, name=name, kind=kind,
                                               created_by=world.student.username)
        document = Document.objects.create(collection=collection, title=name, slug=name)
        DocumentVersion.objects.create(document=document, status="published", original_name="a.md",
                                       original_path="x", created_at=old)
    assert "1 versión(es) publicadas sin ningún fragmento" in health.stuck(timezone.now()).text
