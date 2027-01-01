"""Upload, conversion, review, publication through the queue of the jobs service, replacement and removal."""

import json
import socket

import pytest

from documents import ingest, storage
from documents.models import Chunk, DocumentVersion

from .conftest import FAKE_DOCLING, publish_markdown, run_queue, upload, zip_upload
from .conftest import INSTALLED

if INSTALLED:       # what of queve the tests marked in_queve look at
    from jobs.models import Job
    from notices.models import Notice

pytestmark = pytest.mark.django_db

TEXT = "# Tema 1\n\nEl protocolo TCP es fiable.\n\n# Tema 2\n\nUDP no garantiza la entrega.\n"


@pytest.mark.in_queve("its jobs in the real queue")
def test_markdown_is_published_through_the_jobs_service(world, collection, gateway):
    doc = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    version = doc.current_version
    assert version.status == DocumentVersion.Status.PUBLISHED and version.converter == "direct"
    chunks = list(Chunk.objects.filter(version=version).order_by("seq"))
    assert [c.anchor for c in chunks] == ["tema-1", "tema-2"] and all(c.embedded for c in chunks)
    job = Job.objects.get(pk=version.index_job_id)
    assert job.type == "document-index" and job.status == "completed"
    from ledger.models import DeferredUsage
    usage = DeferredUsage.objects.get(job_id=job.id)
    assert usage.model == "embedding" and usage.input_tokens > 0 and usage.project_slug == world.project.slug
    assert job.membership.user == world.lead and job.project == world.project
    assert Notice.objects.filter(user=world.lead, message__contains="publicado").exists()


@pytest.mark.in_queve("its jobs in the real queue")
def test_replacing_keeps_the_url_reuses_vectors_and_deletes_the_old_version(world, collection, gateway):
    doc = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    old = doc.current_version
    old_dir = storage.version_dir(old)
    assert storage.files_below(old_dir)
    version = ingest.add_version(world.lead, doc, upload("apuntes-v2.md", TEXT + "\n# Tema 3\n\nQUIC va sobre UDP.\n"))
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    ingest.publish(world.lead, version)
    version.refresh_from_db()
    parts = Job.objects.get(pk=version.index_job_id).parts.all()
    sent = sum(len(line["body"]["input"]) for p in parts
               for line in map(json.loads, storage_input(p).splitlines()))
    assert sent == 1   # only "Tema 3" changed
    run_queue()
    doc.refresh_from_db()
    assert doc.current_version == version and doc.slug == "apuntes"
    old.refresh_from_db()
    assert old.status == DocumentVersion.Status.SUPERSEDED and not Chunk.objects.filter(version=old).exists()
    assert not storage.files_below(old_dir)


def storage_input(part) -> str:
    from jobs.files import storage as job_storage
    return job_storage.read_bytes(part.input_path).decode()


def test_without_a_model_of_embeddings_it_is_published_and_found_by_its_words(world, collection, gateway, settings,
                                                                              django_capture_on_commit_callbacks):
    settings.DOCUMENTS_EMBEDDING_MODEL = ""
    with django_capture_on_commit_callbacks(execute=True):
        doc = ingest.create_document(world.lead, collection, upload("apuntes.md", TEXT))
    version = doc.versions.get()
    with django_capture_on_commit_callbacks(execute=True):
        ingest.publish(world.lead, version)
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.PUBLISHED and not version.index_job_id
    assert Chunk.objects.filter(version=version, embedded=False).count() == 2
    # With one, when it is published again, they get their vectors.
    settings.DOCUMENTS_EMBEDDING_MODEL = "embedding"
    ingest.publish(world.lead, version)
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.INDEXING and version.index_job_id


def test_republishing_an_unchanged_text_needs_no_job(world, collection, gateway, django_capture_on_commit_callbacks):
    doc = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    version = ingest.add_version(world.lead, doc, upload("same.md", TEXT))
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    with django_capture_on_commit_callbacks(execute=True):
        ingest.publish(world.lead, version)
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.PUBLISHED and not version.index_job_id


