"""The priority with which an engine takes a request (docs/operations-guide.md, 7.2): vLLM, with --scheduling-policy priority,
serves first the lowest `priority` of the body. Only queve says it (the worker, of its deferred parts, and the owner of a lent
server, of what queve asks it): the door and the executor of the deferred calls take out what a client put there."""

from __future__ import annotations

FIELD = "priority"
# Where the SDK of OpenAI and LiteLLM take more fields for the body: a LiteLLM behind would send them on as its own.
MORE = "extra_body"


def drop(body: dict) -> bool:
    """Take the priority out of a request, in place, also from its `extra_body`. Whether it had one."""
    found = False
    inside: object = body
    while isinstance(inside, dict):
        if FIELD in inside:
            del inside[FIELD]
            found = True
        inside = inside.get(MORE)
    return found
