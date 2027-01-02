"""The signature of the events that a piece of queve sends to another by webhook (docs/design/software-architecture.md,
2.12): «t=<seconds>,v1=<hex>» in the header SIGNATURE, with the HMAC-SHA256 of «<seconds>.<body>» under the secret of
the consumer. The time goes inside what is signed, so that an old request cannot be sent again after TOLERANCE; the
identifier of the event (header DELIVERY) lets the consumer take each one only once.

The portal signs them (portal/events/webhooks.py); a service outside the portal checks them with verify().
"""

from __future__ import annotations

import hashlib
import hmac
import time

SIGNATURE = "X-Queve-Signature"
EVENT = "X-Queve-Event"          # the type of the event, as in its body
DELIVERY = "X-Queve-Delivery"    # the identifier of the event, the same in every attempt
TOLERANCE = 300                  # seconds


def _digest(secret: str, timestamp: int, body: bytes) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def sign(secret: str, body: bytes, now: float | None = None) -> str:
    """The value of the header SIGNATURE for `body`, sent at `now`."""
    timestamp = int(now if now is not None else time.time())
    return f"t={timestamp},v1={_digest(secret, timestamp, body)}"


def verify(secret: str, body: bytes, value: str, now: float | None = None, tolerance: int = TOLERANCE) -> bool:
    """Whether `value` signs `body` with `secret`, sent less than `tolerance` seconds from `now`; never without a
    secret."""
    if not secret or not value:
        return False
    parts = dict(part.split("=", 1) for part in value.split(",") if "=" in part)
    try:
        timestamp = int(parts.get("t", ""))
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - timestamp) > tolerance:
        return False
    return hmac.compare_digest(_digest(secret, timestamp, body), parts.get("v1", ""))
