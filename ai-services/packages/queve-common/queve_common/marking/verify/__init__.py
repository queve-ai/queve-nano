"""The public validator and detector of what is generated with AI (docs/design/content-marking.md, 6): what the manifest of
C2PA of a file says, who signed it, and whether it carries the watermark of queve. Anyone may send it a file, so every file
is taken for hostile: it is opened only in a process of its own (check.py), which lives as long as the check, in a service
of Compose without secrets, database nor way out (server.py, content-verify). This module is what both share: the limits,
the types, the lists of trust and the answer.

    CONTENT_VERIFY_MAX_MB         the largest file (50)
    CONTENT_VERIFY_SECONDS        how long a check may last before its processes are killed (30)
    CONTENT_VERIFY_SIMULTANEOUS   how many files are checked at a time (2); the others wait a little, or get a 503
    CONTENT_SIGNING_ROOTS         the roots of queve, PEM in base64 (scripts/_common.sh); empty, nothing is «of queve»
    CONTENT_SIGNING_TSA_ROOTS     the roots of the time-stamping authorities of the deployment that are not in the list of
                                  C2PA, PEM in base64; empty, only that list
    CONTENT_SIGNING_RETIRED       its retired certificates, JSON in base64 (retired, below)

The lists of C2PA (trust/) are fixed files of the package, with their source, date and sums (trust/sources.json), which
scripts/content-trust.py brings up to date: nothing is downloaded when it runs."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from .. import mime_of

TRUST = Path(__file__).parent / "trust"
SIGNERS, TIMESTAMPS = "C2PA-TRUST-LIST.pem", "C2PA-TSA-TRUST-LIST.pem"

# What a file may ask of the check, besides its size. An image of a telephone has up to 50 million points.
MAX_IMAGE_PIXELS = 50_000_000
MAX_FRAME_PIXELS = 4096 * 2304
MAX_DURATION = 600                  # seconds of an audio or a video
# The formats: the demuxer of ffmpeg of each one, the only one that may open it (a playlist or a list of files to join,
# which make ffmpeg open others, are not among them); None, an image, for Pillow.
FORMATS = {"image/png": None, "image/jpeg": None, "image/webp": None, "audio/mpeg": "mp3", "audio/flac": "flac",
           "audio/wav": "wav", "audio/ogg": "ogg", "audio/aac": "aac", "video/mp4": "mov", "video/webm": "matroska"}
# Those without a place for a manifest of C2PA (c2pa-rs): only the watermark can be looked for.
WITHOUT_MANIFEST = ("audio/ogg", "audio/aac", "video/webm")
# The brands of the images that share the container of MP4 (HEIF, AVIF), which are not checked.
_IMAGE_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif", b"avis")

MAX_TEXT = 200                      # of each text that a manifest brings
WATERMARK_STATES = ("found", "not_found", "not_checked")


class Refused(Exception):
    """A file that is not checked, with its code: too_large, too_long, unsupported, unreadable."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _number(name: str, default: int) -> int:
    return int(os.environ.get(name, "").strip() or default)


def max_bytes() -> int:
    return _number("CONTENT_VERIFY_MAX_MB", 50) * 1024 * 1024


def max_seconds() -> int:
    return _number("CONTENT_VERIFY_SECONDS", 30)


def simultaneous() -> int:
    return _number("CONTENT_VERIFY_SIMULTANEOUS", 2)


def type_of(head: bytes) -> str | None:
    """The type of a file by its first bytes, among FORMATS: never by its name nor by what who sends it says."""
    if head[4:8] == b"ftyp" and head[8:12] in _IMAGE_BRANDS:
        return None
    if head[:4] == b"OggS":
        return "audio/ogg"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    if len(head) > 1 and head[0] == 0xFF and head[1] & 0xF6 == 0xF0:
        return "audio/aac"
    return mime_of(head)


# -- The certificates ---------------------------------------------------------------------------------------------------

def _from_base64(name: str) -> str:
    try:
        return base64.b64decode(os.environ.get(name, "").strip()).decode()
    except (binascii.Error, UnicodeDecodeError):
        return ""


def roots() -> str:
    """The roots of queve (PEM), those of before too while something signed under them is around."""
    return _from_base64("CONTENT_SIGNING_ROOTS")


def tsa_roots() -> str:
    """The roots (PEM) of the time-stamping authorities that this deployment trusts besides those of the list of C2PA: they
    only say when something was signed, never by whom."""
    return _from_base64("CONTENT_SIGNING_TSA_ROOTS")


def certificates(pem: str) -> list[tuple[str, bytes]]:
    """Each certificate of a PEM: its text and its DER."""
    found = re.findall(r"-----BEGIN CERTIFICATE-----\s+(.*?)-----END CERTIFICATE-----", pem, re.S)
    return [(f"-----BEGIN CERTIFICATE-----\n{body.strip()}\n-----END CERTIFICATE-----\n",
             base64.b64decode("".join(body.split()))) for body in found]


def fingerprint(der: bytes) -> str:
    """SHA-256, as openssl writes it."""
    return hashlib.sha256(der).digest().hex(":").upper()


