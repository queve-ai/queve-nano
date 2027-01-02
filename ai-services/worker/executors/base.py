"""What the worker does with each kind of part: the base of the executors, which is in the package that the pieces
share (queve_common.executors; docs/design/custom-services.md, 2.5), so that the executor of a GPU service is tested
without worker/. Here, the self-test. A handler gets the context of the part and returns the path of its result (or
None) and what it consumed.

Handlers raise Permanent for errors that a retry would not fix (an input that is not valid);
any other exception lets the service retry the part, on another worker if there is one.
"""

from __future__ import annotations

import json
import time

from queve_common.executors.base import HANDLERS, Cancelled, Context, Handler, Permanent, handler

__all__ = ["HANDLERS", "Cancelled", "Context", "Handler", "Permanent", "handler"]


# Self-test (no models): see portal/jobs/queue/kinds.py, SelfTest.

@handler("selftest.split")
def selftest_split(ctx: Context):
    text = ctx.input.read_text()
    out = ctx.output()
    out.write_text(json.dumps({"lines": [line for line in text.splitlines() if line.strip()]}))
    return out, {"characters": len(text)}


@handler("selftest.run")
def selftest_run(ctx: Context):
    text = ctx.input.read_text()
    delay = float(ctx.params.get("delay", 0) or 0)
    if delay:
        time.sleep(delay)
    out = ctx.output()
    out.write_text(text.upper())
    return out, {"characters": len(text)}
