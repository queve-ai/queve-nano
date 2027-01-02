"""The rules of a batch of the AI service «Documentos» (documents/batch/) that do not need the queue of queve: the
analysis before ordering, the estimate, the limits, what the project must offer, the reasons of a failure, the
references and the doubts of a reading. They run alone, on the double (docs/service-development-guide.md, 8); the batches
in the real queue, installed: test_batch.py."""

import io
import zipfile
from pathlib import Path

import pytest
from django.conf import settings

from documents import analysis
from documents.batch import order, result
from documents.governance import JobRefused as JobError

from .conftest import features_on, jobs_ordered

pytestmark = pytest.mark.django_db
# The limits of a batch are settings of queve (JOBS_DOCUMENTS_*, FILE_MAX_BYTES), which the services host has and
# a service alone does not: those tests run installed.
JOBS_SETTINGS = "the limits of the batches, settings of queve (JOBS_DOCUMENTS_*, FILE_MAX_BYTES)"
PDFS = Path(__file__).with_name("pdfs")
NOTES = "# Apuntes de redes\n\nEl protocolo TCP garantiza la entrega ordenada.\n"


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


def membership(world, user=None):
    """Who orders a batch (governance.Caller): a member of the project, by the web."""
    from documents import governance

    return governance.caller(world.project, user or world.student)


def create(*args, **kwargs):
    return order.create(*args, **kwargs)


