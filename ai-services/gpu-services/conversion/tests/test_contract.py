"""The contract of the API of «conversion» (api.yaml): its executor against the doubles of its three engines
(scripts/test.sh quick gpu) and against the real images (scripts/gpu-service-dev.sh contract gpu-services/conversion,
on any machine: they run on the CPU), the same tests. Each step of the executor runs on the engine of its slot, as in a
worker, and what it asks and gets is checked with the contract. What only the double says (the text as it is) is
checked only there."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from conftest import REAL
from documents import pdf
from queve_common.executors import base as handlers

import executor  # noqa: F401  (registers its steps)

pytestmark = pytest.mark.contract
# docling loads its models with the first document: on the CPU, a minute or more.
TIMEOUT = 600


def step(tmp_path, kind: str, url: str, server: str, body: bytes, params: dict):
    """Runs the step `kind` of the executor on the engine at `url`, as a worker does: (its output, its usage)."""
    import tempfile

    work = Path(tempfile.mkdtemp(dir=tmp_path))
    source = work / "input"
    source.write_bytes(body)
    ctx = handlers.Context(part={"id": 1, "params": params}, input=source, slot={"url": url, "server": server},
                           work=work, models=httpx.Client(timeout=TIMEOUT))
    return handlers.HANDLERS[kind](ctx)


def test_the_health_of_docling(engines, contract):
    answer = httpx.get(f"{engines['docling']}/health", timeout=30)
    contract.check("GET", "/health", answer.status_code, answer.json())
    assert answer.status_code == 200


def test_docling_converts_a_pdf_with_its_pages_and_its_elements(engines, contract, tmp_path):
    document = pdf("Control de congestion\n\nMedimos TCP en la red.", "Segunda pagina del informe.")
    with httpx.Client(timeout=TIMEOUT) as client:
        answer = client.post(f"{engines['docling']}/v1/convert/file",
                             data={"to_formats": ["md", "json"], "md_page_break_placeholder": "<!-- page-break -->",
                                   "image_export_mode": "placeholder", "do_ocr": "false"},
                             files={"files": ("informe.pdf", document, "application/pdf")})
    contract.check("POST", "/v1/convert/file", answer.status_code, answer.json())
    assert answer.status_code == 200 and answer.json()["status"] == "success"
    assert set(answer.json()["document"]["json_content"]["pages"]) == {"1", "2"}
    out, usage = step(tmp_path, "document.convert", engines["docling"], "docling", document,
                      {"filename": "informe.pdf", "elements": True})
    result = json.loads(out.read_text())
    assert "Control de congestion" in result["markdown"] and "<!-- page-break -->" in result["markdown"]
    assert usage["pages"] == 2 and {item["page"] for item in result["elements"]["items"]} == {1, 2}


def test_docling_writes_the_formulas_of_a_full_reading(engines, tmp_path):
    """Its image does not bring the model of the formulas: without it, every full reading was the fast one (compose.yaml, docling-models)."""
    if not REAL:
        pytest.skip("only the real docling reads formulas")
    out, usage = step(tmp_path, "documents.pages", engines["docling"], "docling", (Path(__file__).parent / "formula.pdf").read_bytes(),
                      {"filename": "formula.pdf", "reading": "full"})
    result = json.loads(out.read_text())
    assert "fallback" not in result and usage.get("reading") != "fast", result
    assert result["markdown"].count("$$") == 4 and "\\sqrt" in result["markdown"] and "formula-not-decoded" not in result["markdown"]


def test_docling_refuses_a_request_without_the_document(engines):
    answer = httpx.post(f"{engines['docling']}/v1/convert/file", data={"to_formats": "md"},
                        files={"other": ("x.txt", b"x", "text/plain")}, timeout=60)
    assert 400 <= answer.status_code < 500


def test_grobid_reads_the_header_of_a_pdf(engines, tmp_path):
    if not engines["grobid"]:
        pytest.skip("GROBID is not up (its sidecar)")
    assert httpx.get(f"{engines['grobid']}/api/isalive", timeout=30).text.strip() == "true"
    out, usage = step(tmp_path, "documents.references", engines["grobid"], "grobid",
                      pdf("Deep learning for transport networks\n\nAna Smith\n\nAbstract. We propose a method."), {})
    result = json.loads(out.read_text())
    assert set(result) >= {"header", "references"} and usage == {"references": len(result["references"])}
    if not REAL:
        assert result["header"]["title"].startswith("Deep learning")


def test_grobid_refuses_what_is_not_a_pdf(engines, tmp_path):
    if not engines["grobid"]:
        pytest.skip("GROBID is not up (its sidecar)")
    with pytest.raises(handlers.Permanent):
        step(tmp_path, "documents.references", engines["grobid"], "grobid", b"not a pdf at all", {})


def test_gotenberg_prints_a_page_and_converts_an_office_document(engines, tmp_path):
    if not engines["pdf-render"]:
        pytest.skip("Gotenberg is not up (its sidecar)")
    out, usage = step(tmp_path, "document.render", engines["pdf-render"], "gotenberg",
                      b"<!doctype html><html><body><h1>Resumen</h1><p>Texto.</p></body></html>", {"engine": "chromium"})
    assert out.read_bytes().startswith(b"%PDF") and usage["bytes"] > 0
    out, _ = step(tmp_path, "document.render", engines["pdf-render"], "gotenberg", "Una nota.\n".encode(),
                  {"engine": "libreoffice", "filename": "nota.txt"})
    assert out.read_bytes().startswith(b"%PDF")