def retired() -> list[dict]:
    """The certificates of queve that no longer count, although they have not expired (decision CA3: a published list, no
    OCSP nor CRL): [{"serial": "<hexadecimal, as openssl>", "retired_at": "2027-03-01T00:00:00Z", "reason": "…"}]. A list
    that is there and cannot be read is an error: it would let pass what it retires."""
    text = os.environ.get("CONTENT_SIGNING_RETIRED", "").strip()
    if not text:
        return []
    return check_retired(base64.b64decode(text))


def check_retired(data: bytes | str) -> list[dict]:
    listed = json.loads(data)
    if not isinstance(listed, list):
        raise ValueError("the retired certificates are a list")
    for item in listed:
        int(item["serial"].replace(":", ""), 16)
        if moment(item["retired_at"]) is None:
            raise ValueError(f"retired_at of {item['serial']} is not a moment with its zone")
    return [{"serial": i["serial"], "retired_at": i["retired_at"], "reason": i.get("reason", "")} for i in listed]


def moment(text) -> datetime | None:
    """A moment of RFC 3339 with its zone, or None."""
    try:
        at = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else None


def sources() -> dict:
    """Where the lists of trust come from, when, and their sums."""
    return json.loads((TRUST / "sources.json").read_text())


def reader_settings() -> dict:
    """What c2pa-rs is told: which signers it trusts and by which list, and never to ask anything of the network, whatever
    the file says (by default it follows the address of a remote manifest)."""
    def anchors(pem: str, name: str, kind: str) -> list[dict]:
        return [{"trust_anchors": pem, "trust_uri": name, "trust_kind": kind}] if pem.strip() else []

    return {
        "verify": {"verify_trust": True, "verify_timestamp_trust": True, "remote_manifest_fetch": False, "ocsp_fetch": False},
        "core": {"allowed_network_hosts": [], "max_decompressed_manifest_size_in_mb": 16},
        "trust": {"anchors": [*anchors(roots(), "queve", "manifest"),
                              *anchors((TRUST / SIGNERS).read_text(), "c2pa", "manifest"),
                              *anchors((TRUST / TIMESTAMPS).read_text(), "tsa", "tsa"),
                              *anchors(tsa_roots(), "tsa-of-the-deployment", "tsa")]},
    }


# -- The answer -----------------------------------------------------------------------------------------------------------

def text(value) -> str:
    """A text of a manifest, which anyone may have written: one line, short, and without the characters that are not
    seen or that turn the direction of the writing."""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    kept = "".join(" " if c.isspace() else c for c in str(value)[:MAX_TEXT * 4]
                   if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn"))
    kept = " ".join(kept.split())
    return kept if len(kept) <= MAX_TEXT else kept[:MAX_TEXT - 1] + "…"


def _retired(serial, signed_at: datetime | None) -> bool:
    """Whether a certificate of queve no longer counts for a signature: retired, unless a trusted time stamp says that it
    signed before."""
    for item in retired():
        if str(serial) == str(int(item["serial"].replace(":", ""), 16)):
            return signed_at is None or signed_at >= moment(item["retired_at"])
    return False


def outcome_of(found: dict) -> str:
    """What the signature of a file is, from what c2pa-rs said (check.manifest_of):

    queve       signed by queve, and as it left it
    retired     signed with a certificate of queve that was retired later
    recognized  signed by who is in the list of trust of C2PA, and as they left it
    unknown     the signature is right, but it is not known who signed it
    expired     the certificate of the signature has expired, and no trusted time stamp says when it signed
    altered     the content, or the manifest, is not the one that was signed
    none        no manifest
    not_checked the manifest could not be read"""
    state = found.get("state")
    if state in ("none", "not_checked"):
        return state
    if state == "Trusted":
        if found.get("list") == "queve":
            return "retired" if _retired(found.get("serial"), moment(found.get("signed_at"))) else "queve"
        return "recognized" if found.get("list") == "c2pa" else "unknown"
    if state == "Valid":
        return "unknown"
    # An expired certificate is not trusted either; with anything else that failed, the content is not what was signed.
    failures = set(found.get("failures") or [])
    return "expired" if failures - {"signingCredential.untrusted"} == {"signingCredential.expired"} else "altered"


def answer(mime: str, found: dict, watermark: str) -> dict:
    """The result of a check. Of an altered file, nothing of what its manifest says: it is worth nothing."""
    outcome = outcome_of(found)
    signed = outcome in ("queve", "retired", "recognized", "unknown", "expired")
    name, version = text(found.get("generator")), text(found.get("generator_version"))
    model, model_version = text(found.get("model")), text(found.get("model_version"))
    created = moment(found.get("created_at"))
    signed_at = moment(found.get("signed_at"))
    return {
        "outcome": outcome,
        "type": mime,
        "signer": {
            "name": text(found.get("signer")), "organization": text(found.get("organization")),
            "signed_at": signed_at.isoformat() if signed_at else None} if signed else None,
        "manifest": {
            "system": f"{name} {version}".strip(), "model": f"{model} {model_version}".strip(),
            "created_at": created.isoformat() if created else None,
            "ai_generated": bool(found.get("ai_generated")),
            "declares_watermark": bool(found.get("declares_watermark"))} if signed else None,
        "remote_manifest": bool(found.get("remote")),
        "manifest_supported": mime not in WITHOUT_MANIFEST,
        "watermark": watermark if watermark in WATERMARK_STATES else "not_checked",
    }
