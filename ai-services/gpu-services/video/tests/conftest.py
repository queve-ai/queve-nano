"""The engine of the tests of «video»: the real one at GPU_SERVICE_URL, with its key in GPU_SERVICE_KEY (what
scripts/gpu-service-dev.sh contract gives them), or else the simulated one (ffmpeg, without a model), started here on
a free port. The same tests pass against both: those marked contract. The others are of the code of the engine and of
its executor, alone, against the simulated one."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE / "image"), str(HERE), str(HERE / "tests")]     # its engine and its executor
KEY = "test-key"


@pytest.fixture(scope="session", autouse=True)
def signing_root(tmp_path_factory):
    """What its executor makes leaves marked as generated with AI (docs/design/content-marking.md, 2.2): a signer of
    tests, whose root checks it, and the doubles of the tools of its watermark; the PEM of the root."""
    from queve_common.marking.testing import use_test_authority, use_test_signer, use_test_watermark

    root = use_test_signer(tmp_path_factory.mktemp("signing")).read_text()
    use_test_watermark(tmp_path_factory.mktemp("watermark"))
    if shutil.which("openssl"):         # and a time-stamping authority (4.1)
        use_test_authority(tmp_path_factory.mktemp("tsa"))
    return root


def pytest_configure(config):
    config.addinivalue_line("markers", "contract: a test of the contract of its API, also against the real engine")


def simulated(**settings):
    """The simulated engine on a free port: (its address, the Engine, its server)."""
    if not shutil.which("ffmpeg"):
        pytest.skip("the simulated engine needs ffmpeg (scripts/test.sh unit runs its contract against its image)")
    from engine.service import SPEC
    from engine.settings import Settings
    from queve_common.engines.server import Engine, make_handler

    eng = Engine(SPEC, Settings(**{"backend": "fake", "api_key": KEY, "options": {"fake_seconds": 0.3},
                                   "work_dir": Path(tempfile.mkdtemp(prefix="video-engine-")), **settings}))
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(eng))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}", eng, server


def stop(eng, server):
    server.shutdown()
    server.server_close()
    eng.runner.close()
    shutil.rmtree(eng.settings.work_dir, ignore_errors=True)


@pytest.fixture(scope="session")
def engine():
    """(its address, its key)."""
    if os.environ.get("GPU_SERVICE_URL"):
        yield os.environ["GPU_SERVICE_URL"].rstrip("/"), os.environ.get("GPU_SERVICE_KEY", "")
        return
    url, eng, server = simulated()
    yield url, KEY
    stop(eng, server)


@pytest.fixture
def local():
    """A simulated engine of its own, for what only the code of the engine says: (its address, the Engine)."""
    url, eng, server = simulated()
    yield url, eng
    stop(eng, server)


@pytest.fixture(scope="session")
def contract():
    from queve_common.contract import Contract

    return Contract.load(HERE / "api.yaml")
