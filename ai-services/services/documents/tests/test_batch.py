"""The AI service «Documentos» (documents/batch/; docs/design/documents-service.md) in the real queue of queve (its
rules without it, alone: test_batch_rules.py): a batch with each document apart in the queue, kept in «Mis documentos» and in a ZIP, what fails without
stopping the batch, the stretches of a long PDF, what was already converted, the limits and the API of the jobs."""

import csv
import io
import json
import zipfile
from pathlib import Path

import pytest

from documents import access, storage
from documents.batch import order, result, state
from documents.models import Document, DocumentVersion, DoiLookup
from jobs.files import storage as job_storage
from jobs.models import Job, Part, Worker
from jobs.queue import claiming, job_end, notices, part_life, undelivered
from ledger.models import DeferredUsage
from notices.models import Notice
from projects.models import Membership
from documents.governance import JobRefused as JobError
from .conftest import feature_off, features_on

pytestmark = pytest.mark.django_db
PDFS = Path(__file__).with_name("pdfs")
PNG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
NOTES = "# Apuntes de redes\n\nEl protocolo TCP garantiza la entrega ordenada.\n"


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


def membership(world, user=None):
    """Who orders a batch (governance.Caller): a member of the project, by the web."""
    from documents import governance

    return governance.caller(world.project, user or world.student)


def ordered(found):
    """A batch ordered by the SDK (governance.Job), as the model of the jobs, to look at its parts;
    an estimate, as it is."""
    return found if isinstance(found, dict) else Job.objects.get(pk=found.id)


def create(*args, **kwargs):
    return ordered(order.create(*args, **kwargs))


def again_(*args, **kwargs):
    return ordered(order.again(*args, **kwargs))


def pdf(pages: int) -> bytes:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument.new()
    for _ in range(pages):
        document.new_page(595, 842)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def conversion(n: int, page: int = 1) -> dict:
    """What docling answers for a document (or a stretch), with a figure, a formula that does not close and a table
    that does not add up."""
    md = (f"# Documento {n}\n\nTexto del documento {n}, en su página {page}.<!-- page-break -->## Resultados\n\n"
          f"![Image](data:image/png;base64,{PNG})\n\nFigura 1. Un gráfico.\n\n$$\\frac{{a}}{{b$$\n\n"
          "| a | b |\n|---|---|\n| 1 | 2 | 3 |\n")
    return {"markdown": md, "errors": [], "elements": {"pages": {str(page): [595.0, 842.0]}, "items": [
        {"ref": "texts-0", "label": "section_header", "text": f"Documento {n}"},
        {"ref": "texts-1", "label": "text", "text": f"Texto del documento {n}, en su página {page}."}]}}


CARD = {"objetivo": {"valor": "Medir la entrega", "pagina": 1}, "metodo": {"valor": "Experimentos", "pagina": 2}}


def grobid(n: int) -> dict:
    """What GROBID finds in document n: a reference that every document cites, one of its own and, the second, the
    first document of the batch."""
    shared = {"id": "b0", "mentions": 2, "title": "TCP congestion control", "year": 1988, "container": "SIGCOMM CCR",
              "authors": [{"family": "Jacobson", "given": "V"}], "doi": "10.1145/52325.52356"}
    own = {"id": "b1", "mentions": 1, "title": f"Una referencia solo del documento {n}", "year": 2020,
           "authors": [{"family": f"Autor{n}", "given": "A"}]}
    header = {"title": f"Documento {n}", "year": 2026, "authors": [{"family": "Smith", "given": "Ana"}],
              "container": "Journal of Networks", "abstract": "Un resumen del autor."}
    if n == 1:
        header["doi"] = "10.1234/jn.2026.1"
    references = [shared, own]
    if n == 2:
        references.append({"id": "b2", "title": "Documento 1", "year": 2026, "doi": "10.1234/JN.2026.1",
                           "authors": [{"family": "Smith", "given": "Ana"}]})
    return {"header": header, "references": references}


