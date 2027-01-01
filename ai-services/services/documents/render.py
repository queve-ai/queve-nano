"""The PDF of the viewer of each version (docs/design/documents.md, 4.4): the universal viewer.

| Original                      | PDF of the viewer                                                   |
|-------------------------------|---------------------------------------------------------------------|
| PDF                           | the original itself                                                 |
| DOCX, PPTX, XLSX              | converted by LibreOffice, at the same time as docling converts it    |
| HTML (uploaded or imported)   | the clean converted text, printed by Chromium, with the official     |
| Markdown (or ZIP), text       | source and the date of the download at its head                     |

A deferred job "document-render" (part "document.render" on the resource "pdf-render", the worker
of the services VM with Gotenberg). If it fails, the version is published all the same and the
viewer shows the text. The PDF counts in the room of the project, unless it is the original.
"""

from __future__ import annotations

import base64
import html
import logging
import mimetypes

from queve_common.jobs import PartSpec

from .governance import JobRefused

from . import governance, storage, textproc
from .models import DocumentVersion
from .texts import day, language, t

log = logging.getLogger("documents.render")

OFFICE = {"docx", "pptx", "xlsx"}
FROM_TEXT = {"md", "markdown", "txt", "zip", "html", "htm"}
MAX_INLINE_IMAGE = 5 * 1024 * 1024

PRINT_CSS = """
@page { size: A4; margin: 2cm 1.8cm; }
html { font-family: "Liberation Sans", "DejaVu Sans", Arial, sans-serif; font-size: 10.5pt; line-height: 1.55; color: #111; }
body { margin: 0; }
.source { font-size: 8.5pt; color: #555; border-bottom: 1px solid #ccc; padding-bottom: 6pt; margin-bottom: 14pt; }
.source a { color: #555; word-break: break-all; }
h1 { font-size: 18pt; margin: 0 0 10pt; } h2 { font-size: 14pt; margin: 16pt 0 6pt; }
h3 { font-size: 12pt; margin: 14pt 0 4pt; } h4, h5, h6 { font-size: 10.5pt; margin: 12pt 0 4pt; }
h1, h2, h3, h4, h5, h6 { break-after: avoid; }
p, li { orphans: 3; widows: 3; }
table { border-collapse: collapse; margin: 8pt 0; font-size: 9.5pt; }
th, td { border: 1px solid #999; padding: 3pt 5pt; text-align: left; vertical-align: top; }
tr { break-inside: avoid; }
pre { white-space: pre-wrap; font-size: 9pt; background: #f4f4f4; padding: 6pt; }
img { max-width: 100%; }
.page-mark { display: none; }
a { color: #0a4c9a; }
"""


def _data_uri(version: DocumentVersion, src: str) -> str:
    """The images of a Markdown upload go inside the page: Chromium loads nothing from outside."""
    if not version.assets_dir:
        return ""
    key = f"{version.assets_dir}/{src}"
    try:
        size = storage.size(key)
    except ValueError:
        return ""
    if size is None or size > MAX_INLINE_IMAGE:
        return ""
    kind = mimetypes.guess_type(key)[0] or "application/octet-stream"
    return f"data:{kind};base64,{base64.b64encode(storage.read_bytes(key)).decode()}"


def page_html(version: DocumentVersion) -> str:
    """The page that Chromium prints: the converted text, with the style of queve for print."""
    document = version.document
    head = [f"<strong>{html.escape(document.title)}</strong>"]
    if document.source_url:
        fetched = day(document.source_fetched_at) if document.source_fetched_at else ""
        head.append(t("Official source:") + f' <a href="{html.escape(document.source_url)}">{html.escape(document.source_url)}</a>'
                    + (t(", downloaded on {0}", fetched) if fetched else "")
                    + t(". Copy for reference: the official version prevails."))
    body = textproc.render(version.text, asset_url=lambda src: _data_uri(version, src))
    return (f'<!doctype html><html lang="{language()}"><head><meta charset="utf-8"><title>{html.escape(document.title)}</title>'
            f"<style>{PRINT_CSS}</style></head><body><header class=\"source\">{' · '.join(head)}</header>"
            f"<main>{body}</main></body></html>")


def engine_for(version: DocumentVersion) -> str:
    ext = version.extension
    if ext == "pdf":
        return "original"
    if ext in OFFICE:
        return "libreoffice"
    return "chromium" if ext in FROM_TEXT else ""


def _update(version: DocumentVersion, **fields) -> None:
    DocumentVersion.objects.filter(pk=version.pk).update(**fields)
    for name, value in fields.items():
        setattr(version, name, value)


def start(user, version: DocumentVersion) -> None:
    """Make the PDF of the viewer of a version (or take the original, if it is a PDF). Office
    documents start with the upload; the others, when their text is ready."""
    from .ingest import IngestError, ingest_payer

    engine = engine_for(version)
    if engine == "original":
        _update(version, view_pdf_path=version.original_path, view_pdf_status=DocumentVersion.ViewPdf.READY,
                view_pdf_engine=engine, view_pdf_error="")
        return
    if not engine or (engine == "chromium" and not version.text.strip()):
        return
    if engine == "libreoffice":
        data, params = storage.read_bytes(version.original_path), {"engine": engine, "filename": f"document.{version.extension}"}
    else:
        data, params = page_html(version).encode(), {"engine": engine}
    document = version.document
    try:
        # Nobody waits for it (a silent type): the review says how it went.
        job = governance.jobs().create(
            ingest_payer(user, document.collection), "document-render", title=t("PDF of «{0}»", document.title),
            params={"version": version.pk},
            parts=[PartSpec(kind="document.render", resource="pdf-render", input=data, units=len(data), params=params)])
        _update(version, render_job_id=job.id, view_pdf_status=DocumentVersion.ViewPdf.PENDING,
                view_pdf_engine=engine, view_pdf_error="")
    except (IngestError, JobRefused) as e:
        failed(version, e.message)


def done(version: DocumentVersion, pdf: bytes) -> None:
    """The PDF has arrived: it is kept with the version and, if its fragments exist already
    (published or being indexed), they are placed in it."""
    from . import locate

    if not pdf.startswith(b"%PDF"):
        failed(version, t("pdf-render did not give a PDF."))
        return
    relative = f"{storage.version_dir(version)}/view.pdf"
    storage.write(relative, pdf)
    _update(version, view_pdf_path=relative, view_pdf_status=DocumentVersion.ViewPdf.READY, view_pdf_error="")
    locate.place(version)


def failed(version: DocumentVersion, error: str) -> None:
    log.warning("no PDF for version %s: %s", version.pk, error)
    _update(version, view_pdf_status=DocumentVersion.ViewPdf.FAILED, view_pdf_error=error[:2000])


def again_on_publish(user, version: DocumentVersion) -> None:
    """A PDF printed from the text is printed again when the text was corrected after it."""
    if version.view_pdf_engine == "chromium" and version.corrected_markdown:
        start(user, version)
