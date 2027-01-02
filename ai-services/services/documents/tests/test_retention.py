"""Retention of the logs, and the periodic task and the job types that the library registers."""

from datetime import timedelta

import pytest
from django.utils import timezone

from documents import retention
from documents.models import DoiLookup, QuestionLog
from documents.models import Visit as VisitorEvent

pytestmark = pytest.mark.django_db


def test_technical_log_of_the_anonymous_access_and_question_log(settings):
    old = timezone.now() - timedelta(days=8)
    VisitorEvent.objects.create(visitor="a" * 64, collection_slug="c", at=old)
    VisitorEvent.objects.create(visitor="b" * 64, collection_slug="c")
    QuestionLog.objects.create(collection_slug="c", channel="page", at=timezone.now() - timedelta(days=400))
    QuestionLog.objects.create(collection_slug="c", channel="page")
    assert retention.apply() == {"visitor_events": 1, "questions": 1, "left_members_assistants": 0, "left_members_notebooks": 0, "my_documents_unused": 0,
                                 "conversations_unused": 0, "doi_lookups": 0, "superseded_versions": 0}


def test_what_crossref_said_is_kept_a_year_and_what_it_did_not_find_a_month():
    now = timezone.now()
    DoiLookup.objects.create(key="a", found=True, fetched_at=now - timedelta(days=200))
    DoiLookup.objects.create(key="b", found=True, fetched_at=now - timedelta(days=400))
    DoiLookup.objects.create(key="c", found=False, fetched_at=now - timedelta(days=40))
    DoiLookup.objects.create(key="d", found=False, fetched_at=now - timedelta(days=10))
    assert retention.apply()["doi_lookups"] == 2
    assert sorted(DoiLookup.objects.values_list("key", flat=True)) == ["a", "d"]


def test_the_task_and_the_job_types_are_registered():
    """Those of the receiver of the documents; queve registers them from it (portal/tests/test_job_type_hooks.py)."""
    from documents.receiver import receiver

    assert "document-convert" in receiver.job_types and "documents" in receiver.job_types
    assert "documents" in receiver.periodics


def test_a_replaced_version_keeps_nothing_of_its_text():
    """Its summary and card of the AI, and the excerpts of its doubts and warnings: when it is replaced
    (ingest.retire_version), and those replaced before, in the retention."""
    from documents import ingest
    from documents.models import Collection, Document, DocumentVersion
    from .conftest import open_project

    project = open_project(slug="p1", name="P1", allowed_models=["llm-chat"])
    document = Document.objects.create(collection=Collection.objects.create(project=project, name="E"), title="Doc")
    text = {"ai": {"summary": "Resumen del informe", "card": {"idea": "x"}},
            "doubts": [{"kind": "table", "reason": "r", "page": 1, "excerpt": "Paciente: Ana García"}],
            "warnings": ["Página 3: «Paciente: Ana García»"]}
    before = DocumentVersion.objects.create(document=document, number=1, original_name="a.pdf",
                                            status=DocumentVersion.Status.SUPERSEDED, **text)
    current = DocumentVersion.objects.create(document=document, number=2, original_name="a.pdf", status="ready", **text)
    assert retention.apply()["superseded_versions"] == 1
    before.refresh_from_db()
    assert (before.ai, before.doubts, before.warnings) == ({}, [], [])
    ingest.retire_version(current)
    current.refresh_from_db()
    assert (current.status, current.ai, current.doubts, current.warnings) == ("superseded", {}, [], [])
    assert retention.apply()["superseded_versions"] == 0


def test_nothing_names_a_person_whose_account_was_deleted(queve):
    """person.deleted: what is only theirs goes, and what is of the project stays without them. Every column of a person of
    the models, also one that somebody adds later (queve_service.ids.rows_of_person)."""
    from queve_service.ids import rows_of_person

    from documents.models import Collection, Conversation, Document, DocumentVersion, EmbedCode, Material, Note
    from .conftest import open_project

    project = open_project(slug="p1", name="P1", allowed_models=["llm-chat"])
    ana, luis = "kc-ana", "kc-luis"
    shared = Collection.objects.create(project=project, name="Del proyecto", scope="project", created_by=ana)
    document = Document.objects.create(collection=shared, title="Doc")
    DocumentVersion.objects.create(document=document, number=1, original_name="a.pdf", status="ready", created_by=ana,
                                   corrected_by=ana)
    for who in (ana, luis):
        Collection.objects.create(project=project, name="Personal", scope="personal", created_by=who)
        Conversation.objects.create(collection=shared, person=who, key="c1")
        for private in (True, False):
            Note.objects.create(collection=shared, title="n", created_by=who, private=private)
            Material.objects.create(collection=shared, kind="faq", created_by=who, private=private)
        EmbedCode.objects.create(code_hash=who, person=who, collection=shared, origin="https://web.example.org",
                                 expires_at=timezone.now())
    of_luis = rows_of_person("documents", luis)
    for _ in range(2):
        assert queve.emit("person.deleted", "", {"subject": ana, "person": 7})[0] == 200
    assert rows_of_person("documents", ana) == 0 and rows_of_person("documents", luis) == of_luis == 7
    assert Document.objects.filter(pk=document.pk).exists() and Collection.objects.get(pk=shared.pk).created_by == ""
    assert Note.objects.filter(created_by="").count() == Material.objects.filter(created_by="").count() == 1