def run(fail: set[int] | None = None, ai_fail: set[int] | None = None, fallback: set[int] | None = None,
        refs_fail: set[int] | None = None, doi: dict | None = None) -> None:
    """The worker of the services VM, with docling, the model of the chat, GROBID and Crossref fake (`doi`: what is
    found, by DOI or by title)."""
    worker, _ = Worker.objects.get_or_create(name="test-batch", defaults={"kind": "service", "slots": [
        {"name": s, "resource": s, "server": "local", "day": 8, "night": 8}
        for s in ("docling", "llm-chat", "grobid", "cpu", "ocr")]})
    while (part := claiming.claim(worker)) is not None:
        n = part.params.get("n")
        if part.kind == "documents.references":
            if n in (refs_fail or set()):
                part_life.fail(worker, part.pk, "Permanent: GROBID could not read the PDF", retryable=False)
            else:
                part_life.complete(worker, part.pk, json.dumps(grobid(n)).encode(), {"references": 2})
            continue
        if part.kind == "documents.formats":
            with zipfile.ZipFile(io.BytesIO(job_storage.read_bytes(part.input_path))) as given:
                md = given.read("document.md").decode()
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                for fmt in part.params["formats"]:
                    z.writestr(f"document.{fmt}", f"{fmt} de: {md}")
            part_life.complete(worker, part.pk, out.getvalue(), {"formats": len(part.params["formats"])})
            continue
        if part.kind == "documents.doi":
            queries = json.loads(job_storage.read_bytes(part.input_path))["queries"]
            found = {q["key"]: (doi or {}).get(q.get("doi") or q.get("title"), {}) for q in queries}
            part_life.complete(worker, part.pk, json.dumps({"results": found}).encode(), {"queries": len(queries)})
            continue
        if part.kind == "documents.pages":
            if n in (fail or set()):
                part_life.fail(worker, part.pk, "la página 14 no se pudo leer", retryable=False)
                continue
            page = (part.params.get("page_range") or [1])[0]
            data, usage = conversion(n, page), {"pages": 2}
            if part.params.get("describe_figures"):
                usage["images"] = 1
            if n in (fallback or set()):
                data["fallback"], usage["reading"] = "La lectura completa no ha estado disponible.", "fast"
            # What the executor of the conversion charges (convert.py, priced): the price of the reading it did.
            reading = usage.get("reading") or part.params.get("reading") or "fast"
            usage.update(price=part.params["prices"][reading], billed_pages=usage["pages"])
            part_life.complete(worker, part.pk, json.dumps(data).encode(), usage)
        elif part.kind == "documents.ai":
            if n in (ai_fail or set()):
                part_life.fail(worker, part.pk, "tiempo agotado", retryable=False)
                continue
            result = {}
            if part.params.get("summary"):
                result["summary"] = f"El documento {n} trata de redes (pág. 1).\n\n- Una parte."
            if part.params.get("card"):
                result["card"] = CARD
            part_life.complete(worker, part.pk, json.dumps(result).encode(), {"input_tokens": 1000, "output_tokens": 100})
    undelivered.deliver_events()


def zip_of(job: Job) -> zipfile.ZipFile:
    job.refresh_from_db()
    return zipfile.ZipFile(io.BytesIO(job_storage.read_bytes(job.results["zip"])))







# -- A batch -----------------------------------------------------------------------------------------------------------

def test_a_batch_converted_summarised_kept_and_zipped(world, gateway):
    files = [("normativa.pdf", (PDFS / "columns.pdf").read_bytes()), ("acta.pdf", (PDFS / "scanned.pdf").read_bytes()),
             ("apuntes.md", NOTES.encode())]
    job = create(membership(world), files, {"card": "true"})
    assert job.type == "documents" and job.status == "queued" and job.estimated_cost > 0
    kinds = sorted(job.parts.values_list("kind", "resource"))
    # The Markdown is taken as it is: only what the AI does with it waits. The scanned PDF, with the OCR service.
    assert kinds == [("documents.ai", "llm-chat"), ("documents.pages", "docling"), ("documents.pages", "ocr")]
    full = job.parts.get(kind="documents.pages", params__n=2)
    assert full.params["reading"] == "full" and full.params["figures"] == "extract" and full.params["elements"]
    run()
    job.refresh_from_db()
    assert job.status == "completed", job.error
    names = set(zip_of(job).namelist())
    assert {"documentos.csv", "resumenes.md", "fichas.csv", "informe.html", "LEEME.md"} <= names
    folder = "documentos/001-documento-1"
    assert {f"{folder}/001-documento-1.md", f"{folder}/001-documento-1.json", f"{folder}/001-documento-1.pdf",
            f"{folder}/figuras/figura-1.png", f"{folder}/resumen.md", f"{folder}/ficha.md"} <= names
    md = zip_of(job).read(f"{folder}/001-documento-1.md").decode()
    assert "![Figura 1](figuras/figura-1.png)" in md and "<!-- page 2 -->" in md and "data:image" not in md
    found = json.loads(zip_of(job).read(f"{folder}/001-documento-1.json"))
    assert {d["kind"] for d in found["doubts"]} == {"formula", "table"}
    assert all(d["page"] == 2 for d in found["doubts"])
    table = zip_of(job).read("documentos.csv").decode().splitlines()
    assert table[0].startswith("n,fichero,carpeta") and "terminado" in table[1] and "regular" in table[1]
    assert "El documento 1 trata de redes" in zip_of(job).read("resumenes.md").decode()
    assert "Medir la entrega" in zip_of(job).read("fichas.csv").decode()
    assert "dudas de lectura" in zip_of(job).read(f"{folder}/resumen.md").decode()
    # In «Mis documentos»: published without an index, with its batch, its doubts and what the AI did.
    mine = access.my_documents(world.student, world.project)
    docs = list(mine.documents.order_by("pk"))
    assert len(docs) == 3 and {d.batch for d in docs} == {job.id}
    first = next(d for d in docs if d.title == "Documento 1")
    assert first.current_version.status == "published" and not first.current_version.chunks.exists()
    assert first.current_version.ai["summary"].startswith("El documento 1") and first.current_version.ai["card"] == CARD
    assert len(first.current_version.doubts) == 2 and first.folder.startswith("Lote del")
    assert "figuras/figura-1.png" in first.current_version.markdown
    # Charged: the pages, by reading, and the tokens of the AI.
    models = sorted(DeferredUsage.objects.filter(job_id=job.id).values_list("model", "pages"))
    assert ("documents-fast", 2) in models and ("documents-full", 2) in models
    assert DeferredUsage.objects.filter(job_id=job.id, model="llm-chat").count() == 3
    notices.job_finished(job.pk)
    notice = Notice.objects.get(job=job).message
    assert "3 convertidos y resumidos" in notice and "con dudas" in notice


