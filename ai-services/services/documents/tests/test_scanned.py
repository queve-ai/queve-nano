"""The scanned pages of a document are for a model that sees images, if there is one (ingest.scanned, batch/order.page_parts)."""

import pytest

from documents import ingest
from documents.batch import order


@pytest.fixture
def seeing(settings, monkeypatch):
    settings.CHAT_PROCESSOR_VISION, settings.JOBS_DOCUMENTS_AI_MODEL = {"llm"}, "llm"
    monkeypatch.setattr("queve_service.features.enabled", lambda name: name != "ocr")
    monkeypatch.setattr("documents.analysis.analyse", lambda name, data: type("A", (), {"scanned_pages": [2], "many_images": False, "reading": "full"}))
    return settings


def test_of_an_expert(seeing):
    assert ingest.scanned("llm", "a.pdf", b"", "pdf") == {"scanned_pages": [2], "pages_model": "llm"}
    assert ingest.scanned("blind", "a.pdf", b"", "pdf") == {} == ingest.scanned("llm", "a.docx", b"", "docx")


def test_of_a_batch_only_with_the_full_reading(seeing):
    row = {"n": 1, "kind": "pdf", "pages": 3, "input": "x", "scanned_pages": [2], "reading": "full"}
    assert order.page_parts(row, {"figures": "none"})[0].params["pages_model"] == "llm"
    assert "pages_model" not in order.page_parts({**row, "reading": "fast"}, {"figures": "none"})[0].params
    seeing.CHAT_PROCESSOR_VISION = set()
    assert "pages_model" not in order.page_parts(row, {"figures": "none"})[0].params
