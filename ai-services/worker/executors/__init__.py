"""The executors of the worker (docs/design/custom-services.md, 2): the code that does the step of a part on a node,
one package per module. Those of the platform, here: audio (the join of the pieces of a speech, with ffmpeg) and calls (the
calls to the models and the services: the deferred calls and the Batch API). And those that are in the folder of whoever
they are of: the executor of a service (services/<name>/executor: media, the cut of a transcription, and the review and
the merge of its montages of video and music; documents, the summaries and the formats of «Documentos», with pandoc) and that of a GPU service (gpu-services/<name>/executor: video and music, speech, and conversion, the service of
low level of the conversions, the PDF and the references). The image of an executor brings them as packages of this one
(executors.media, executors.video…; worker/Dockerfile), and the working tree has them in their folder: load() takes
either."""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Where the working tree has the executors that are not of the platform: <folder>/<name>/executor.
FOLDERS = (ROOT / "services", ROOT / "gpu-services")


def load(name: str):
    """The steps of the module `name` (importing it registers them): executors.<name>, from this package (the
    modules of the platform, and in an image those that it brings) or else from the folder of its service or its GPU
    service in the working tree (the tests on the host)."""
    module = f"{__name__}.{name}"
    if module in sys.modules:
        return sys.modules[module]
    folder = next((f / name / "executor" for f in FOLDERS if (f / name / "executor").is_dir()), None)
    if (Path(__file__).parent / name).is_dir() or folder is None:
        return importlib.import_module(module)
    spec = importlib.util.spec_from_file_location(module, folder / "__init__.py", submodule_search_locations=[str(folder)])
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[module] = loaded
    try:
        spec.loader.exec_module(loaded)
    except BaseException:
        del sys.modules[module]
        raise
    return loaded