def test_a_document_that_fails_does_not_stop_the_batch(world, gateway):
    files = [("a.pdf", (PDFS / "columns.pdf").read_bytes()), ("b.pdf", (PDFS / "scanned.pdf").read_bytes())]
    job = create(membership(world), files, {"summary": "false"})
    run(fail={2})
    job.refresh_from_db()
    assert job.status == "completed" and job.parts.filter(status=Part.Status.FAILED).count() == 1
    rows = result.table(job)
    assert [r["status"] for r in rows] == ["done", "failed"] and rows[1]["reason"] == "la página 14 no se pudo leer"
    notices.job_finished(job.pk)
    assert "no se pudo leer (la página 14 no se pudo leer)" in Notice.objects.get(job=job).message
    assert "la página 14" in zip_of(job).read("informe.html").decode()
    assert not DeferredUsage.objects.filter(job_id=job.id, model="documents-full").exists()   # what failed is not charged


def test_a_long_pdf_goes_by_stretches(world, gateway, settings):
    settings.JOBS_DOCUMENTS_PART_PAGES = 2
    job = create(membership(world), [("largo.pdf", pdf(3))], {"summary": "false"})
    parts = list(job.parts.filter(kind="documents.pages").order_by("seq"))
    assert [p.params["page_range"] for p in parts] == [[1, 2], [3, 3]] and parts[0].params["stretches"] == 2
    run()
    job.refresh_from_db()
    assert job.status == "completed"
    folder = result.table(job)[0]["folder"]
    found = json.loads(zip_of(job).read(f"documentos/{folder}/{folder}.json"))
    assert [i["ref"] for i in found["elements"]["items"]] == ["texts-0", "texts-1", "texts-2", "texts-3"]
    md = zip_of(job).read(f"documentos/{folder}/{folder}.md").decode()
    assert "en su página 1" in md and "en su página 3" in md and "<!-- page 4 -->" in md


def test_the_formulas_with_docling_go_by_shorter_stretches(world, gateway, settings):
    """docling writes each formula on the CPU, in seconds: thirty pages of them would not end in time."""
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, "ocr": False}
    job = create(membership(world), [("largo.pdf", pdf(7))], {"summary": "false", "reading": "full"})
    parts = job.parts.filter(kind="documents.pages").order_by("seq")
    assert [(p.resource_id if hasattr(p, "resource_id") else p.resource, p.params["page_range"]) for p in parts] == [("docling", [1, 5]), ("docling", [6, 7])]


def test_a_batch_cancelled_does_not_say_that_its_documents_wait(world, gateway):
    job = create(membership(world), [("a.pdf", pdf(2))], {"summary": "false"})
    assert result.table(job)[0]["status"] == "queued"
    job.status = "cancelled"
    assert result.table(job)[0]["status"] == "not_done" and result.counts(job)["failed"] == 0


def test_the_table_of_a_batch_out_of_time_does_not_say_that_its_documents_wait(world, gateway):
    """Its ZIP is written before the job is final."""
    job = create(membership(world), [("a.pdf", pdf(2))], {"summary": "false"})
    job.status, job.timed_out = "merging", True
    written = zipfile.ZipFile(io.BytesIO(result.read_file(job, result.write_zip(job, f"{result.result_dir(job)}/out.zip"))))
    text = written.read("documentos.csv").decode()
    assert "sin hacer" in text and "en cola" not in text


def test_what_was_already_converted_is_not_charged(world, gateway):
    columns = (PDFS / "columns.pdf").read_bytes()
    first = create(membership(world), [("normativa.pdf", columns)], {})
    run()
    again = create(membership(world), [("otra-vez.pdf", columns)], {})
    assert state.rows_of(again)[1]["status"] == "reused" and not again.parts.exists()
    run()
    again.refresh_from_db()
    assert again.status == "completed" and again.cost == 0
    assert access.my_documents(world.student, world.project).documents.count() == 1
    rows = result.table(again)
    assert rows[0]["reused"] and rows[0]["about"].startswith("El documento 1")
    notices.job_finished(again.pk)
    assert "1 ya estaban convertidos" in Notice.objects.get(job=again).message
    assert first.id != again.id


def test_without_keeping_nothing_stays_in_my_documents(world, gateway):
    job = create(membership(world), [("apuntes.md", NOTES.encode())], {"keep": "false", "originals": "false"})
    run()
    job.refresh_from_db()
    assert job.status == "completed" and not Document.objects.filter(batch=job.id).exists()
    names = zip_of(job).namelist()
    assert "documentos/001-apuntes-de-redes/001-apuntes-de-redes.md" in names
    assert "documentos/001-apuntes-de-redes/001-apuntes-de-redes-original.md" not in names     # without the originals






# -- By the API ----------------------------------------------------------------------------------------------------------