def test_correction_is_kept_and_indexed(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("a.md", TEXT), title="A")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    ingest.save_correction(world.lead, version, TEXT.replace("fiable", "fiable y ordenado"))
    version.refresh_from_db()
    assert "ordenado" in version.text and "ordenado" not in version.markdown
    ingest.publish(world.lead, version)
    run_queue()
    assert Chunk.objects.filter(version=version, text__contains="ordenado").exists()


@pytest.mark.in_queve("its jobs in the real queue")
def test_other_formats_go_to_docling_in_a_deferred_job(world, collection, gateway):
    collection.describe_figures = True
    collection.save()
    doc = ingest.create_document(world.lead, collection, upload("guia.pdf", b"%PDF-1.4 fake"), title="Guía")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    job = Job.objects.get(pk=version.convert_job_id)
    part = job.parts.get()
    assert job.type == "document-convert" and part.kind == "document.convert" and part.resource == "docling"
    assert part.params["describe_figures"] is True and part.params["filename"] == "document.pdf"
    run_queue()
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.REVIEW and version.pages == 2
    assert "<!-- page 2 -->" in version.markdown and version.converter == "docling"
    assert Notice.objects.filter(user=world.lead, message__contains="lista para revisar").exists()


@pytest.mark.in_queve("its jobs in the real queue")
def test_a_pdf_with_many_figures_has_them_described_if_the_model_sees_images(world, collection, gateway, monkeypatch,
                                                                             settings):
    """Slides: what is only in their figures (a diagram, a list of logos) was lost, and who uploads them does not
    know that the expert has an option for it."""
    from documents import analysis

    pictures = {"images": 30}
    monkeypatch.setattr(analysis, "analyse", lambda name, data: analysis.Analysis(
        name=name, kind="pdf", size=len(data), sha256="", pages=20, images=pictures["images"]))
    settings.CHAT_PROCESSOR_VISION = {collection.model}

    def params(name):
        doc = ingest.create_document(world.lead, collection, upload(name, b"%PDF-1.4 fake"), title=name)
        version = doc.versions.get()
        ingest.start_conversion(world.lead, version.pk)
        version.refresh_from_db()
        return Job.objects.get(pk=version.convert_job_id).parts.get().params

    # In queve, by the exact name of the model that its alias has now (jobs/queue/new_parts.py, pinned_figures).
    assert params("tema1.pdf")["describe_figures"] is True
    assert params("tema1.pdf")["figures_model"] in (collection.model, "qwen3.6-35b-a3b")
    pictures["images"] = 3
    assert params("reglamento.pdf")["describe_figures"] is False
    pictures["images"] = 30
    settings.CHAT_PROCESSOR_VISION = set()
    assert params("tema2.pdf")["describe_figures"] is False
    # The model of the expert only reads text: that of the figures describes them.
    settings.CHAT_PROCESSOR_VISION = {settings.DOCUMENTS_FIGURES_MODEL}
    collection.model = settings.DOCUMENTS_DEFAULT_MODEL
    collection.save()
    assert settings.DOCUMENTS_DEFAULT_MODEL != settings.DOCUMENTS_FIGURES_MODEL
    assert params("tema4.pdf")["figures_model"] in (settings.DOCUMENTS_FIGURES_MODEL, "qwen3.6-35b-a3b")
    settings.DOCUMENTS_DESCRIBE_FIGURES_AUTO = False
    assert params("tema3.pdf")["describe_figures"] is False


@pytest.mark.in_queve("its jobs and notices in the real queue")
def test_a_failed_conversion_is_reported(world, collection, gateway):
    doc = ingest.create_document(world.lead, collection, upload("guia.docx", b"PK fake"), title="Guía")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    Job.objects.filter(pk=version.convert_job_id).update(status="failed", error="docling no responde")
    assert ingest.sync_versions() == 1
    version.refresh_from_db()
    assert version.status == DocumentVersion.Status.FAILED and "docling" in version.error


