"""The PDF of the viewer of the documents already published (docs/design/documents.md, 4.4): queue
its render for the versions that do not have it, and place again the fragments of those that
have it, without touching their embeddings.

    python manage.py documents_render [--collection <assistant>] [--relocate]
"""

from django.core.management.base import BaseCommand

from documents import locate, render
from documents.models import DocumentVersion


class Command(BaseCommand):
    help = "Queue the PDF of the viewer of the published versions without one, and place their fragments."

    def add_arguments(self, parser):
        parser.add_argument("--collection", default="", help="only the documents of this assistant (its identifier)")
        parser.add_argument("--relocate", action="store_true", help="place again the fragments of every PDF")

    def handle(self, *args, collection="", relocate=False, **options):
        versions = DocumentVersion.objects.filter(status=DocumentVersion.Status.PUBLISHED).select_related(
            "document__collection")
        if collection:
            versions = versions.filter(document__collection__slug=collection)
        queued = placed = 0
        for version in versions:
            if version.view_pdf_status in (DocumentVersion.ViewPdf.NONE, DocumentVersion.ViewPdf.FAILED):
                render.start(version.author, version)
                version.refresh_from_db()
                queued += version.view_pdf_status == DocumentVersion.ViewPdf.PENDING
            if version.has_view_pdf and (relocate or version.located_at is None):
                locate.place(version)
                placed += 1
        self.stdout.write(f"PDFs queued: {queued}; versions placed again: {placed}")