def test_a_batch_by_the_api(client, world, gateway):
    from .test_experts_api import key_of

    key = key_of(world.student, world.project)
    auth = {"HTTP_AUTHORIZATION": f"Bearer {key}"}
    files = {"file": [io.BytesIO((PDFS / "columns.pdf").read_bytes()), io.BytesIO(NOTES.encode())]}
    files["file"][0].name, files["file"][1].name = "normativa.pdf", "apuntes.md"
    estimate = client.post("/api/queve/v1/batches/estimate", {**files}, **auth)
    assert estimate.status_code == 200 and estimate.json()["new"] == 2
    for f in files["file"]:
        f.seek(0)
    created = client.post("/api/queve/v1/jobs", {"type": "documents", "summary": "true", **files}, **auth)
    assert created.status_code == 201, created.content
    job_id = created.json()["id"]
    assert created.json()["details"]["documents"] == {"total": 2, "done": 0, "doubtful": 0, "failed": 0}
    # Its files, by their reference (docs/service-development-guide.md, 13.4): each one kept once by queve, given to the
    # service as a QueveFile and linked into the job, not uploaded again by the service.
    from jobs.files import storage as job_storage
    from jobs.models import File

    kept = {f.name: f for f in File.objects.filter(service="documents")}
    assert {"normativa.pdf", "apuntes.md"} <= set(kept)
    assert job_storage.size(f"jobs/{job_id}/input/1.pdf") == kept["normativa.pdf"].size
    # While it goes on: what has ended, by document and in a ZIP.
    worker = Worker.objects.create(name="test-docling", kind="service", slots=[
        {"name": "docling", "resource": "docling", "server": "local", "day": 8, "night": 8}])
    part = claiming.claim(worker)
    part_life.complete(worker, part.pk, json.dumps(conversion(1)).encode(), {"pages": 1})
    listed = client.get(f"/api/queve/v1/batches/{job_id}/documents", **auth).json()["data"]
    assert [d["status"] for d in listed] == ["converted", "converted"] and listed[0]["doubts"] == 2
    md = client.get(f"/api/queve/v1/batches/{job_id}/documents/1/result?format=md", **auth)
    assert md.status_code == 200 and b"# Documento 1" in b"".join(md.streaming_content)
    partial = client.get(f"/api/queve/v1/jobs/{job_id}/result?format=zip&partial=true", **auth)
    assert partial.status_code == 200
    assert "documentos.csv" in zipfile.ZipFile(io.BytesIO(b"".join(partial.streaming_content))).namelist()
    assert client.get(f"/api/queve/v1/jobs/{job_id}/result?format=zip", **auth).status_code == 409
    run()
    detail = client.get(f"/api/queve/v1/jobs/{job_id}", **auth).json()
    assert detail["status"] == "completed" and detail["details"]["documents"]["done"] == 2 and detail["results"] == ["zip"]
    whole = client.get(f"/api/queve/v1/jobs/{job_id}/result?format=zip", **auth)
    assert whole.status_code == 200 and whole["Content-Type"] == "application/zip"
    summary = client.get(f"/api/queve/v1/batches/{job_id}/documents/2/result?format=summary", **auth)
    assert summary.status_code == 200 and "trata de redes" in b"".join(summary.streaming_content).decode()
    assert client.get(f"/api/queve/v1/batches/{job_id}/documents/9/result", **auth).status_code == 404
    other = key_of(world.lead, world.project)
    assert client.get(f"/api/queve/v1/batches/{job_id}/documents", HTTP_AUTHORIZATION=f"Bearer {other}").status_code == 404


def test_a_full_reading_that_falls_back_is_said_and_charged_as_fast(world, gateway):
    job = create(membership(world), [("acta.pdf", (PDFS / "scanned.pdf").read_bytes())], {"summary": "false"})
    assert job.parts.get().params["reading"] == "full"
    run(fallback={1})
    job.refresh_from_db()
    row = result.table(job)[0]
    assert row["status"] == "done" and row["reading"] == "fast"
    folder = row["folder"]
    found = json.loads(zip_of(job).read(f"documentos/{folder}/{folder}.json"))
    assert any("lectura completa" in d["reason"] for d in found["doubts"])
    assert list(DeferredUsage.objects.filter(job_id=job.id).values_list("model", flat=True)) == ["documents-fast"]




# -- From the app of «Mis documentos», with the token of context of the person -------------------------------------

@pytest.fixture
def as_page(settings):
    """The headers with which the app of «Mis documentos» calls the API of the jobs: the token of context of the person
    in the project, which its page gives it (frontend/src/app/page.ts)."""
    from identity import context
    from tests.test_context_tokens import new_key

    settings.CONTEXT_KEY, settings.CONTEXT_KEY_PREVIOUS = new_key(), ""
    return lambda user, project: {"HTTP_AUTHORIZATION": "Bearer " + context.issue(
        Membership.objects.get(user=user, project=project))[0]}


def test_the_batches_from_the_app(client, world, gateway, as_page):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    from .conftest import boot as bootstrap

    boot = bootstrap(client, f"/p/{world.project.slug}/documents/")
    assert boot["collection"]["kind"] == "my_documents" and boot["collection"]["batches"] is True
    client.logout()
    me = as_page(world.student, world.project)
    upload = io.BytesIO(NOTES.encode())
    upload.name = "apuntes.md"
    estimate = client.post("/api/queve/v1/batches/estimate", {"file": upload}, **me)
    assert estimate.status_code == 200 and estimate.json()["new"] == 1
    assert "remaining" in estimate.json()          # for «el 4 % de lo que te queda», only to the person of the page
    upload.seek(0)
    created = client.post("/api/queve/v1/jobs", {"type": "documents", "file": upload, "summary": "true"}, **me)
    assert created.status_code == 201, created.content
    job_id = created.json()["id"]
    listed = client.get("/api/queve/v1/jobs?type=documents&limit=50", **me).json()["data"]
    assert [b["id"] for b in listed] == [job_id] and listed[0]["status"] in job_end.ACTIVE_JOB
    assert listed[0]["details"]["folder"] and listed[0]["details"]["documents"]["total"] == 1
    detail = client.get(f"/api/queve/v1/jobs/{job_id}", **me).json()
    table = client.get(f"/api/queve/v1/batches/{job_id}/documents", **me).json()["data"]
    assert table[0]["status"] == "converted" and detail["params"]["options"]["summary"]
    # Its ZIP, by the link signed for the person (the browser opens it without the header).
    partial = client.get(detail["links"]["result"] + "&partial=true")
    assert partial.status_code == 200 and "documentos.csv" in zipfile.ZipFile(io.BytesIO(b"".join(partial.streaming_content))).namelist()
    # What the AI did, by the API, for its person.
    run()
    mine = access.my_documents(world.student, world.project)
    doc = mine.documents.get()
    found = client.get(f"/api/queve/v1/collections/{mine.slug}/documents/{doc.pk}", **me).json()
    assert found["ai"]["summary"].startswith("El documento") and found["batch"] == job_id and found["doubts"] == []
    whole = client.get(detail["links"]["result"] + "&format=zip")
    assert whole.status_code == 200 and whole["Content-Disposition"].endswith('.zip"')
    # Another person does not see it, and nobody without the token.
    other = as_page(world.lead, world.project)
    assert client.get(f"/api/queve/v1/jobs/{job_id}", **other).status_code == 404
    assert client.get("/api/queve/v1/jobs?type=documents", **other).json()["data"] == []
    assert client.get("/api/queve/v1/jobs?type=documents").status_code == 401


