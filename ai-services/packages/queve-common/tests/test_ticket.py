"""The ticket of a decision: a JWT HS256 that only the standard library makes and checks."""

import base64
import hashlib
import hmac
import json

import pytest

from queve_common import ticket

KEY = "ticket-secret"


def make(now: float = 1000.0, ttl: int = 10, key: str = KEY) -> str:
    return ticket.sign(key, project="7k3m9x2q7a", person="kc-ana", model="llm-chat", lane="interactive",
                       priority="medium", price_list=3, ttl=ttl, now=now)


def part(value: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()


def test_it_carries_the_decision_until_it_expires():
    claims = ticket.verify(KEY, make(), now=1009.9)
    jti = claims.pop("jti")
    assert claims == {"prj": "7k3m9x2q7a", "per": "kc-ana", "mdl": "llm-chat", "lane": "interactive",
                      "pri": "medium", "plist": 3, "exp": 1010}
    assert len(jti) == 32 and ticket.verify(KEY, make(), now=1000)["jti"] != jti      # one per ticket


def test_it_is_a_standard_jwt_hs256():
    header, claims, signature = make().split(".")
    assert json.loads(base64.urlsafe_b64decode(header + "==")) == {"alg": "HS256", "typ": "JWT"}
    expected = hmac.new(KEY.encode(), f"{header}.{claims}".encode(), hashlib.sha256).digest()
    assert base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)) == expected


def test_what_is_not_verified():
    token = make()
    with pytest.raises(ticket.Invalid):
        ticket.verify(KEY, token, now=1010)                         # expired
    with pytest.raises(ticket.Invalid):
        ticket.verify("another", token, now=1001)                   # another secret
    with pytest.raises(ticket.Invalid):
        ticket.verify("", token, now=1001)                          # never without one
    header, claims, signature = token.split(".")
    forged = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
    forged["pri"] = "high"
    with pytest.raises(ticket.Invalid):
        ticket.verify(KEY, f"{header}.{part(forged)}.{signature}", now=1001)          # changed
    # Without a signature ("alg": "none") or with another algorithm, even if the HMAC were right.
    for alg in ("none", "HS512"):
        signing_input = f"{part({'alg': alg, 'typ': 'JWT'})}.{claims}"
        mac = base64.urlsafe_b64encode(hmac.new(KEY.encode(), signing_input.encode(), hashlib.sha256).digest())
        with pytest.raises(ticket.Invalid):
            ticket.verify(KEY, f"{signing_input}.{mac.rstrip(b'=').decode()}", now=1001)
    for broken in ("", "a.b", "a.b.c", None):
        with pytest.raises(ticket.Invalid):
            ticket.verify(KEY, broken, now=1001)
    with pytest.raises(ValueError):
        make(key="")
