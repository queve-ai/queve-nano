"""The PDF of the viewer (documents/render.py) and where each fragment is in it (documents/locate.py),
with real PDFs (tests/pdfs/): columns.pdf, printed by Gotenberg from columns.html (two columns,
automatic hyphenation and a table), and scanned.pdf, the same page as an image, without text."""

import json
from pathlib import Path

import pytest

from documents import ingest, locate
from documents.models import Chunk, Collection, DocumentVersion

from .conftest import fake_vector, upload
from .conftest import feature_off, features_on
from .conftest import INSTALLED

if INSTALLED:       # what of queve the tests marked in_queve look at
    from jobs.models import Job

pytestmark = pytest.mark.django_db
PDFS = Path(__file__).with_name("pdfs")
MARKDOWN = """# Normativa de trabajos de fin de grado

## Artículo 1. Convocatorias

Los estudiantes disponen de dos convocatorias por curso académico para la defensa del trabajo de fin de grado, siempre que hayan superado previamente la totalidad de los créditos restantes de la titulación correspondiente.

## Artículo 2. Tribunal

El tribunal evaluador estará compuesto por tres profesores doctores del departamento responsable, nombrados por la comisión académica de la escuela con una antelación mínima de quince días naturales.

## Artículo 3. Depósito

El depósito de la memoria se realizará electrónicamente a través de la sede institucional, acompañado de la autorización expresa del tutor académico y de la declaración de originalidad firmada por el estudiante.

## Artículo 4. Plazos

| Convocatoria | Depósito | Defensa |
|---|---|---|
| Ordinaria | Hasta el 15 de junio | Del 1 al 15 de julio |
| Extraordinaria | Hasta el 1 de septiembre | Del 10 al 25 de septiembre |
"""


@pytest.fixture(autouse=True)
def small_chunks(settings):
    settings.DOCUMENTS_CHUNK_TARGET = 150
    settings.DOCUMENTS_CHUNK_MAX = 400
    features_on(settings)


def run(converted: str = MARKDOWN, layout: dict | None = None, pdf: bytes | None = None, fail_render: bool = False,
        elements: dict | None = None):
    """The worker of the services VM, with docling, pdf-render and the embeddings fake."""
    from jobs.files import storage as job_storage
    from jobs.models import Worker
    from jobs.queue import claiming, part_life, undelivered

    worker, _ = Worker.objects.get_or_create(name="test-render", defaults={"kind": "service", "slots": [
        {"name": s, "resource": s, "server": "local", "day": 4, "night": 4} for s in ("embedding", "docling", "pdf-render")]})
    while (part := claiming.claim(worker)) is not None:
        data = job_storage.read_bytes(part.input_path)
        if part.kind == "batch.run":
            out = []
            for raw in data.decode().splitlines():
                line = json.loads(raw)
                out.append(json.dumps({"custom_id": line["custom_id"], "response": {"status_code": 200, "body": {
                    "data": [{"index": i, "embedding": fake_vector(t)} for i, t in enumerate(line["body"]["input"])]}}}))
            part_life.complete(worker, part.pk, ("\n".join(out) + "\n").encode(), {"input_tokens": 10})
        elif part.kind == "document.convert":
            result = {"markdown": converted, "errors": [], **({"layout": layout} if layout else {}),
                      **({"elements": elements} if elements else {})}
            part_life.complete(worker, part.pk, json.dumps(result).encode(), {})
        elif part.kind == "document.render":
            if fail_render:
                part_life.fail(worker, part.pk, "LibreOffice could not open it", retryable=False)
            else:
                part_life.complete(worker, part.pk, pdf or (PDFS / "columns.pdf").read_bytes(), {"bytes": 1})
    undelivered.deliver_events()


def publish(user, version):
    ingest.publish(user, version)
    run()
    version.refresh_from_db()
    return version


