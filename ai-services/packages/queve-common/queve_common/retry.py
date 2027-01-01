"""One more try of the calls between the pieces of queve when the connection fails (docs/design/
software-architecture.md, 2.3, the update without a cut).

In a relay of replicas the old one closes its listening socket at SIGTERM: a new connection is refused and the client
goes to the other replica (the DNS of Docker gives both), but one that was already in the queue of its listening
socket, or open, is closed without an answer. That request is asked once more, after a short wait, if asking it twice
does nothing more than asking it once: a GET, HEAD, PUT, DELETE or OPTIONS, a request with a key of idempotency, or one
that its caller says only asks (a POST that reads, or whose receiver keeps it once). Never a POST that could charge
twice. A timeout is not a failure of the connection: the other side may be doing it.

The rule is here; each client says which of the errors of its library are of the connection (this module, those of
the standard library).
"""

from __future__ import annotations

import asyncio
import http.client
import logging
import time
import urllib.error
from collections.abc import Awaitable, Callable, Mapping
from typing import TypeVar

log = logging.getLogger("queve_common.retry")
T = TypeVar("T")

IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "PUT", "DELETE", "OPTIONS"})
IDEMPOTENCY_KEY = "Idempotency-Key"
WAIT = 0.2      # seconds before the second try: what the DNS of Docker and the proxy take to see the replica go


def repeatable(method: str, headers: Mapping[str, str] | None = None, idempotent: bool | None = None) -> bool:
    """Whether a request may be asked twice: what its caller says, or else by its method or a key of idempotency."""
    if idempotent is not None:
        return idempotent
    return method.upper() in IDEMPOTENT_METHODS or any(k.lower() == IDEMPOTENCY_KEY.lower() for k in headers or ())


def connection_failed(error: BaseException) -> bool:
    """An error of the standard library (urllib, http.client, socket) that says the connection was refused or closed
    before the answer; not a timeout nor an answer with an error."""
    if isinstance(error, urllib.error.HTTPError):
        return False
    if isinstance(error, urllib.error.URLError):
        error = error.reason if isinstance(error.reason, BaseException) else error
        if isinstance(error, urllib.error.URLError):
            return False
    if isinstance(error, TimeoutError):
        return False
    return isinstance(error, (ConnectionError, http.client.RemoteDisconnected))


def once(call: Callable[[], T], repeat: bool, failed: Callable[[BaseException], bool],
         sleep: Callable[[float], object] = time.sleep, wait: float = WAIT) -> T:
    """call(), and once more after `wait` if it may be repeated and failed with an error of the connection."""
    try:
        return call()
    except Exception as e:
        if not (repeat and failed(e)):
            raise
        log.info("the connection failed (%s): once more", type(e).__name__)
    sleep(wait)
    return call()


async def once_async(call: Callable[[], Awaitable[T]], repeat: bool, failed: Callable[[BaseException], bool],
                     wait: float = WAIT) -> T:
    """The same, for a coroutine: `call` makes a new one for each try."""
    try:
        return await call()
    except Exception as e:
        if not (repeat and failed(e)):
            raise
        log.info("the connection failed (%s): once more", type(e).__name__)
    await asyncio.sleep(wait)
    return await call()
