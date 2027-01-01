"""Retention of the library (docs/design/documents.md).

- Originals, conversions and fragments live while the document is in its collection; replaced
  versions are deleted when the new one is published (ingest.finalize) and removed documents at
  once (ingest.remove_document). Collections go with their project, when the retention of the portal
  deletes it (the files, with the signals of signals.py).
- The personal assistants of a person who left their project, RETENTION_LEFT_MEMBER_DAYS after
  leaving (apps.member_left), with their documents and files; also their «My documents» and notebooks, and their
  conversations, private notes and private materials (with their audio) in the notebooks of the project
  (docs/design/notebooks.md, 12). Everything personal of a person whose account goes, before it goes (the hook
  inactive-person of queve, delete_personal).
- A document of «My documents» or of the team, DOCUMENTS_MY_DOCUMENTS_DAYS after its last use (Document.touch).
- What a replaced version kept of its text (ingest.retire_version), also of those replaced before it did.
- What Crossref and OpenAlex said of a work (DoiLookup), DOCUMENTS_DOI_CACHE_DAYS; what they did not find,
  DOCUMENTS_DOI_MISS_DAYS, so that it is asked again sooner.
- A conversation with an expert or with a notebook, DOCUMENTS_CONVERSATION_DAYS after its last message, as those of the chat. Those of who uses a public expert without an account are not
  stored.
- The technical log of the anonymous access (visitors.py, their visits), DOCUMENTS_ANONYMOUS_LOG_DAYS (7, to validate
  with the DPO); the log of questions without content, DOCUMENTS_QUESTION_LOG_DAYS (12 months).
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from queve_common import passes
from . import visitors as visits

from . import governance
from .models import PROCESSED, Collection, Conversation, Document, DoiLookup, Material, Note, QuestionLog


def delete_personal(user) -> int:
    """Everything personal of a person, in every project (projects/inactivity.py: who does not use queve in a year):
    their personal collections (experts, notebooks and «My documents») with their documents and files, and their
    conversations, private notes and private materials (with their audio) in the notebooks of the projects."""
    from . import notebooks

    deleted, who = 0, governance.subject(user)
    for collection in Collection.objects.filter(scope="personal", created_by=who):
        collection.delete()        # documents and files go with it (signals.py)
        deleted += 1
    deleted += Conversation.objects.filter(person=who).delete()[0]
    deleted += Note.objects.filter(created_by=who, private=True).delete()[0]
    for material in Material.objects.filter(created_by=who, private=True):
        notebooks.remove(None, material)      # with its audio
        deleted += 1
    return deleted


def apply(now=None) -> dict:
    now = now or timezone.now()
    visitors = visits.forget(now - timedelta(days=settings.DOCUMENTS_ANONYMOUS_LOG_DAYS))
    questions = QuestionLog.objects.filter(at__lt=now - timedelta(days=settings.DOCUMENTS_QUESTION_LOG_DAYS)).delete()[0]

    def delete(row) -> bool:
        row.delete()               # its documents, its versions and their files go with it (signals.py)
        return True

    left = passes.each(Collection.objects.filter(author_left_at__lt=now - timedelta(
        days=getattr(settings, "RETENTION_LEFT_MEMBER_DAYS", 30))), delete, "the collection of who left")
    gone = now - timedelta(days=getattr(settings, "RETENTION_LEFT_MEMBER_DAYS", 30))
    # Those of a person whose account goes, before it goes: queve asks it (the hook inactive-person, delete_personal);
    # the process of the service does not see the people out of its projects, so it cannot tell them apart here.
    left_notebooks = (Conversation.objects.filter(left_at__lt=gone).delete()[0]
                      + Note.objects.filter(private=True, left_at__lt=gone).delete()[0])
    conversations = Conversation.objects.filter(updated_at__lt=now - timedelta(days=settings.DOCUMENTS_CONVERSATION_DAYS)).delete()[0]
    from . import notebooks

    def remove(material: Material) -> bool:
        notebooks.remove(None, material)      # with its audio
        return True

    left_notebooks += passes.each(Material.objects.filter(left_at__lt=gone, private=True), remove, "the material of who left")
    unused = passes.each(Document.objects.filter(collection__kind__in=PROCESSED, used_at__lt=now - timedelta(
        days=settings.DOCUMENTS_MY_DOCUMENTS_DAYS)), delete, "the document that nobody uses")
    from .ingest import SUPERSEDED_EMPTY
    from .models import DocumentVersion

    superseded = DocumentVersion.objects.filter(status=DocumentVersion.Status.SUPERSEDED).filter(
        ~Q(ai={}) | ~Q(doubts=[]) | ~Q(warnings=[])).update(**SUPERSEDED_EMPTY)
    doi = (DoiLookup.objects.filter(found=True, fetched_at__lt=now - timedelta(days=settings.DOCUMENTS_DOI_CACHE_DAYS))
           .delete()[0]
           + DoiLookup.objects.filter(found=False, fetched_at__lt=now - timedelta(days=settings.DOCUMENTS_DOI_MISS_DAYS))
           .delete()[0])
    return {"visitor_events": visitors, "questions": questions, "left_members_assistants": left,
            "left_members_notebooks": left_notebooks, "conversations_unused": conversations, "my_documents_unused": unused, "doi_lookups": doi,
            "superseded_versions": superseded}