@pytest.mark.in_queve("its jobs in the real queue")
def test_a_markdown_is_printed_with_chromium_and_its_fragments_are_placed(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("normativa.md", MARKDOWN), title="Normativa",
                                 source_url="https://www.example.org/normativa")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    assert version.view_pdf_status == "pending" and version.view_pdf_engine == "chromium"
    job = Job.objects.get(pk=version.render_job_id)
    part = job.parts.get()
    from jobs.files import storage as job_storage

    page = job_storage.read_bytes(part.input_path).decode()
    assert (job.type, part.resource, part.params) == ("document-render", "pdf-render", {"engine": "chromium"})
    assert "Fuente oficial: <a href=\"https://www.example.org/normativa\">" in page and "<h2" in page and "@page" in page
    run()
    version.refresh_from_db()
    assert version.has_view_pdf and version.view_pdf_path.endswith("/view.pdf")
    version = publish(world.lead, version)
    chunks = list(Chunk.objects.filter(version=version).order_by("seq"))
    assert len(chunks) >= 4 and version.located_at
    assert all(c.boxes and len(c.boxes[0]) == 5 and c.boxes[0][0] == 1 for c in chunks), [c.boxes for c in chunks]
    # The fragment with the word broken at the end of a line ("pre‐viamente") spans several lines.
    first = next(c for c in chunks if "previamente" in c.text)
    assert len(first.boxes) >= 3 and all(0 <= v <= 1 for box in first.boxes for v in box[1:])
    # The second column is to the right of the first.
    tribunal = next(c for c in chunks if "tribunal evaluador" in c.text)
    deposit = next(c for c in chunks if "memoria" in c.text)
    assert deposit.boxes[0][1] > first.boxes[0][1] + 0.3 or tribunal.boxes[0][1] > first.boxes[0][1] + 0.3
    # The table, too.
    table = next(c for c in chunks if "Extraordinaria" in c.text)
    assert table.boxes and table.boxes[0][2] > deposit.boxes[-1][2]


@pytest.mark.in_queve("what the documents read of the settings of the Distribution (JOBS_DOCUMENTS_*)")
def test_a_pdf_is_its_own_pdf_and_a_corrected_block_takes_the_page_of_its_neighbour(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("normativa.pdf", (PDFS / "columns.pdf").read_bytes()))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    assert version.has_view_pdf and version.view_pdf_path == version.original_path and version.view_pdf_engine == "original"
    assert not version.render_job_id
    run()
    version.refresh_from_db()
    corrected = MARKDOWN.replace("## Artículo 3.", "Un párrafo añadido a mano en la revisión, que no está en el PDF original.\n\n## Artículo 3.")
    ingest.save_correction(world.lead, version, corrected)
    version.refresh_from_db()
    version = publish(world.lead, version)
    assert not version.render_job_id   # a PDF is never printed again
    added = Chunk.objects.get(version=version, text__contains="añadido a mano")
    assert added.boxes == [[1]]


@pytest.mark.in_queve("its jobs in the real queue")
def test_a_scanned_pdf_is_placed_with_the_provenance_of_docling(world, collection, gateway, settings):
    from documents import storage

    feature_off(settings, "ocr")     # read by docling, not by the OCR service

    doc = ingest.create_document(world.lead, collection, upload("escaneado.pdf", (PDFS / "scanned.pdf").read_bytes()))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    part = Job.objects.get(type="document-convert").parts.get()
    assert part.params["layout"] is True
    layout = {"pages": {"1": [595.0, 842.0]}, "items": [
        ["Artículo 2. Tribunal", 1, 300.0, 120.0, 520.0, 135.0],
        ["El tribunal evaluador estará compuesto por tres profesores doctores del departamento responsable, nombrados "
         "por la comisión académica de la escuela con una antelación mínima de quince días naturales.",
         1, 300.0, 140.0, 520.0, 230.0]]}
    run(layout=layout)
    version.refresh_from_db()
    assert storage.exists(f"{storage.version_dir(version)}/layout.json")
    with storage.local(version.view_pdf_path) as pdf:
        assert locate.pdf_map(pdf).joined == ""
    version = publish(world.lead, version)
    tribunal = Chunk.objects.get(version=version, text__contains="tribunal evaluador")
    assert tribunal.boxes == [[1, 0.5042, 0.1663, 0.8739, 0.2732]]


@pytest.mark.in_queve("its jobs in the real queue")
def test_an_office_document_starts_its_pdf_with_the_upload_and_a_failure_does_not_stop_it(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("normativa.docx", b"PK fake docx"))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    assert version.view_pdf_engine == "libreoffice" and version.view_pdf_status == "pending"
    part = Job.objects.get(pk=version.render_job_id).parts.get()
    assert part.params == {"engine": "libreoffice", "filename": "document.docx"}
    run(fail_render=True)
    ingest.sync_versions()
    version.refresh_from_db()
    assert version.view_pdf_status == "failed" and version.view_pdf_error
    assert version.status == "review"
    version = publish(world.lead, version)
    assert version.status == "published" and not Chunk.objects.filter(version=version).exclude(boxes=[]).exists()


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_a_text_corrected_after_its_pdf_is_printed_again_on_publish(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("normativa.md", MARKDOWN), title="Normativa")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    run()
    version.refresh_from_db()
    first = version.render_job_id
    ingest.save_correction(world.lead, version, MARKDOWN + "\nUna nota más.\n")
    version.refresh_from_db()
    ingest.publish(world.lead, version)
    version.refresh_from_db()
    assert version.render_job_id != first and version.view_pdf_status == "pending"