def test_cancelling_a_batch_from_the_app(client, world, gateway, as_page):
    me = as_page(world.student, world.project)
    upload = io.BytesIO((PDFS / "columns.pdf").read_bytes())
    upload.name = "normativa.pdf"
    job_id = client.post("/api/queve/v1/jobs", {"type": "documents", "file": upload}, **me).json()["id"]
    cancelled = client.post(f"/api/queve/v1/jobs/{job_id}/cancel", **me)
    assert cancelled.status_code == 200 and cancelled.json()["status"] in ("cancelled", "cancelling")
    failed = client.post("/api/queve/v1/jobs", {"type": "documents", "file": io.BytesIO(b"x")}, **me)
    assert failed.status_code == 400 and failed.json()["error"]["code"]



# -- The references ---------------------------------------------------------------------------------------------------

def test_the_references_of_a_batch(world, gateway):
    files = [("a.pdf", (PDFS / "columns.pdf").read_bytes()), ("b.pdf", pdf(2))]
    job = create(membership(world), files, {"references": "true", "summary": "false"})
    assert sorted(job.parts.values_list("kind", "resource")) == [("documents.pages", "docling"), ("documents.pages", "ocr")] + [
        ("documents.references", "grobid")] * 2
    run()
    job.refresh_from_db()
    assert job.status == "completed", job.error
    z = zip_of(job)
    names = set(z.namelist())
    one, two = (r["folder"] for r in result.table(job))
    assert {"documentos.bib", "documentos.ris", "referencias.bib", "referencias.ris", "referencias-citadas.csv",
            f"documentos/{one}/referencias.bib"} <= names
    documents = z.read("documentos.bib").decode()
    assert "@article{smith2026documento," in documents and "doi = {10.1234/jn.2026.1}" in documents
    assert f"file = {{documentos/{one}/{one}.pdf}}" in documents and "abstract = {Un resumen del autor.}" in documents
    assert f"L1  - documentos/{one}/{one}.pdf" in z.read("documentos.ris").decode()
    references = z.read("referencias.bib").decode()
    assert references.count("TCP congestion control") == 1 and f"Citada en el lote por: {one}, {two}" in references
    cited = list(csv.reader(io.StringIO(z.read("referencias-citadas.csv").decode())))
    assert cited[1][:2] == ["2", "TCP congestion control"] and cited[1][6] == "no"
    assert next(r for r in cited if r[1] == "Documento 1")[6] == one       # already in the batch
    table = list(csv.reader(io.StringIO(z.read("documentos.csv").decode())))
    assert table[0][4:8] == ["autores", "año", "revista", "DOI"] and table[1][4:7] == ["Smith, Ana", "2026",
                                                                                         "Journal of Networks"]
    assert table[1][12] == "2" and table[2][12] == "3"
    found = json.loads(z.read(f"documentos/{one}/{one}.json"))
    assert found["header"]["doi"] == "10.1234/jn.2026.1" and len(found["references"]) == 2
    assert "GROBID 0.9.1-crf" in z.read("LEEME.md").decode()
    # In «Mis documentos», with its version; and GROBID costs nothing.
    first = access.my_documents(world.student, world.project).documents.get(title="Documento 1")
    assert first.current_version.bibliography["header"]["container"] == "Journal of Networks"
    assert set(DeferredUsage.objects.filter(job_id=job.id, model="cpu").values_list("credits", flat=True)) == {0}


