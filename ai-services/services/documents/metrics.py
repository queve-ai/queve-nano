"""Metrics of the library for Prometheus, at /internal/documents/metrics (only inside the Docker
network: the proxy answers 404 to /internal/), scraped with the job of
config/prometheus/prometheus.yml: documents, conversions and questions per collection."""

from __future__ import annotations

from django.db.models import Count, Sum
from django.http import HttpResponse

from .models import Chunk, Collection, Document, DocumentVersion, QuestionLog


def _label(value) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def sample(name: str, value, **labels) -> str:
    """One line of the text format of Prometheus: the name, its labels and the value as a float."""
    inner = ",".join(f'{k}="{_label(v)}"' for k, v in labels.items())
    return f"{name}{{{inner}}} {float(value)}" if inner else f"{name} {float(value)}"


def render() -> str:
    out = []

    def metric(name: str, kind: str, help_: str, rows):
        out.append(f"# HELP {name} {help_}")
        out.append(f"# TYPE {name} {kind}")
        out.extend(rows)

    metric("documents_collections", "gauge", "Collections of the library.", [sample("documents_collections",
                                                                                  Collection.objects.count())])
    docs = Document.objects.filter(current_version__isnull=False).values("collection__slug").annotate(n=Count("pk"))
    metric("documents_published", "gauge", "Published documents per collection.",
           [sample("documents_published", r["n"], collection=r["collection__slug"]) for r in docs])
    versions = DocumentVersion.objects.exclude(status=DocumentVersion.Status.SUPERSEDED).values("status") \
        .annotate(n=Count("pk"))
    metric("documents_versions", "gauge", "Versions per status (converting, review, indexing, published, failed).",
           [sample("documents_versions", r["n"], status=r["status"]) for r in versions])
    metric("documents_chunks", "gauge", "Fragments indexed (of every version).", [sample("documents_chunks",
                                                                                      Chunk.objects.count())])
    questions = QuestionLog.objects.values("collection_slug", "channel", "operation", "outcome", "anonymous") \
        .annotate(n=Count("pk"), tin=Sum("input_tokens"), tout=Sum("output_tokens"))
    metric("documents_questions_total", "counter", "Questions to the collections (log kept 12 months).",
           [sample("documents_questions_total", r["n"], collection=r["collection_slug"], channel=r["channel"],
                  operation=r["operation"], outcome=r["outcome"], anonymous=str(r["anonymous"]).lower())
            for r in questions])
    metric("documents_answer_tokens_total", "counter", "Tokens of the answers of the pages, per collection.",
           [sample("documents_answer_tokens_total", (r["tin"] or 0) + (r["tout"] or 0), collection=r["collection_slug"],
                  channel=r["channel"]) for r in questions if r["operation"] in ("ask", "summary")])
    return "\n".join(out) + "\n"


def view(request):
    return HttpResponse(render(), content_type="text/plain; version=0.0.4")