@pytest.mark.in_queve(JOBS_SETTINGS)
def test_the_analysis_before_ordering():
    columns = analysis.analyse("normativa.pdf", (PDFS / "columns.pdf").read_bytes())
    assert (columns.pages, columns.scanned, columns.problem, columns.reading) == (1, 0, "", "fast")
    scanned = analysis.analyse("acta.pdf", (PDFS / "scanned.pdf").read_bytes())
    assert scanned.scanned == 1 and scanned.scanned_pages == [1] and scanned.reading == "full"
    assert analysis.analyse("roto.pdf", b"%PDF-1.4 no").problem == "está dañado"
    assert "no se lee este formato" in analysis.analyse("foto.heic", b"x").problem
    notes = analysis.analyse("apuntes.md", NOTES.encode())
    assert notes.pages == 1 and notes.reading == "fast" and len(notes.sha256) == 64
    word = io.BytesIO()
    with zipfile.ZipFile(word, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("docProps/app.xml", "<Properties><Pages>9</Pages></Properties>")
        z.writestr("word/document.xml", "<w:document>References DOI 10.1000/xyz</w:document>")
    assert analysis.analyse("guia.docx", word.getvalue()).pages == 9
    article = "Intro\n[1] a [2] b [3] c [4] d [5] e\nReferences\n1. Smith, doi:10.1234/abcd\n"
    assert analysis.analyse("a.txt", article.encode()).article


@pytest.mark.in_queve(JOBS_SETTINGS)
def test_without_what_reads_them_the_references_are_not_offered(world, settings):
    """Articles have them marked by default. Where nothing reads them (GROBID), only who asks for them orders them."""
    article = [("a.txt", b"Intro\n[1] a [2] b [3] c [4] d [5] e\nReferences\n1. Smith, doi:10.1234/abcd\n")]
    found = create(membership(world), article, {}, estimate_only=True)
    assert found["options"]["references"] and found["references_available"]
    settings.JOBS_DOCUMENTS_REFERENCES = False
    found = create(membership(world), article, {}, estimate_only=True)
    assert found["options"]["card"] and not found["options"]["references"] and not found["references_available"]
    assert create(membership(world), article, {"references": "true"}, estimate_only=True)["options"]["references"]


@pytest.mark.in_queve(JOBS_SETTINGS)
def test_what_is_on_disk_is_analysed_as_its_bytes(tmp_path):
    """A document of a batch, by its path (docs/design/software-architecture.md, 2.3); and a ZIP, each of its documents in a file of the
    folder of the batch, never by the name that it brings."""
    contents = [("a.pdf", (PDFS / "columns.pdf").read_bytes()), ("b.pdf", (PDFS / "scanned.pdf").read_bytes()),
                ("c.pdf", b"%PDF-1.4 no"), ("d.md", NOTES.encode()), ("e.md", b""), ("f.heic", b"x")]
    for name, data in contents:
        path = tmp_path / "document"
        path.write_bytes(data)
        assert analysis.analyse(name, path) == analysis.analyse(name, data), name
    packed = tmp_path / "zip"
    packed.write_bytes(_zip({"a.pdf": b"1", "__MACOSX/x": b"2", "d/b.md": b"3", "../../c.md": b"4"}))
    folder = tmp_path / "folder"
    folder.mkdir()
    found = analysis.expand("lote.zip", packed, folder)
    assert [(name, path.read_bytes()) for name, path in found] == [("a.pdf", b"1"), ("b.md", b"3"), ("c.md", b"4")]
    assert {p.parent for _, p in found} == {folder} and analysis.expand("a.pdf", packed, folder) == [("a.pdf", packed)]


@pytest.mark.in_queve(JOBS_SETTINGS)
def test_a_text_that_is_too_long_is_not_read(tmp_path, monkeypatch):
    path = tmp_path / "long"
    with path.open("wb") as f:
        f.truncate(settings.JOBS_DOCUMENTS_MAX_DOC_PAGES * analysis.CHARS_PER_PAGE * 4 + 1)
    monkeypatch.setattr(type(path), "read_bytes", lambda self: pytest.fail("read"))
    assert "páginas, más de las" in analysis.analyse("a.txt", path).problem


def _zip(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


@pytest.mark.in_queve(JOBS_SETTINGS)
def test_the_estimate_orders_nothing(world):
    columns = (PDFS / "columns.pdf").read_bytes()
    files = [("normativa.pdf", columns), ("acta.pdf", (PDFS / "scanned.pdf").read_bytes()), ("apuntes.md", NOTES.encode()),
             ("copia.pdf", columns), ("foto.heic", b"x")]
    estimate = create(membership(world), files, {}, estimate_only=True)
    assert [d["status"] for d in estimate["documents"]] == ["new", "new", "new", "duplicate", "skipped"]
    assert [d["reading"] for d in estimate["documents"][:3]] == ["fast", "full", "direct"]
    assert estimate["documents"][3]["same_as"] == 1 and estimate["pages_full"] == 1
    assert estimate["estimated_cost"] > 0 and estimate["space"]["fits"] and estimate["options"]["summary"]
    assert not estimate["options"]["card"]              # most of the batch does not seem articles
    assert not jobs_ordered() and estimate["references_available"]
    with pytest.raises(JobError, match="lectura"):
        create(membership(world), files, {"reading": "x"}, estimate_only=True)


@pytest.mark.in_queve(JOBS_SETTINGS)
def test_the_limits_of_a_batch(world, settings):
    columns = (PDFS / "columns.pdf").read_bytes()
    settings.JOBS_DOCUMENTS_MAX_FILES = 1
    with pytest.raises(JobError, match="máximo es 1"):
        create(membership(world), [("a.pdf", columns), ("b.md", NOTES.encode())], {})
    settings.JOBS_DOCUMENTS_MAX_FILES = 100
    settings.DOCUMENTS_MY_DOCUMENTS_MB = 0
    with pytest.raises(JobError, match="no cabe"):
        create(membership(world), [("a.pdf", columns)], {})
    assert create(membership(world), [("a.pdf", columns)], {"keep": "false"}).type == "documents"
    assert jobs_ordered() == 1
    with pytest.raises(JobError, match="Ningún|ningún"):
        create(membership(world, world.lead), [("x.heic", b"x")], {})


def test_the_service_must_be_offered(world):
    project = world.project
    project.services_offered = [s for s in project.services_offered if s != "documents"]
    project.save()
    with pytest.raises(JobError) as e:
        create(membership(world), [("a.md", NOTES.encode())], {}, estimate_only=True)
    assert e.value.code == "service_not_allowed"


def test_the_reason_of_a_failure_is_for_people():
    assert result.reason_of("HTTPStatusError: Client error '404' for url 'http://docling:5001/v1'") == \
        "el conversor no ha podido leerlo"
    assert result.reason_of("la página 14 no se pudo leer") == "la página 14 no se pudo leer"


def test_the_bibtex_and_the_ris_of_a_reference():
    from documents import bibliography

    item = {"title": "A {braced} title", "authors": [{"family": "Pérez", "given": "Ana"}], "year": 2024,
            "container": "Revista", "pages": "1-9", "doi": "https://doi.org/10.1/X"}
    text = bibliography.bibtex([(item, {"note": "n"}), (dict(item), None)])
    assert "@article{perez2024braced," in text and "@article{perez2024braceda," in text
    assert "title = {A \\{braced\\} title}" in text and "pages = {1--9}" in text and "doi = {10.1/x}" in text
    ris = bibliography.ris([(item, [("N1", "nota")])])
    assert "TY  - JOUR" in ris and "AU  - Pérez, Ana" in ris and "SP  - 1" in ris and "EP  - 9" in ris
    assert bibliography.identity({"title": "Café, the Study!", "year": 2020}) == "title:cafe the study|2020"
    merged = bibliography.merge([("a", [item]), ("b", [{"title": "a braced title", "year": 2024, "doi": "10.1/x"}])])
    assert len(merged) == 1 and merged[0]["cited_by"] == ["a", "b"]


def test_the_formulas_that_the_fast_reading_does_not_read_are_doubts():
    from documents import processor

    md = "<!-- page 1 -->\n\n# T\n\nSea la energía:\n\n<!-- formula-not-decoded -->\n\n<!-- page 2 -->\n\nY $x^2$.\n"
    found = [d for d in processor.doubts(md) if d["kind"] == "formula"]
    assert [d["page"] for d in found] == [1] and "lectura completa" in found[0]["reason"]
    assert "<!-- queve: duda (pág. 1): fórmula sin leer" in processor.annotate(md, found)