def test_the_doi_with_the_shared_cache(world, gateway):
    files = [("a.pdf", (PDFS / "columns.pdf").read_bytes()), ("b.pdf", pdf(2))]
    found = {"Una referencia solo del documento 1": {"doi": "10.9999/own1", "container": "Revista", "source": "crossref"},
             "10.1234/jn.2026.1": {"doi": "10.1234/jn.2026.1", "issn": "1234-5678", "open_access": True,
                                   "source": "openalex"}}
    job = create(membership(world), files, {"references": "true", "doi": "all", "summary": "false"})
    run(doi=found)
    job.refresh_from_db()
    assert job.status == "completed", job.error
    # The batch, with the DOI of its documents only: delivered without waiting for those of the references.
    assert set(job.parts.filter(kind="documents.doi").values_list("params__n", flat=True)) == {1, 2}
    assert all(p.params["mailto"] == "" for p in job.parts.filter(kind="documents.doi"))
    one = result.table(job)[0]["folder"]
    header = json.loads(zip_of(job).read(f"documentos/{one}/{one}.json"))["header"]
    assert header["issn"] == "1234-5678" and header["open_access"] is True
    assert "10.9999/own1" not in zip_of(job).read(f"documentos/{one}/referencias.bib").decode()
    assert "llegan después, en otro lote" in zip_of(job).read("LEEME.md").decode()
    # Those of the references, in the batch that follows it, with a notice of its own.
    later = Job.objects.get(pk=job.metadata["followup"])
    from jobs.queue.as_json import job_json

    assert job_json(job)["details"]["followup"] == later.id and job_json(later)["details"]["followup"] is None
    assert later.title.endswith("(los DOI de las referencias)") and later.estimated_cost == 0
    run(doi=found)
    later.refresh_from_db()
    assert later.status == "completed" and later.cost == 0
    assert DoiLookup.objects.count() == 4 and DoiLookup.objects.filter(found=True).count() == 2
    assert "doi = {10.9999/own1}" in zip_of(later).read(f"documentos/{one}/referencias.bib").decode()
    assert "10.9999/own1" in zip_of(later).read("referencias.bib").decode()
    assert set(zip_of(later).namelist()) >= {"referencias.bib", "referencias-citadas.csv", "documentos.bib", "LEEME.md"}
    document = access.my_documents(world.student, world.project).documents.get(title="Documento 1")
    assert any(r.get("doi") == "10.9999/own1" for r in document.current_version.bibliography["references"])
    notices.job_finished(later.pk)
    assert "Los DOI de las referencias están listos: 1 encontrados" in Notice.objects.get(job=later).message
    # Another batch with other files that cite the same: from the cache, without asking outside.
    again = create(membership(world), [("c.pdf", pdf(3)), ("d.pdf", pdf(4))],
                         {"references": "true", "doi": "all", "summary": "false"})
    run()
    again.refresh_from_db()
    run()
    following = Job.objects.get(pk=again.metadata["followup"])
    following.refresh_from_db()
    assert not again.parts.filter(kind="documents.doi").exists() and not following.parts.exists()
    assert following.status == "completed"
    one = result.table(following)[0]["folder"]
    assert "doi = {10.9999/own1}" in zip_of(following).read(f"documentos/{one}/referencias.bib").decode()


def test_references_that_fail_and_those_already_extracted(world, gateway):
    columns = (PDFS / "columns.pdf").read_bytes()
    job = create(membership(world), [("a.pdf", columns), ("b.pdf", pdf(2))],
                       {"references": "true", "summary": "false"})
    run(refs_fail={2})
    job.refresh_from_db()
    rows = result.table(job)
    assert job.status == "completed" and [r["status"] for r in rows] == ["done", "done"]
    assert rows[1]["notes"] == "no se han podido sacar sus referencias" and rows[1]["references"] is None
    # The same PDF again: its references come from «Mis documentos», without GROBID.
    again = create(membership(world), [("otra-vez.pdf", columns)], {"references": "true", "summary": "false"})
    assert not again.parts.exists()
    run()
    again.refresh_from_db()
    folder = result.table(again)[0]["folder"]
    assert "TCP congestion control" in zip_of(again).read(f"documentos/{folder}/referencias.bib").decode()




# -- The Word and the LaTeX -------------------------------------------------------------------------------------------

def test_the_word_and_the_latex_with_the_doubts_as_comments(world, gateway, client):
    from .test_experts_api import key_of

    job = create(membership(world), [("a.pdf", (PDFS / "columns.pdf").read_bytes()), ("b.md", NOTES.encode())],
                       {"formats": "docx,tex", "summary": "false"})
    assert job.params["options"]["formats"] == ["docx", "tex"]
    assert job.parts.filter(kind="documents.formats").count() == 1          # the Markdown, already taken as it is
    run()
    job.refresh_from_db()
    assert job.status == "completed", job.error
    one, two = (r["folder"] for r in result.table(job))
    z = zip_of(job)
    assert {f"documentos/{one}/{one}.docx", f"documentos/{one}/{one}.tex", f"documentos/{two}/{two}.docx"} <= set(z.namelist())
    word = z.read(f"documentos/{one}/{one}.docx").decode()
    assert '{.comment-start id="0" author="queve"}' in word and "esta tabla no cuadra" in word
    assert "<!-- queve: duda (pág. 2): esta fórmula no se puede pintar" in z.read(f"documentos/{one}/{one}.md").decode()
    assert "Word (`.docx`" in z.read("LEEME.md").decode()
    auth = {"HTTP_AUTHORIZATION": f"Bearer {key_of(world.student, world.project)}"}
    got = client.get(f"/api/queve/v1/batches/{job.id}/documents/1/result?format=docx", **auth)
    assert got.status_code == 200 and got["Content-Type"].startswith("application/vnd.openxmlformats")
    with pytest.raises(JobError):
        create(membership(world), [("c.md", NOTES.encode())], {"formats": "exe"})


# -- Again, from «Mis documentos» -------------------------------------------------------------------------------------

