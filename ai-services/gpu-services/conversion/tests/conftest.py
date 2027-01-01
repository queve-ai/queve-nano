"""The engines of the tests of «conversion»: the real ones at GPU_SERVICE_URL (docling, the service of its API),
GPU_SERVICE_URL_GROBID and GPU_SERVICE_URL_PDF_RENDER (what scripts/gpu-service-dev.sh contract gives them: its
images from outside, on any machine), or else the doubles of doubles.py, started here on a free port. The same tests
pass against both: those marked contract. The others are of its executor, against fakes of httpx."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE / "tests")]     # its executor, and the documents and the doubles of its tests
REAL = bool(os.environ.get("GPU_SERVICE_URL"))


def pytest_configure(config):
    config.addinivalue_line("markers", "contract: a test of the contract of its API, also against the real engines")


@pytest.fixture(scope="session")
def engines():
    """The address of each engine: {"docling", "grobid", "pdf-render"}."""
    if REAL:
        yield {"docling": os.environ["GPU_SERVICE_URL"].rstrip("/"),
               "grobid": os.environ.get("GPU_SERVICE_URL_GROBID", "").rstrip("/"),
               "pdf-render": os.environ.get("GPU_SERVICE_URL_PDF_RENDER", "").rstrip("/")}
        return
    import doubles

    url, server = doubles.start()
    yield {"docling": url, "grobid": url, "pdf-render": url}
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="session")
def contract():
    from queve_common.contract import Contract

    return Contract.load(HERE / "api.yaml")
