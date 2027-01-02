"""The time stamp (RFC 3161) of each signature (docs/design/content-marking.md, 4.1): who puts it, what is done when it does
not come, and what is counted of it. With the stamp of an authority that the validator trusts, what queve signs is
recognised after its leaf, of 90 days, expires; without it, it is not, and nothing mends it later.

c2pa-rs asks for the stamp itself, inside the signature: a POST with the hash of the signature, never the content. What
it does by itself, measured with c2pa-python 0.39.2 (c2pa-rs 0.92.9): three attempts of 10 s each, 31 s with an authority
that does not answer, and then the signature fails, not only its stamp. Its settings bound it (request_settings): one
attempt, with a time for all of it (the name, the connection and an answer that comes in drips). What it gets, it
checks: another nonce, another hash or garbage are an error. Whether the authority is of trust, it does not say.

So marking.sign() asks for it here, and a failure never stops a content:

    CONTENT_SIGNING_TSA_URL       the authorities, separated by spaces: the first and its fallbacks; empty, no stamp
    CONTENT_SIGNING_TSA_SECONDS   how long each one may take (5); less where someone waits (the marking proxies)
    CONTENT_SIGNING_TSA_ROOTS     the roots of those that are not in the list of C2PA, PEM in base64 (verify/)

- each authority is asked once, one after another; if none answers, the content is signed without a stamp and counted;
- after LIMIT failures in a row, an authority is not asked for REST seconds; then one signature tries it again, alone;
- the first stamp of an authority, and one every CHECKED seconds, is read as the validator reads it: one that it would not
  trust is a failure too, seen now and not when the leaf expires.

What it counts, for Prometheus (lines(); GET /metrics/marking of the marking proxies and of the executors): the check
«stamps» of «Salud» reads it (portal/health/checks.py). In the log, the name of the authority and the kind of failure,
nothing of the content."""

from __future__ import annotations

import datetime
import io
import json
import logging
import os
import threading
import time
from collections import Counter
from urllib.parse import urlsplit

log = logging.getLogger("queve.marking.stamps")

LIMIT = 3               # failures in a row before an authority rests
REST = 300              # seconds that it rests
CHECKED = 3600          # seconds between two looks at whether its stamps are of trust
SECONDS = 5.0
# How an authority fails: it does not answer in its time, it cannot be reached, it answers an error of HTTP, what it
# answers is not a stamp of what was asked, or its stamp is not of an authority that the validator trusts.
REASONS = ("timeout", "unreachable", "http", "invalid", "untrusted")

_lock = threading.Lock()


class Authority:
    """A time-stamping authority as this process sees it."""

    def __init__(self, url: str):
        self.url = url
        self.name = urlsplit(url).hostname or "?"       # for the log and the metrics: an address may carry a password
        self.failures = 0           # in a row
        self.until = 0.0            # it rests until then
        self.checked = 0.0          # when one of its stamps was last seen to be of trust; 0, never

    def take(self) -> bool:
        """Whether a signature may ask it now. After its rest, only the first one that comes."""
        now = time.monotonic()
        with _lock:
            if self.failures < LIMIT:
                return True
            if now < self.until:
                return False
            self.until = now + REST
            return True

    def worked(self) -> None:
        with _lock:
            rested, self.failures = self.failures >= LIMIT, 0
        if rested:
            log.info("the time-stamping authority %s stamps again", self.name)

    def failed(self, reason: str) -> None:
        with _lock:
            # One without trust will not have it in the next signature.
            self.failures = max(self.failures + 1, LIMIT if reason == "untrusted" else 0)
            rests = self.failures >= LIMIT
            if rests:
                self.until = time.monotonic() + REST
            _failures[self.name, reason] += 1
        log.warning("the time-stamping authority %s failed (%s)%s", self.name, reason,
                    f"; not asked for {REST} s" if rests else "")

    def due(self) -> bool:
        return not self.checked or time.monotonic() - self.checked > CHECKED


_authorities: list[Authority] | None = None
_failures: Counter = Counter()          # (name of the authority, reason)
_signatures = {True: 0, False: 0}       # with a stamp, and without
_last_without = False                   # whether the last signature has none


def authorities() -> list[Authority]:
    """Those of the environment, in order, made once."""
    global _authorities
    with _lock:
        if _authorities is None:
            _authorities = [Authority(url) for url in os.environ.get("CONTENT_SIGNING_TSA_URL", "").split()]
        return _authorities