def test_again_with_the_corrections_without_converting_nor_charging(world, gateway, client, as_page):
    job = create(membership(world), [("a.pdf", (PDFS / "columns.pdf").read_bytes())], {"card": "true"})
    run()
    document = access.my_documents(world.student, world.project).documents.get()
    DocumentVersion.objects.filter(pk=document.current_version_id).update(
        corrected_markdown="# Documento 1\n\nTexto corregido a mano.\n")
    # From the app: a batch again (`batch`: those of it, with its options), by the API of the jobs.
    made = client.post("/api/queve/v1/jobs", {"type": "documents", "mode": "rebuild", "batch": job.id},
                       **as_page(world.student, world.project))
    assert made.status_code == 201, made.content
    again = Job.objects.get(pk=made.json()["id"])
    assert again.title.endswith("(con las correcciones)") and not again.parts.exists()
    assert again.params["options"]["card"] and again.estimated_cost == 0
    run()
    again.refresh_from_db()
    assert again.status == "completed" and again.cost == 0
    folder = result.table(again)[0]["folder"]
    assert "Texto corregido a mano." in zip_of(again).read(f"documentos/{folder}/{folder}.md").decode()
    assert "Medir la entrega" in zip_of(again).read("fichas.csv").decode()    # what the AI did, kept


def test_repeat_with_another_reading_is_a_new_version(world, gateway):
    create(membership(world), [("a.pdf", (PDFS / "columns.pdf").read_bytes())], {"summary": "false"})
    run()
    mine = access.my_documents(world.student, world.project)
    document = mine.documents.get()
    first = document.current_version_id
    again = again_(membership(world), [document.pk], {"reading": "full", "summary": "false"}, "repeat")
    assert again.title.endswith("(repetido)") and again.estimated_cost > 0
    assert again.parts.get(kind="documents.pages").params["reading"] == "full"
    run()
    again.refresh_from_db()
    document.refresh_from_db()
    assert again.status == "completed" and mine.documents.count() == 1
    assert document.current_version_id != first and document.current_version.number == 2
    assert document.batch == again.id


def test_what_the_ai_does_again_and_by_the_api(world, gateway, client):
    from .test_experts_api import key_of

    create(membership(world), [("apuntes.md", NOTES.encode())], {"summary": "true"})
    run()
    document = access.my_documents(world.student, world.project).documents.get()
    with pytest.raises(JobError):
        again_(membership(world), [document.pk], {"summary": "false"}, "ai")
    with pytest.raises(JobError):
        again_(membership(world), [999], {}, "rebuild")
    auth = {"HTTP_AUTHORIZATION": f"Bearer {key_of(world.student, world.project)}"}
    made = client.post("/api/queve/v1/jobs", {"type": "documents", "documents": str(document.pk), "mode": "ai",
                                              "summary": "true"}, **auth)
    assert made.status_code == 201, made.content
    job = Job.objects.get(pk=made.json()["id"])
    assert job.parts.get().kind == "documents.ai" and job.estimated_cost > 0
    run()
    job.refresh_from_db()
    assert job.status == "completed" and DeferredUsage.objects.filter(job_id=job.id, model="llm-chat").exists()


# -- To an expert -----------------------------------------------------------------------------------------------------

def test_documents_of_my_documents_to_an_expert_without_converting_them_again(world, gateway, client, collection):
    job = create(membership(world, world.lead), [("a.pdf", (PDFS / "columns.pdf").read_bytes())],
                       {"summary": "false", "references": "true"})
    run()
    mine = access.my_documents(world.lead, world.project)
    document = mine.documents.get()
    DocumentVersion.objects.filter(pk=document.current_version_id).update(
        corrected_markdown="# Documento 1\n\nTexto corregido. ![Figura 1](figuras/figura-1.png)\n")
    client.force_login(world.lead, backend="accounts.auth.KeycloakBackend")
    url = f"/api/queve/v1/experts/{collection.slug}/documents/copy"
    made = client.post(url, {"from": mine.slug, "documents": [document.pk]}, content_type="application/json")
    assert made.status_code == 201, made.content
    copy = collection.documents.get()
    version = copy.current_version or copy.versions.get()
    assert version.status == "review" and "Texto corregido." in version.text and not version.chunks.exists()
    assert len(version.doubts) == 2 and version.bibliography["header"]["title"] == "Documento 1"
    assert storage.exists(f"{version.assets_dir}/figuras/figura-1.png")
    assert copy.title == document.title and not DeferredUsage.objects.filter(job_id=version.convert_job_id or "x").exists()
    # The same by the generic routes; never from what is not one's own, nor into the same collection.
    again = client.post(f"/api/queve/v1/collections/{collection.slug}/documents/copy",
                        {"from": mine.slug, "documents": [document.pk]}, content_type="application/json")
    assert again.status_code == 201 and collection.documents.count() == 2
    create(membership(world), [("b.md", NOTES.encode())], {"summary": "false"})
    run()
    hers = access.my_documents(world.student, world.project)
    assert client.post(url, {"from": hers.slug, "documents": [hers.documents.get().pk]},
                       content_type="application/json").status_code == 404
    assert client.post(f"/api/queve/v1/collections/{mine.slug}/documents/copy", {"from": mine.slug, "documents": [
        document.pk]}, content_type="application/json").status_code == 404
    assert job.id


