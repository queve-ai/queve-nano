"""What the library adds to the checks of the state (docs/design/error-monitoring.md, 4.2 and 4.7), registered in
receiver.py by the SDK (the calls back /checks): the check «documents-stuck» and the signal of the experts
that answer without citing. They only read what the library already has, never the content."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Count, Q

from .texts import t

OK, WARN, FAIL = 0, 1, 2


@dataclass(frozen=True)
class Check:
    """The state of a check (OK, WARN, FAIL) and, if it is not OK, what is wrong, in words for the operation."""

    status: int = OK
    text: str = ""


def worst(*found: Check) -> Check:
    """One check of several: the worst state, with the texts of those that are not OK."""
    bad = [f for f in found if f.status != OK]
    return Check(max(f.status for f in bad), " ".join(f.text for f in bad)) if bad else Check(OK)

# Answers of an expert that cite nothing: more than 20 % of an expert with at least 10 questions in a day.
UNCITED_SHARE, UNCITED_MIN = 0.20, 10


def stuck(now: datetime) -> Check:
    """Versions that do not finish converting or indexing, and published versions without any fragment."""
    from queve_service import features

    from .access import RULES
    from .models import DocumentVersion

    if not features.enabled("documents"):
        return Check()
    hour = now - timedelta(hours=1)
    converting = DocumentVersion.objects.filter(
        status__in=[DocumentVersion.Status.CONVERTING, DocumentVersion.Status.INDEXING], created_at__lt=hour).count()
    indexed = [kind for kind, rules in RULES.items() if rules.indexed]   # «My documents» has no fragments, by design
    empty = DocumentVersion.objects.filter(status=DocumentVersion.Status.PUBLISHED, chunks__isnull=True,
                                           created_at__lt=hour, document__collection__kind__in=indexed) \
        .distinct().count()
    found = []
    if converting:
        found.append(Check(WARN, t("{0} version(s) of documents have been converting or indexing for more than an hour.",
                                   converting)))
    if empty:
        found.append(Check(WARN, t("{0} published version(s) without any fragment: their experts do not find them.", empty)))
    return worst(*found)


def uncited_experts(now: datetime) -> str:
    from .models import QuestionLog

    rows = QuestionLog.objects.filter(at__gte=now - timedelta(days=1), operation="ask", outcome="answered",
                                      citations__isnull=False).values("collection_slug") \
        .annotate(total=Count("pk"), uncited=Count("pk", filter=Q(citations=0)))
    bad = [r for r in rows if r["total"] >= UNCITED_MIN and r["uncited"] / r["total"] > UNCITED_SHARE]
    if not bad:
        return ""
    names = ", ".join(t("{0} ({1} of {2})", r['collection_slug'], r['uncited'], r['total']) for r in bad[:5])
    return t("Experts that answer without citing their documents: {0}. Their search may be finding nothing.", names)