def reset() -> None:
    """Forget them and what was counted (marking.reset, the tests)."""
    global _authorities, _last_without
    with _lock:
        _authorities, _last_without = None, False
        _failures.clear()
        _signatures.update({True: 0, False: 0})


def seconds() -> float:
    return float(os.environ.get("CONTENT_SIGNING_TSA_SECONDS", "").strip() or SECONDS)


def request_settings() -> dict:
    """The settings of c2pa-rs (`core`) that bound the request of a stamp: one attempt, its whole time and no redirection."""
    return {"time_stamp_request_attempts": 1, "time_stamp_retry_delay_in_ms": 0,
            "time_stamp_request_timeout_in_ms": max(int(seconds() * 1000), 1), "allow_redirects": False}


def reason_of(error: Exception, took: float) -> str:
    """The kind of failure, of REASONS, from what c2pa-rs says, which is not kept: it carries the address."""
    said = str(error)
    if "HTTP error" in said or "HTTP redirect" in said:
        return "http"
    if "http resolver" in said:
        return "timeout" if took >= seconds() * 0.9 else "unreachable"
    return "invalid"


def trusted(data: bytes, mime: str) -> bool:
    """Whether the validator would trust the stamp of a signed content, with the same lists (verify.reader_settings)."""
    import c2pa

    from . import verify

    with c2pa.Reader(mime, io.BytesIO(data), context=c2pa.Context.from_dict(verify.reader_settings())) as reader:
        results = json.loads(reader.detailed_json()).get("validation_results") or {}
    return any(i.get("code") == "timeStamp.trusted" for i in (results.get("activeManifest") or {}).get("success") or [])


def signed(attempt, mime: str) -> bytes:
    """A content signed with the stamp of the first authority that gives one, or without it. `attempt(url)` signs with the
    stamp of that address, or without any (None), and raises if it cannot. An error counts as one of the authority only if
    the content can be signed otherwise: if not, it is not hers, and it is raised."""
    import c2pa

    global _last_without
    failed: list[tuple[Authority, str]] = []
    out = None
    for authority in authorities():
        if not authority.take():
            continue
        started = time.monotonic()
        try:
            out = attempt(authority.url)
        except c2pa.C2paError as e:
            failed.append((authority, reason_of(e, time.monotonic() - started)))
            continue
        if authority.due():
            if not trusted(out, mime):
                failed.append((authority, "untrusted"))
                out = None
                continue
            authority.checked = time.monotonic()
        authority.worked()
        break
    stamped = out is not None
    if not stamped:
        out = attempt(None)
    for authority, reason in failed:
        authority.failed(reason)
    with _lock:
        _signatures[stamped] += 1
        _last_without = not stamped
    return out


# -- What is counted ------------------------------------------------------------------------------------------------------

def lines(expires: datetime.datetime | None = None) -> str:
    """The metrics of the signatures of this process, in the text format of Prometheus. `expires`: until when its leaf is
    valid, that is, until when what has no stamp is recognised. Every series from the start, at 0: one that appears with
    its first failure has no increase."""
    listed = authorities()
    with _lock:
        out = ["# HELP queve_marking_signatures_total Contents signed, with and without a time stamp",
               "# TYPE queve_marking_signatures_total counter",
               *(f'queve_marking_signatures_total{{stamped="{str(k).lower()}"}} {v}' for k, v in _signatures.items()),
               "# HELP queve_marking_last_unstamped Whether the last content signed has no time stamp",
               "# TYPE queve_marking_last_unstamped gauge",
               f"queve_marking_last_unstamped {int(_last_without)}",
               "# HELP queve_marking_authorities Time-stamping authorities configured",
               "# TYPE queve_marking_authorities gauge",
               f"queve_marking_authorities {len(listed)}",
               "# HELP queve_marking_stamp_failures_total Requests of a time stamp that failed",
               "# TYPE queve_marking_stamp_failures_total counter"]
        for name in dict.fromkeys(a.name for a in listed):
            out += [f'queve_marking_stamp_failures_total{{authority="{name}",reason="{r}"}} {_failures[name, r]}'
                    for r in REASONS]
    if expires is not None:
        out += ["# HELP queve_marking_leaf_expires_timestamp_seconds When the leaf that signs expires",
                "# TYPE queve_marking_leaf_expires_timestamp_seconds gauge",
                f"queve_marking_leaf_expires_timestamp_seconds {int(expires.timestamp())}"]
    return "\n".join(out) + "\n"