def test_zip_with_markdown_and_images(world, collection, gateway, objects_store):
    z = zip_upload("tema.zip", {"tema/tema.md": "# Tema\n\n![red](img/red.png)\n\nTexto.", "tema/img/red.png": b"PNG",
                                "tema/../../evil.png": b"x"})
    doc = ingest.create_document(world.lead, collection, z, title="Tema")
    version = doc.versions.get()
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    assert version.status == "review" and storage.read_bytes(f"{version.assets_dir}/img/red.png") == b"PNG"
    assert not [p for p in objects_store.rglob("evil.png")]


def test_limits_and_formats(world, collection, settings):
    settings.DOCUMENTS_MAX_FILE_BYTES = 10
    with pytest.raises(ingest.IngestError, match="máximo"):
        ingest.create_document(world.lead, collection, upload("big.md", "x" * 11))
    settings.DOCUMENTS_MAX_FILE_BYTES = 1000
    settings.DOCUMENTS_MAX_COLLECTION_BYTES = 15
    ingest.create_document(world.lead, collection, upload("a.md", "x" * 10))
    with pytest.raises(ingest.IngestError, match="El experto superaría"):
        ingest.create_document(world.lead, collection, upload("b.md", "x" * 10))
    with pytest.raises(ingest.IngestError, match="Formato"):
        ingest.create_document(world.lead, collection, upload("virus.exe", "x"))


def test_import_refuses_private_addresses(world, collection):
    for url in ("http://127.0.0.1/x.html", "http://localhost:8000/", "http://10.0.0.5/a.pdf", "file:///etc/passwd"):
        with pytest.raises(ingest.IngestError):
            ingest.import_url(world.lead, collection, url)


def test_import_checks_every_address_of_the_name(monkeypatch):
    """What the import of a page checks of its address: that every one of the name is public; otherwise, or if it cannot be
    read, a message for the person. And it goes to one of those checked."""
    names = {"public.example": ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"],
             "mixed.example": ["93.184.216.34", "10.0.0.5"], "multicast.example": ["224.0.1.1"], "six.example": ["::1"]}

    def getaddrinfo(host, port, *args, **kwargs):
        if host not in names:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0)) for ip in names[host]]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    assert ingest._public("http://public.example/a?b=c").url == "http://93.184.216.34/a?b=c"
    for host in ("mixed.example", "six.example", "multicast.example"):
        with pytest.raises(ingest.IngestError, match="^Solo se pueden importar páginas públicas de Internet.$"):
            ingest.fetch(f"https://{host}/")
    with pytest.raises(ingest.IngestError, match="^No se encuentra el servidor «nowhere.example».$"):
        ingest.fetch("https://nowhere.example/")
    for url in ("https://[x", "ftp://public.example/", "https://u:p@public.example/"):
        with pytest.raises(ingest.IngestError, match="^La dirección debe empezar por"):
            ingest.fetch(url)


def test_removing_a_document_deletes_its_files_and_fragments(world, collection, gateway):
    doc = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    directory = storage.version_dir(doc.current_version)
    ingest.remove_document(world.lead, doc)
    assert not storage.files_below(directory) and not Chunk.objects.exists()


def test_deleting_a_collection_deletes_its_files(world, collection, gateway):
    """Collections also go with their project when the retention of the portal deletes it (cascade)."""
    publish_markdown(world.lead, collection, "Apuntes", TEXT)
    from documents.sdk import service

    base = f"c{collection.pk}"
    assert storage.files_below(base)
    project = collection.project_id
    collection.delete()
    assert not list(service.files.raw.list(f"projects/{project}/{base}/"))


def test_docling_conversion_is_normalised_for_norms(world, collection, gateway):
    collection.template = "norms"
    collection.save()
    version_doc = ingest.create_document(world.lead, collection, upload("n.pdf", b"%PDF"), title="Norma")
    version = version_doc.versions.get()
    ingest.conversion_done(version, {"markdown": "# Norma\n\nArtículo 1. Objeto\n\nRegula.", "converter": "docling"})
    version.refresh_from_db()
    assert "##### Artículo 1. Objeto" in version.markdown
    assert FAKE_DOCLING  # the fake of the queue is used by the other tests
