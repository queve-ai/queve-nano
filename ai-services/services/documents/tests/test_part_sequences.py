"""The parts of the types of job of the documents, from the first to the last, with a worker that makes up its outputs
(jobs/tests/sequences.py): a batch of «Documentos» (each document apart, each part creating the next of its document,
docs/design/documents-service.md, 9.2), with the jobs it starts on the way (the PDF of the viewer of what is kept in
«Mis documentos», the DOI of the references); a document of an expert, uploaded and published (docs/design/
documents.md, 6.1); and the materials of a notebook (docs/design/notebooks.md, 8 and 9)."""

import json
from pathlib import Path

import pytest
from django.core.files.base import ContentFile

from documents import governance, ingest, notebooks
from documents.batch import order
from jobs.models import Job
from jobs.tests.sequences import Sequences

from .conftest import publish_markdown
from .conftest import features_on

pytestmark = pytest.mark.django_db
PDFS = Path(__file__).with_name("pdfs")


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


def jobs_of(sequences: Sequences) -> list:
    """Each job, in the order they were created: its type, its waves and how it ended."""
    return [(job.type, sequences.of(job), job.status) for job in Job.objects.order_by("created_at")]


@pytest.mark.parametrize("reading, reader", [("fast", "docling"), ("full", "ocr")])
def test_the_parts_of_a_batch_of_documents(world, gateway, settings, reading, reader):
    """A PDF of three pages in two stretches and a Markdown (taken as it is), with the summary, the card, the
    references, all the DOI, the Word and «Guardar»."""
    from .test_batch import pdf

    settings.JOBS_DOCUMENTS_PART_PAGES = 2
    order.create(governance.caller(world.project, world.student), [("articulo.pdf", pdf(3)), ("apuntes.md", b"# Apuntes\n\nEl protocolo TCP.\n")],
                 {"reading": reading, "summary": "true", "card": "true", "references": "true", "doi": "all",
                  "formats": "docx", "keep": "true"})
    sequences = Sequences()
    sequences.run()
    assert jobs_of(sequences) == [
        ("documents", [
            # The stretches of the PDF and its references; the Markdown, already converted: its Word and its summary.
            ("start", [("documents.pages", reader), ("documents.pages", reader), ("documents.references", "grobid"),
                       ("documents.formats", "cpu"), ("documents.ai", "llm-chat")]),
            # The PDF, once its last stretch is converted.
            ("documents.pages", [("documents.formats", "cpu"), ("documents.ai", "llm-chat")]),
            # Its own DOI, once it is converted and GROBID has read it.
            ("documents.references", [("documents.doi", "cpu")])], "completed"),
        # The PDF of the viewer of the Markdown kept in «Mis documentos» (the PDF is its own).
        ("document-render", [("start", [("document.render", "pdf-render")])], "completed"),
        # The DOI of the references, in a batch that follows it, once its last part (its own DOI) has ended.
        ("documents", [("documents.doi", [("documents.doi", "cpu")])], "completed"),
    ]


@pytest.mark.parametrize("name, original, expected", [
    # An office document: its PDF with LibreOffice at the same time as docling converts it.
    ("guia.docx", b"PK fake docx", [("document-render", "document.render", "pdf-render"),
                                    ("document-convert", "document.convert", "docling")]),
    # A scanned PDF: the full reading with the OCR service; the PDF is its own.
    ("acta.pdf", (PDFS / "scanned.pdf").read_bytes(), [("document-convert", "document.convert", "ocr")]),
    # A Markdown is taken as it is: its PDF is printed from its text with Chromium.
    ("apuntes.md", b"# Apuntes\n\nEl protocolo TCP garantiza la entrega ordenada.\n",
     [("document-render", "document.render", "pdf-render")]),
], ids=["docx", "scanned-pdf", "markdown"])
def test_the_parts_of_a_document_of_an_expert(world, collection, gateway, name, original, expected):
    from documents.models import DocumentVersion

    document = ingest.create_document(world.lead, collection, ContentFile(original, name=name))
    version = document.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    sequences = Sequences()
    sequences.run(start="upload")
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.REVIEW, version.error
    ingest.publish(world.lead, version)
    sequences.run(start="publish")
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.PUBLISHED, version.error
    assert jobs_of(sequences) == [(type_, [("upload", [(kind, resource)])], "completed")
                                  for type_, kind, resource in expected] + [
        ("document-index", [("publish", [("batch.run", "embedding")])], "completed")]


@pytest.fixture
def notebook(world, gateway):
    """A notebook of the owner, with a published source."""
    from documents.forms import NotebookForm

    form = NotebookForm({"name": "Física", "chat_goal": "default", "answer_length": "default", "model": "llm-chat"},
                        project=world.project)
    assert form.is_valid(), form.errors
    collection = notebooks.create(world.lead, world.project, form)
    publish_markdown(world.lead, collection, "Óptica", "# Óptica\n\nLa luz cambia de dirección al pasar de un medio "
                                                       "a otro: es la refracción.\n")
    return collection


def test_the_parts_of_a_material_of_a_notebook(world, notebook, settings):
    material = notebooks.request(world.lead, notebook, "flashcards")
    sequences = Sequences()
    sequences.run(chat=json.dumps({"title": "Óptica", "cards": [{"front": "¿Qué es la refracción?",
                                                                 "back": "El cambio de dirección [1]."}]}))
    job = Job.objects.get(pk=material.job_id)
    assert (job.type, sequences.of(job), job.status) == (
        "notebook-material", [("start", [("batch.run", settings.DOCUMENTS_NOTEBOOKS_MATERIALS_MODEL)])], "completed")


def test_the_parts_of_the_audio_overview_of_a_notebook(world, notebook, settings):
    """The script; then the notice that it is made with AI and each turn, with the voice of its presenter; then all of
    them joined."""
    material = notebooks.request(world.lead, notebook, "audio", {"format": "debate", "length": "short"})
    script = {"title": "La luz", "turns": [{"speaker": "A", "text": "Hola, hoy hablamos de la luz."},
                                           {"speaker": "B", "text": "¿Y qué es la refracción?"},
                                           {"speaker": "A", "text": "El cambio de dirección de la luz."}]}
    sequences = Sequences()
    sequences.run(chat=json.dumps(script))
    job = Job.objects.get(pk=material.job_id)
    assert (job.type, sequences.of(job), job.status) == ("notebook-audio", [
        ("start", [("batch.run", settings.DOCUMENTS_NOTEBOOKS_MATERIALS_MODEL)]),
        ("batch.run", [("speech.run", "tts")] * 4),
        ("speech.run", [("speech.merge", "cpu")])], "completed")