def test_find_in_order_and_by_its_ends():
    joined = "unodostresunodostrescuatro"
    assert locate.find(joined, "unodostres", 0) == (0, 10)
    assert locate.find(joined, "unodostres", 5) == (10, 20)
    assert locate.find(joined, "nada", 0) is None
    # A fragment with something in the middle that the PDF does not have: from its start to its end.
    key = "".join(f"w{i}" for i in range(40))
    assert locate.find("xx" + key[:60] + "zzz" + key[60:] + "yy", key, 0) == (2, 2 + len(key) + 3)


# The PDF of the viewer, with Range

def pdf_document(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("normativa.pdf", (PDFS / "columns.pdf").read_bytes()),
                                 title="Normativa")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    run()
    version.refresh_from_db()
    publish(world.lead, version)
    return doc


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")


@pytest.mark.in_queve("what the documents read of the settings of the Distribution (JOBS_DOCUMENTS_*)")
def test_the_pdf_with_range_for_who_can_read_it(client, world, collection, gateway):
    """The PDF of a document, in the API (its pages only show the app, documents/pages.py)."""
    doc = pdf_document(world, collection, gateway)
    pdf = f"/api/queve/v1/experts/{collection.slug}/documents/{doc.pk}/pdf"
    size = (PDFS / "columns.pdf").stat().st_size
    assert client.get(pdf).status_code == 404
    login(client, world.student)
    r = client.get(pdf)
    assert r.status_code == 200 and r["Accept-Ranges"] == "bytes" and r["Content-Type"] == "application/pdf"
    assert b"".join(r.streaming_content).startswith(b"%PDF") and r["Content-Disposition"].startswith("inline")
    r = client.get(pdf, HTTP_RANGE="bytes=0-99")
    assert r.status_code == 206 and r["Content-Range"] == f"bytes 0-99/{size}" and len(b"".join(r.streaming_content)) == 100
    r = client.get(pdf, HTTP_RANGE="bytes=-10")
    assert r.status_code == 206 and r["Content-Range"] == f"bytes {size - 10}-{size - 1}/{size}"
    assert client.get(pdf, HTTP_RANGE=f"bytes={size}-").status_code == 416
    r = client.get(pdf + "?download=1")
    assert r["Content-Disposition"].startswith("attachment") and 'filename="normativa.pdf"' in r["Content-Disposition"]
    Collection.objects.filter(pk=collection.pk).update(allow_download=False)
    assert client.get(pdf + "?download=1").status_code == 404
    assert client.get(pdf).status_code == 200
    login(client, world.other_student)
    assert client.get(pdf).status_code == 404
    # The fragment says where it is.
    login(client, world.student)
    chunk = Chunk.objects.filter(document__slug="normativa").exclude(boxes=[]).first()
    document = chunk.document_id
    data = client.get(f"/api/queve/v1/experts/{collection.slug}/documents/{document}/chunks/{chunk.pk}").json()
    assert data["boxes"] == chunk.boxes and data["boxes"][0][0] == 1
    # The app reads it from the API, with Range too.
    r = client.get(f"/api/queve/v1/experts/{collection.slug}/documents/{document}/pdf", HTTP_RANGE="bytes=0-99")
    assert r.status_code == 206 and r["Content-Range"] == f"bytes 0-99/{size}"
    # The review sees the PDF of any version.
    login(client, world.lead)
    v = DocumentVersion.objects.get(document__slug="normativa")
    version_pdf = f"/api/queve/v1/experts/{collection.slug}/documents/{document}/versions/{v.number}/pdf"
    assert client.get(version_pdf, HTTP_RANGE="bytes=0-3").status_code == 206
    login(client, world.student)
    assert client.get(version_pdf).status_code == 403


