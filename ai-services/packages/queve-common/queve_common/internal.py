"""The credentials of the processes of queve that run services (docs/design/software-architecture.md, 2.18): each one
has its own, derived from the secret of the Governance (QUEVE_SERVICES_TOKEN), in the header TOKEN of its calls inside
the network of the deployment, never through the proxy (it answers 404 to /internal/).

From the other secrets of queve that such a process would need, what it gets is derived too, for it alone (events_key,
process_secret_key): it opens nothing of another process, and the secret does not come out of it (scripts/features.py,
credentials).

Made only with the standard library, as the rest of the package.
"""

from __future__ import annotations

import hashlib
import hmac

TOKEN = "X-Queve-Service-Token"
# The processes that run services (docs/design/software-architecture.md, 2.18): the
# portal (the Governance, with the services that it runs itself) and the services host.
PORTAL = "portal"
HOST = "services"


def authorised(expected: str, given: str | None) -> bool:
    """Whether a request carries the credential; never without one configured."""
    return bool(expected) and hmac.compare_digest(expected, given or "")


def process_credential(secret: str, process: str) -> str:
    """The credential of a process that runs services (X-Queve-Service-Token of the SDK and of the public API):
    `<process>.<HMAC-SHA256 of its name with the secret of the Governance>` (QUEVE_SERVICES_TOKEN), so that each process
    has its own and the Governance, which keeps the secret, tells which one calls (process_of) without saving any.
    Empty without the secret."""
    if "." in process or not process:
        raise ValueError(f"the name of a process has no dots: {process!r}")
    if not secret:
        return ""
    return process + "." + hmac.new(secret.encode(), b"queve-process:" + process.encode(), hashlib.sha256).hexdigest()


def _derived(secret: str, purpose: str, name: str) -> str:
    return hmac.new(secret.encode(), f"{purpose}:{name}".encode(), hashlib.sha256).hexdigest() if secret else ""


def events_key(secret: str, process: str) -> str:
    """The key that signs the events that queve gives to the services of a process, from that of all of them
    (QUEVE_SERVICES_EVENTS_KEY): who receives them checks them, and signs none for another process."""
    return _derived(secret, "queve-events", process)


def process_secret_key(secret: str, process: str) -> str:
    """The SECRET_KEY of Django of a process of services, from that of the portal (PORTAL_SECRET_KEY): with it nobody
    signs a session, a link or a code of the portal."""
    return _derived(secret, "queve-django", process)


def process_of(secret: str, given: str | None) -> str | None:
    """The process whose credential is `given` (process_credential with this secret), or None."""
    name = (given or "").split(".", 1)[0]
    if not secret or not name or "." not in (given or ""):
        return None
    return name if authorised(process_credential(secret, name), given) else None
