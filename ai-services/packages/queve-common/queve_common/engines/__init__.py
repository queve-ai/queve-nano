"""The engine of long jobs that the GPU services of video and music share (docs/design/video-audio.md, 3): a small
HTTP server of the standard library in front of one model on one GPU, one request at a time, with the model in a
child process that a cancellation ends. Each service brings its task, the check of its requests, its backends (its
real one and its simulated one) and its settings; this package, the rest:

- base      the errors of a request (Invalid, EngineError), what a lack of memory looks like, the checks of the
            fields of a request and the progress of the sampling loops that use tqdm;
- settings  what every engine reads from its environment (EngineSettings, which each service extends);
- runner    the child process of the model (Runner, Task);
- server    the contract (Spec, Engine, make_handler, serve): GET /health, POST /v1/jobs, GET and DELETE
            /v1/jobs/{id}, GET /v1/jobs/{id}/result;
- client    the side of the executor: a request to the engine of its slot, its wait and its file (engine_request;
            it needs httpx, the extra "executors").

Standard library only (but client): the images of the real engines install this package without its dependencies.
"""

from .base import EngineError, Invalid, integer, is_oom, text, tqdm_progress
from .settings import EngineSettings, flag

__all__ = ["EngineError", "EngineSettings", "Invalid", "flag", "integer", "is_oom", "text", "tqdm_progress"]