@pytest.mark.in_queve("what the documents read of the settings of the Distribution (JOBS_DOCUMENTS_*)")
def test_the_signed_link_of_the_pdf_opens_for_a_member_without_the_token(client, world, collection, gateway):
    """pdf.js asks for the PDF of the viewer by itself, with the link that the list of the documents gives (signed for
    the person: callers.signed_link), without the header."""
    from django.test import Client

    doc = pdf_document(world, collection, gateway)
    login(client, world.student)
    listed = client.get(f"/api/queve/v1/experts/{collection.slug}/documents").json()["data"]
    link = next(d for d in listed if d["id"] == doc.pk)["pdf"]
    assert "?access=" in link, link
    r = Client().get(link, HTTP_RANGE="bytes=0-99")
    assert r.status_code == 206, r.content[:300]


@pytest.mark.in_queve("what the documents read of the settings of the Distribution (JOBS_DOCUMENTS_*)")
def test_the_pdf_with_the_documents_off(client, world, collection, gateway, settings):
    pdf_document(world, collection, gateway)
    feature_off(settings, "documents")
    login(client, world.student)
    doc = Collection.objects.get(pk=collection.pk).documents.get(slug="normativa")
    assert client.get(f"/api/queve/v1/experts/{collection.slug}/documents/{doc.pk}/pdf").status_code == 404


@pytest.mark.in_queve("its jobs in the real queue")
def test_the_command_makes_the_pdfs_of_what_is_published(world, collection, gateway):
    from django.core.management import call_command

    doc = ingest.create_document(world.lead, collection, upload("normativa.md", MARKDOWN), title="Normativa")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    Job.objects.filter(type="document-render").delete()
    DocumentVersion.objects.filter(pk=version.pk).update(view_pdf_status="", render_job_id="", view_pdf_engine="")
    run()
    version.refresh_from_db()
    publish(world.lead, version)
    assert not Chunk.objects.filter(version=version).exclude(boxes=[]).exists()
    call_command("documents_render")
    run()
    version.refresh_from_db()
    assert version.has_view_pdf and Chunk.objects.filter(version=version).exclude(boxes=[]).exists()


# -- The elements of the conversion (docs/design/documents.md, 4.6) ---------------------------------------------

TRIBUNAL = ("El tribunal evaluador estará compuesto por tres profesores doctores del departamento responsable, nombrados "
            "por la comisión académica de la escuela con una antelación mínima de quince días naturales.")
# As the worker gives them (gpu-services/conversion/executor/convert.py, elements): in points from the top left corner.
ELEMENTS = {"pages": {"1": [595.0, 842.0]}, "items": [
    {"ref": "texts-0", "label": "section_header", "text": "Normativa de trabajos de fin de grado"},
    {"ref": "texts-3", "label": "section_header", "text": "Artículo 2. Tribunal"},
    {"ref": "texts-4", "label": "text", "text": TRIBUNAL},
    {"ref": "pictures-0", "label": "picture", "text": "", "page": 1, "box": [59.5, 701.0, 178.5, 784.0]},
    {"ref": "texts-9", "label": "text", "text": "Un párrafo que docling leyó y que no está en el texto del PDF."}]}


def expected_boxes(pdf: Path, text: str) -> list:
    found = locate.pdf_map(pdf)
    return locate.boxes_of(found, locate.find(found.joined, locate.normal(text), 0))


def tribunal_anchor() -> str:
    from documents import textproc

    return next(h.anchor for h in textproc.headings(MARKDOWN) if h.title.startswith("Artículo 2"))


@pytest.mark.in_queve("its jobs in the real queue")
def test_the_elements_of_a_pdf_are_placed_when_it_is_converted(world, collection, gateway):
    from documents import storage

    doc = ingest.create_document(world.lead, collection, upload("normativa.pdf", (PDFS / "columns.pdf").read_bytes()))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    assert Job.objects.get(type="document-convert").parts.get().params["elements"] is True
    run(elements=ELEMENTS)
    version.refresh_from_db()
    assert storage.exists(f"{storage.version_dir(version)}/{locate.ELEMENTS}")
    # Before publishing it: its PDF is the original.
    tribunal = locate.element(version, "texts-4")
    assert tribunal["boxes"] == expected_boxes(PDFS / "columns.pdf", TRIBUNAL) and tribunal["page"] == 1
    assert tribunal["anchor"] == tribunal_anchor() and tribunal["label"] == "text" and tribunal["text"] == TRIBUNAL
    from documents import textproc
    assert locate.element(version, "texts-0")["anchor"] == textproc.headings(MARKDOWN)[0].anchor   # a heading: its own
    # A picture, without text: the box of docling, as a fraction of the page.
    assert locate.element(version, "pictures-0")["boxes"] == [[1, 0.1, 0.8325, 0.3, 0.9311]]
    # What is not in the text of the PDF: the page of its neighbour.
    assert locate.element(version, "texts-9")["boxes"] == [[1]] and locate.element(version, "texts-9")["page"] == 1
    assert locate.element(version, "texts-77") is None


