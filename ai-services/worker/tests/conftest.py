"""An executor with every step of the worker (those of the platform, of the services and of the GPU services), for the tests of the agent: the agent runs
its parts through it, as on a node (executors/server.py)."""

import atexit
import shutil
import sys
import threading
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import executors.calls  # noqa: F401  (the steps register themselves on import)
from executors import load
from executors.server import Executor, make_server

# The executors of the services media and documents (services/<name>/executor), those of the GPU services (video and music,
# which the image of the calls brings, and speech, which that of the media brings) and that of the service of low level of
# the conversion, which the image of the documents brings (executors.load).
for _module in ("audio", "media", "documents", "video", "music", "speech", "conversion"):
    load(_module)

# The signer of tests of the marks of the content generated with AI (queve_common.marking; docs/design/
# content-marking.md): the steps that mark the final file of a job sign with it, and the tests check it against its root.
# And the doubles of the tools of its watermark (the real ones, in test_watermark_tools.py).
from queve_common.marking.testing import use_test_authority, use_test_signer, use_test_watermark  # noqa: E402

# What these doubles and the executor write, in one folder, which goes with the process.
FOLDERS = Path(tempfile.mkdtemp(prefix="worker-tests-"))
atexit.register(shutil.rmtree, FOLDERS, ignore_errors=True)


def folder(name: str) -> Path:
    (FOLDERS / name).mkdir()
    return FOLDERS / name


SIGNING_ROOT = use_test_signer(folder("signing")).read_text()
use_test_watermark(folder("watermark"))
# And a time-stamping authority: every step that signs has its stamp (4.1).
STAMPED = shutil.which("openssl") is not None
if STAMPED:
    use_test_authority(folder("tsa"))

_server = make_server(("127.0.0.1", 0), Executor(str(folder("executor"))))
threading.Thread(target=_server.serve_forever, daemon=True).start()
# The URL of that executor, which the configurations of the tests give the agent (WORKER_EXECUTORS).
EXECUTOR = "http://127.0.0.1:%s" % _server.server_address[1]
