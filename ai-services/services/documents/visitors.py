"""The limits per visitor without an account of the experts (docs/design/documents.md, 9.3): how many questions a
minute and a day, and how many searches a minute, by the fingerprint of the visitor that queve gives (a keyed hash of their
IP). Of the documents, in their base (models.Visit), with their settings (DOCUMENTS_VISITOR_*): in the SDK the limits
per visitor are of each service (docs/backlog/service-sdk.md, branch sdk-4-documents-base). What a visitor may spend
in all is the part of the quota of the project for its public use, which queve applies."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import Visit
from .texts import t


def over_limit(visitor: str, kind: str = "ask") -> str:
    """The message for the visitor if they are over a limit, or ""."""
    now = timezone.now()
    visits = Visit.objects.filter(visitor=visitor, kind=kind)
    if kind == "search":
        if visits.filter(at__gte=now - timedelta(minutes=1)).count() >= settings.DOCUMENTS_VISITOR_SEARCH_PER_MINUTE:
            return t("Too many searches in a row. Wait a minute.")
        return ""
    if visits.filter(at__gte=now - timedelta(minutes=1)).count() >= settings.DOCUMENTS_VISITOR_PER_MINUTE:
        return t("You have asked many questions in a row. Wait a minute before the next one.")
    if visits.filter(at__gte=now - timedelta(days=1)).count() >= settings.DOCUMENTS_VISITOR_PER_DAY:
        return t("You have reached the maximum of questions without an account for today. You can go on reading and "
                 "searching, or sign in with your account to ask.")
    return ""


def admit(visitor: str, kind: str, slug: str) -> str:
    """A visitor who asks or searches (`kind`) in the expert `slug`: the message if they are over a limit; otherwise
    "", and it counts. Without a fingerprint (queve did not give one), nothing to count: the part of the quota for the
    public use still limits it."""
    if not visitor:
        return ""
    message = over_limit(visitor, kind)
    if not message:
        Visit.objects.create(visitor=visitor, kind=kind, collection_slug=slug)
    return message


def forget(before: datetime) -> int:
    """The visits from before `before`, deleted: how many."""
    return Visit.objects.filter(at__lt=before).delete()[0]