def test_the_figures_described_are_charged(world, gateway):
    plain = create(membership(world), [("a.pdf", pdf(2))], {"summary": "false"}, estimate_only=True)
    described = create(membership(world), [("a.pdf", pdf(2))], {"summary": "false", "figures": "describe"},
                             estimate_only=True)
    assert described["estimated_cost"] == plain["estimated_cost"]            # a PDF without images: nothing to describe
    job = create(membership(world), [("a.pdf", (PDFS / "columns.pdf").read_bytes())],
                       {"summary": "false", "figures": "describe"})
    run()
    usage = DeferredUsage.objects.get(job_id=job.id, model__startswith="documents-")
    from prices import pricing

    assert usage.images == 1 and usage.credits == pricing.deferred_cost(usage.model, pages=2, images=1)
    assert usage.credits > pricing.deferred_cost(usage.model, pages=2)




# -- Now ---------------------------------------------------------------------------------------------------------------

def test_one_document_now_before_the_queue_and_at_the_interactive_price(world, gateway):
    from prices import pricing

    queued = create(membership(world, world.lead), [("a.pdf", pdf(2))], {"summary": "false"})
    estimate = create(membership(world), [("b.pdf", pdf(3))], {"summary": "false"}, estimate_only=True)
    assert estimate["estimated_cost_now"] == pytest.approx(estimate["estimated_cost"] / float(pricing.factor()))
    now = create(membership(world), [("b.pdf", pdf(3))], {"summary": "false", "now": "true"})
    assert now.now and now.title.endswith("(ahora)") and float(now.estimated_cost) == estimate["estimated_cost_now"]
    worker, _ = Worker.objects.get_or_create(name="test-now", defaults={"kind": "service", "slots": [
        {"name": s, "resource": s, "server": "local", "day": 8, "night": 8} for s in ("docling", "ocr")]})
    first = claiming.claim(worker)
    assert first.job_id == now.id              # although the other one was queued before
    part_life.complete(worker, first.pk, json.dumps(conversion(1)).encode(),     # as the executor measures it
                       {"pages": 3, "price": "documents-fast", "billed_pages": 3})
    usage = DeferredUsage.objects.get(job_id=now.id, model__startswith="documents-")
    assert usage.credits == pricing.interactive_cost(usage.model, pages=3).quantize(usage.credits)
    assert queued.status == "queued"
    with pytest.raises(JobError) as refused:
        create(membership(world), [("c.pdf", pdf(1)), ("d.pdf", pdf(2))], {"now": "true"})
    assert "un solo documento" in refused.value.message
    assert create(membership(world), [("c.pdf", pdf(1)), ("d.pdf", pdf(2))], {},
                        estimate_only=True)["estimated_cost_now"] is None


def test_now_is_never_with_the_quota_exhausted(world, gateway):
    from projects.models import Membership

    Membership.objects.update(limit_week=0)
    with pytest.raises(JobError) as refused:
        create(membership(world), [("b.pdf", pdf(3))], {"summary": "false", "now": "true"})
    assert refused.value.status == 422 and "«Procesar cuando se pueda» sí" in refused.value.message
    queued = create(membership(world), [("b.pdf", pdf(3))], {"summary": "false"})
    assert queued.very_low and not queued.now


# -- The OCR service -----------------------------------------------------------------------------------------------

def test_the_full_reading_of_a_pdf_goes_to_the_ocr_service_only_with_it_on(world, gateway, settings):
    files = [("normativa.pdf", (PDFS / "columns.pdf").read_bytes()), ("acta.pdf", (PDFS / "scanned.pdf").read_bytes())]
    job = create(membership(world), files, {"summary": "false"})
    assert dict(job.parts.values_list("params__n", "resource")) == {1: "docling", 2: "ocr"}
    run()
    job.refresh_from_db()
    assert job.status == "completed"
    assert DeferredUsage.objects.get(job_id=job.id, model="documents-full").pages == 2
    feature_off(settings, "ocr")
    again = create(membership(world), [("otra.pdf", pdf(2))], {"summary": "false"})
    assert set(again.parts.values_list("resource", flat=True)) == {"docling"}


def test_the_experts_read_with_the_ocr_service_what_needs_it(world, collection, settings):
    from django.core.files.base import ContentFile

    from documents import ingest

    scanned = ingest.create_document(world.lead, collection, ContentFile((PDFS / "scanned.pdf").read_bytes(),
                                                                         name="acta.pdf"), title="Acta")
    native = ingest.create_document(world.lead, collection, ContentFile((PDFS / "columns.pdf").read_bytes(),
                                                                        name="normativa.pdf"), title="Normativa")
    for document in (scanned, native):
        ingest.start_conversion(world.lead, document.versions.get().pk)
    parts = {p.job.params["version"]: (p.resource, p.params["reading"])
             for p in Part.objects.filter(kind="document.convert").select_related("job")}
    assert parts[scanned.versions.get().pk] == ("ocr", "full") and parts[native.versions.get().pk] == ("docling", "fast")
    assert scanned.versions.get().converter == "ocr"
    from jobs.queue import kinds

    convert = kinds.get("document-convert")       # the type of the SDK, as the Distribution registers it
    part = Part.objects.get(kind="document.convert", resource="ocr")
    # Its prices go in the part, and the executor of the conversion writes in the usage the one of what it did.
    assert part.params["prices"] == ingest.PRICES
    full = {"pages": 3, "images": 2, "price": "documents-full", "billed_pages": 3}
    assert convert.quantities(part.job, part, full).model == "documents-full"
    assert convert.quantities(part.job, part, full).images == 2 and convert.quantities(part.job, part, full).pages == 3
    assert convert.quantities(part.job, part, {"pages": 3, "reading": "fast"}).model == "cpu"
