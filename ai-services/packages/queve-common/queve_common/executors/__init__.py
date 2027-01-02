"""The base of the executors of parts (docs/design/custom-services.md, 2.5): what a step that runs on a node needs,
without the agent nor the rest of worker/, so that the executor of a GPU service is written and tested alone
(gpu-services/<name>/executor/; docs/service-development-guide.md, 12).

- base     the context of a part (Context), the errors of a step (Permanent, Busy, Cancelled) and their register (handler);
- audio    audio with ffmpeg (its duration, its silences, its pieces cut and joined), for the images that have it;
- marks    the watermark and the signature of the final file of a job (docs/design/content-marking.md);
- server   the small HTTP server that the agent of the node calls for each part (Executor, make_server, serve).

It needs httpx (the extra "executors" of the package): the client of the model servers and of the files of a part.
"""

from .base import HANDLERS, Busy, Cancelled, Context, Handler, Permanent, handler, provider_model

__all__ = ["HANDLERS", "Busy", "Cancelled", "Context", "Handler", "Permanent", "handler", "provider_model"]