@pytest.mark.in_queve("what the documents read of the settings of the Distribution (JOBS_DOCUMENTS_*)")
def test_the_element_where_a_cited_fragment_starts(world, collection, gateway):
    """A fragment that the file search of the chat cites (docs/design/chat-processor.md, 6.2): the element where it
    starts, with the Markdown, the marks of queve and the cuts of the search."""
    doc = ingest.create_document(world.lead, collection, upload("normativa.pdf", (PDFS / "columns.pdf").read_bytes()))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    run(elements=ELEMENTS)
    version.refresh_from_db()
    # The heading and its paragraph: the heading, which comes first in the fragment.
    assert locate.cited_element(version, f"## Artículo 2. Tribunal\n\n{TRIBUNAL}\n\n<!-- queve: duda: x -->") == "texts-3"
    # From the middle of a paragraph (a cut of the search) to the next one: where it starts.
    assert locate.cited_element(version, TRIBUNAL[40:] + "\n\nUn párrafo que docling leyó y que no está en el texto del PDF.") \
        == "texts-4"
    # Inside a long paragraph: that one; after a stretch that is in no element (the end of another one): the same.
    assert locate.cited_element(version, TRIBUNAL[20:120]) == "texts-4"
    assert locate.cited_element(version, "Según el texto: " + TRIBUNAL[10:]) == "texts-4"
    assert locate.cited_element(version, "Según el otro: docling leyó y que no está en el texto del PDF.") == "texts-9"
    # A whole paragraph after the note of queve at the start of its text: that one.
    assert locate.cited_element(version, "*Normativa* (texto leído con la lectura completa).\n\n"
                                         "Un párrafo que docling leyó y que no está en el texto del PDF.") == "texts-9"
    assert locate.cited_element(version, "Nada de esto está en el documento, ni de lejos.") == ""
    assert locate.cited_element(version, "") == ""


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_the_elements_of_an_office_document_are_placed_when_its_pdf_arrives(world, collection, gateway):
    from documents import storage

    doc = ingest.create_document(world.lead, collection, upload("normativa.docx", b"PK fake docx"))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    # A Word document has no pages in docling: only the texts, which are found in the PDF that LibreOffice prints.
    word = {"pages": {}, "items": [{k: v for k, v in item.items() if k not in ("page", "box")} for item in ELEMENTS["items"]]}
    run(elements=word)
    version.refresh_from_db()
    assert version.has_view_pdf and version.view_pdf_path != version.original_path
    tribunal = locate.element(version, "texts-4")
    with storage.local(version.view_pdf_path) as pdf:
        assert tribunal["boxes"] == expected_boxes(pdf, TRIBUNAL)
    assert locate.element(version, "pictures-0")["boxes"] == [[1]]      # its box was of a page that is not this one


@pytest.mark.in_queve("its jobs in the real queue")
def test_an_element_by_the_api(client, world, collection, gateway):
    from tests.openapi import Conformance

    conformance = Conformance()
    doc = ingest.create_document(world.lead, collection, upload("normativa.pdf", (PDFS / "columns.pdf").read_bytes()))
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    run(elements=ELEMENTS)
    version.refresh_from_db()
    publish(world.lead, version)
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    for family in ("experts", "collections"):
        path = f"/api/queve/v1/{family}/{collection.slug}/documents/{doc.pk}/elements/texts-4"
        response = client.get(path)
        conformance.check("GET", path, response)
        assert response.json() == {"id": "texts-4", "document_id": doc.pk, "label": "text", "anchor": tribunal_anchor(),
                                   "page": 1, "text": TRIBUNAL, "boxes": expected_boxes(PDFS / "columns.pdf", TRIBUNAL)}
        missing = client.get(path.replace("texts-4", "texts-77"))
        conformance.check("GET", path, missing)
        assert missing.status_code == 404 and missing.json()["error"]["message"] == "Ese elemento no existe."
    client.force_login(world.other_student, backend="accounts.auth.KeycloakBackend")
    assert client.get(f"/api/queve/v1/experts/{collection.slug}/documents/{doc.pk}/elements/texts-4").status_code == 404
