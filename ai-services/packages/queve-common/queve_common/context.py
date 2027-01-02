"""The tokens of context (docs/design/software-architecture.md, 2.5): who calls a service, in which project and what
that project offers them, signed by the Governance (the portal, identity/context.py) with RS256. A service verifies
them here, with the public keys of the Governance (its JWKS, /.well-known/jwks.json), kept for some minutes: it does
not ask anybody in each request. Made only with the standard library, as the rest of the package.

    keys = Keys(url="http://portal:8000/.well-known/jwks.json")
    claims = verify(token, keys, issuer="https://queve.example/")

Its claims (all of them, always):

    iss       queve (its public address, with "/")      sub       the person (the subject of Keycloak)
    prj       the project (its identifier)               role      owner, member, admin or visitor
    services  what the project offers by web             api       what it offers by API
    create    who creates in each service in which people create: {"experts": "owners", ...}
    azp       who asked for it ("queve", or a client of the OAuth of queve)
    iat, exp  when it was given and when it expires (seconds since 1970)

And, only in the token of the execution of a deferred call to a service (docs/design/custom-services.md, 2.15), both:

    job       the deferred job whose execution it is      lane      its lane: deferred or very_low

In the local mode, without the Governance (AM, 6.6), LocalIssuer gives tokens of a fixed project and person, with a
key of its own that only its Keys know.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.request
from collections.abc import Callable
from functools import lru_cache

ALGORITHM = "RS256"
CLAIMS = {"iss": str, "sub": str, "prj": str, "role": str, "services": list, "api": list, "create": dict, "azp": str,
          "iat": int, "exp": int}
ROLES = ("owner", "member", "admin", "visitor")
# The lanes of the token of the execution of a deferred call (its claim `lane`, with `job`).
LANES = ("deferred", "very_low")
# EMSA-PKCS1-v1_5 (RFC 8017, 9.2): the DER of the DigestInfo of SHA-256, before the hash.
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


class Invalid(Exception):
    """The token is not one of queve: badly formed, with a key that is not published, with another algorithm, of
    another issuer, without its claims or expired."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _integer(text: str) -> int:
    return int.from_bytes(_unb64(text), "big")


def _encoded(size: int, signing_input: bytes) -> bytes:
    """What the signature of `signing_input` with a key of `size` bytes is once opened (RFC 8017, 9.2)."""
    digest = _SHA256_PREFIX + hashlib.sha256(signing_input).digest()
    return b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest


def rsa_verify(jwk: dict, signing_input: bytes, signature: bytes) -> bool:
    """RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017, 8.2.2), with the public key of a JWK: the signature, opened with the
    key, has to be exactly the encoding of the hash (never parsed, so nothing in it can be forged)."""
    try:
        n, e = _integer(jwk["n"]), _integer(jwk["e"])
    except (KeyError, TypeError, ValueError):
        return False
    size = (n.bit_length() + 7) // 8
    if size < 128 or len(signature) != size:            # keys of 1024 bits or more
        return False
    s = int.from_bytes(signature, "big")
    if s >= n:
        return False
    return hmac.compare_digest(pow(s, e, n).to_bytes(size, "big"), _encoded(size, signing_input))


class Keys:
    """The public keys of the Governance (a JWKS), by their identifier (kid): from its address (`url`) or from a
    function that gives the JWKS (`source`: the portal itself, or LocalIssuer). Kept `max_age` seconds; a key that is
    not known is looked for again at once (the key has just changed), but not more than once every `retry` seconds."""

    def __init__(self, url: str = "", source: Callable[[], dict] | None = None, max_age: int = 300, retry: int = 30,
                 timeout: float = 5):
        if not url and source is None:
            raise ValueError("the keys need their address or their source")
        self.url, self.source, self.max_age, self.retry, self.timeout = url, source, max_age, retry, timeout
        self._keys: dict[str, dict] = {}
        self._read_at = float("-inf")
        self._lock = threading.Lock()

    def _jwks(self) -> dict:
        if self.source is not None:
            return self.source()
        with urllib.request.urlopen(self.url, timeout=self.timeout) as response:  # noqa: S310 - the address of the Governance
            return json.loads(response.read())

    def _refresh(self, now: float) -> None:
        self._read_at = now
        try:
            found = self._jwks().get("keys", [])
        except (OSError, ValueError, AttributeError):
            return                                      # the ones known are kept until the next time
        self._keys = {k["kid"]: k for k in found if isinstance(k, dict) and k.get("kty") == "RSA" and k.get("kid")}

    def get(self, kid: str, now: float | None = None) -> dict | None:
        now = time.monotonic() if now is None else now
        with self._lock:
            old = now - self._read_at
            if old >= self.max_age or (kid not in self._keys and old >= self.retry):
                self._refresh(now)
            return self._keys.get(kid)


