"""The ticket of a decision (docs/design/custom-services.md, 1.1): what the Governance decided about a request, signed,
so that whoever holds it (the door, later) can trust it without asking again until it expires. A JWT (RFC 7519) with
HS256 under QUEVE_TICKET_KEY, a secret of its own (not the one of the internal API), made only with the standard
library. Its claims:

    prj   the project (its identifier)          per   the person (their subject; empty in the public use)
    mdl   the model asked for                   lane  the lane: interactive (for now)
    pri   the priority of the request           plist the number of the list of prices in force
    exp   when it expires (seconds since 1970)  jti   its own identifier

The portal signs it (projects/decisions.py); verify() is what a piece that receives one uses."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid

ALGORITHM = "HS256"
HEADER = {"alg": ALGORITHM, "typ": "JWT"}
CLAIMS = ("prj", "per", "mdl", "lane", "pri", "plist", "exp", "jti")


class Invalid(Exception):
    """The ticket is not one of queve: badly formed, signed with another secret or another algorithm, or expired."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _json(value: dict) -> str:
    return _b64(json.dumps(value, separators=(",", ":"), sort_keys=True).encode())


def _signature(key: str, signing_input: str) -> str:
    return _b64(hmac.new(key.encode(), signing_input.encode(), hashlib.sha256).digest())


def sign(key: str, *, project: str, person: str, model: str, lane: str, priority: str, price_list: int | None,
         ttl: int, now: float | None = None) -> str:
    """A ticket valid for `ttl` seconds from `now`. Never without a key."""
    if not key:
        raise ValueError("a ticket needs its key (QUEVE_TICKET_KEY)")
    claims = {"prj": project, "per": person, "mdl": model, "lane": lane, "pri": priority, "plist": price_list,
              "exp": int((now if now is not None else time.time()) + ttl), "jti": uuid.uuid4().hex}
    signing_input = f"{_json(HEADER)}.{_json(claims)}"
    return f"{signing_input}.{_signature(key, signing_input)}"


def verify(key: str, token: str, now: float | None = None) -> dict:
    """The claims of a ticket signed with `key` that has not expired; Invalid otherwise. Never without a key."""
    if not key or not isinstance(token, str):
        raise Invalid("no key or no ticket")
    parts = token.split(".")
    if len(parts) != 3:
        raise Invalid("not a JWT")
    header_part, claims_part, given = parts
    if not hmac.compare_digest(_signature(key, f"{header_part}.{claims_part}"), given):
        raise Invalid("wrong signature")
    try:
        header = json.loads(_unb64(header_part))
        claims = json.loads(_unb64(claims_part))
    except ValueError as e:
        raise Invalid("badly formed") from e
    if not isinstance(header, dict) or header.get("alg") != ALGORITHM or not isinstance(claims, dict):
        raise Invalid("another algorithm")
    if set(claims) != set(CLAIMS):
        raise Invalid("other claims")
    expires = claims.get("exp")
    if not isinstance(expires, int) or expires <= (now if now is not None else time.time()):
        raise Invalid("expired")
    return claims