def verify(token: str, keys: Keys, issuer: str, now: float | None = None) -> dict:
    """The claims of a token of context of `issuer` signed with one of `keys` that has not expired; Invalid otherwise."""
    if not isinstance(token, str) or token.count(".") != 2:
        raise Invalid("not a JWT")
    header_part, claims_part, signature_part = token.split(".")
    try:
        header = json.loads(_unb64(header_part))
        claims = json.loads(_unb64(claims_part))
        signature = _unb64(signature_part)
    except ValueError as e:
        raise Invalid("badly formed") from e
    if not isinstance(header, dict) or header.get("alg") != ALGORITHM or not isinstance(claims, dict):
        raise Invalid("another algorithm")
    key = keys.get(str(header.get("kid", "")))
    if key is None:
        raise Invalid("a key that is not published")
    if not rsa_verify(key, f"{header_part}.{claims_part}".encode(), signature):
        raise Invalid("wrong signature")
    for name, kind in CLAIMS.items():
        if not isinstance(claims.get(name), kind) or (kind is int and isinstance(claims[name], bool)):
            raise Invalid(f"without its claim {name}")
    if claims["iss"] != issuer:
        raise Invalid("another issuer")
    if claims["role"] not in ROLES:
        raise Invalid("another role")
    if claims["exp"] <= (time.time() if now is None else now):
        raise Invalid("expired")
    if ("job" in claims or "lane" in claims) and not (
            isinstance(claims.get("job"), str) and claims["job"] and claims.get("lane") in LANES):
        raise Invalid("a job without its lane, or a lane without its job")
    return claims


def deferred(claims: dict) -> str:
    """The job of the token of the execution of a deferred call (its claim `job`), or "" for any other token."""
    return claims.get("job") or "" if isinstance(claims.get("job"), str) else ""


# -- The local mode: an issuer of its own ----------------------------------------------------------------------------

def _probable_prime(n: int) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d, r = d // 2, r + 1
    for _ in range(40):                                 # Miller-Rabin
        x = pow(secrets.randbelow(n - 3) + 2, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int, e: int) -> int:
    while True:
        candidate = secrets.randbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if _probable_prime(candidate) and (candidate - 1) % e:
            return candidate


@lru_cache(maxsize=1)
def _local_key(bits: int = 1024) -> tuple[int, int, int]:
    """(n, e, d): a key made when the process starts, which no other process knows."""
    e = 65537
    while True:
        p, q = _prime(bits // 2, e), _prime(bits // 2, e)
        n = p * q
        if p != q and n.bit_length() == bits:
            return n, e, pow(e, -1, (p - 1) * (q - 1))


class LocalIssuer:
    """The tokens of context of the local mode (AM, 6.6): a fixed project and person, with a key of this process. Only
    its own `keys` accept them: never the Governance's."""

    def __init__(self, project: str = "local", person: str = "local", role: str = "owner",
                 services: list[str] | None = None, api: list[str] | None = None, create: dict | None = None,
                 issuer: str = "http://localhost/", ttl: int = 300):
        self.project, self.person, self.role, self.issuer, self.ttl = project, person, role, issuer, ttl
        self.services, self.api, self.create = services or [], api or [], create or {}
        n, e, _ = _local_key()
        size = (n.bit_length() + 7) // 8
        self.jwk = {"kty": "RSA", "n": _b64(n.to_bytes(size, "big")), "e": _b64(e.to_bytes(3, "big")),
                    "kid": "local", "use": "sig", "alg": ALGORITHM}
        self.keys = Keys(source=lambda: {"keys": [self.jwk]})

    def token(self, now: float | None = None, **claims) -> str:
        issued = int(time.time() if now is None else now)
        payload = {"iss": self.issuer, "sub": self.person, "prj": self.project, "role": self.role,
                   "services": self.services, "api": self.api, "create": self.create, "azp": "local", "iat": issued,
                   "exp": issued + self.ttl, **claims}
        header = {"alg": ALGORITHM, "typ": "JWT", "kid": self.jwk["kid"]}
        signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(payload).encode())}"
        n, _, d = _local_key()
        size = (n.bit_length() + 7) // 8
        signature = pow(int.from_bytes(_encoded(size, signing_input.encode()), "big"), d, n).to_bytes(size, "big")
        return f"{signing_input}.{_b64(signature)}"
