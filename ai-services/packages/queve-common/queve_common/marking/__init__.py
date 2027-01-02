"""The marking of what queve generates with AI (art. 50.2 of the AI Act; docs/design/content-marking.md): a manifest of
C2PA signed by queve (the action c2pa.created with the digital source type trainedAlgorithmicMedia, the system, the
model and its version, and the date) and, under it, the unsigned metadata of each format for the readers that do not
understand C2PA (metadata.py). Under both, the invisible watermark in the content itself (watermark/), which goes in first,
so that the manifest signs the final bytes, and is all that Opus, AAC and PCM carry. And, only if who generates asks for it, a visible label
(label.py), before them all.

Where it marks (docs/design/content-marking.md, 2): inside each GPU service, at the output of its engine (the marking
proxy, proxy.py, in front of LocalAI and Speaches), and in the steps of the executors that make the final file of a
job (images.merge, speech.merge, video.merge, music.merge). Never in the door.

Its settings, from the environment of the process:

    CONTENT_MARKING_ENABLED   false: nothing is marked (a deployment exempt of the obligation); by default, true
    CONTENT_SIGNING_CHAIN     the leaf that signs and its intermediate, PEM in base64 (scripts/_common.sh, compose)
    CONTENT_SIGNING_KEY       the key of the leaf, PKCS#8 PEM in base64
    CONTENT_SIGNING_DIR       or a folder with chain.pem and key.pem (the tests, a piece run by hand)
    CONTENT_SIGNING_TSA_URL   the time-stamping authorities (RFC 3161) of every signature; empty, none (stamps.py)
    CONTENT_WATERMARK_ENABLED false: without the watermark, only the metadata and the manifest (watermark/, its settings)
    QUEVE_RELEASE             the version of queve in the manifest

With marking on and without a signer, or without the tools of the watermark if it is on, mark() raises
MarkingUnavailable: nothing generated leaves unmarked. The
executors do not offer their marking steps then (queve_common.executors), so a node without the key of the signature
(a classroom) never takes them, and what it generates is signed by queve (the step content.mark, on its servers). It needs `c2pa-python` and `cryptography` (the extra "marking"), imported on first use.
"""

from __future__ import annotations

import base64
import datetime
import io
import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path

from . import metadata, stamps, watermark

SYSTEM = "queve"
DIGITAL_SOURCE_TYPE = metadata.DIGITAL_SOURCE_TYPE
# What it signs, by its media type: what C2PA embeds (c2pa-rs) among what the engines and the steps of queve give.
# Opus, AAC and PCM have no place for a manifest: only the watermark (docs/design/content-marking.md, 2.3).
FORMATS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "audio/mpeg": "mp3", "audio/flac": "flac",
           "audio/wav": "wav", "video/mp4": "mp4"}
ALIASES = {"audio/mp3": "audio/mpeg", "audio/x-wav": "audio/wav", "audio/wave": "audio/wav",
           "audio/x-flac": "audio/flac", "image/jpg": "image/jpeg", "audio/opus": "audio/ogg", "audio/x-aac": "audio/aac",
           "audio/l16": "audio/pcm"}
SUFFIXES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
            ".mp3": "audio/mpeg", ".flac": "audio/flac", ".wav": "audio/wav", ".mp4": "video/mp4",
            ".ogg": "audio/ogg"}
# The action of C2PA 2.3 of a watermark that does not name its manifest (it says the same in every content).
WATERMARKED = "c2pa.watermarked.unbound"


class MarkingUnavailable(RuntimeError):
    """Marking is on and this process has no signer, or no tools of the watermark: what it generates cannot leave."""


NotReadable = watermark.NotReadable


@dataclass(frozen=True)
class Origin:
    """Who made a content: the model (its name, as the catalog or the request gives it) and its version."""
    model: str
    version: str = ""

    def description(self) -> str:
        return f"Generado con inteligencia artificial ({self.model}) en {SYSTEM}."

    def tool(self) -> str:
        return f"{SYSTEM} ({self.model})"


def enabled() -> bool:
    return os.environ.get("CONTENT_MARKING_ENABLED", "true").strip().lower() not in ("false", "0", "no", "off")


def _credentials() -> tuple[bytes, bytes] | None:
    chain, key = os.environ.get("CONTENT_SIGNING_CHAIN", "").strip(), os.environ.get("CONTENT_SIGNING_KEY", "").strip()
    if chain and key:
        return base64.b64decode(chain), base64.b64decode(key)
    folder = os.environ.get("CONTENT_SIGNING_DIR", "").strip()
    if folder and (Path(folder) / "chain.pem").is_file() and (Path(folder) / "key.pem").is_file():
        return (Path(folder) / "chain.pem").read_bytes(), (Path(folder) / "key.pem").read_bytes()
    return None


def ready() -> bool:
    """Whether this process can give what it generates: marking off, or a signer and the tools of the watermark."""
    return not enabled() or _credentials() is not None and watermark.ready()


def mime_of(data: bytes) -> str | None:
    """The media type of some bytes by their magic numbers, among FORMATS."""
    if data.startswith(metadata.PNG_SIGNATURE):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    # A signed FLAC carries its manifest in an ID3 before it (c2pa-rs), as an MP3.
    if data.startswith(b"fLaC") or data[:3] == b"ID3" and len(data) > 10 \
            and data[10 + metadata.unsynchsafe(data[6:10]):][:4] == b"fLaC":
        return "audio/flac"
    if data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0 and data[1] & 0x06):
        return "audio/mpeg"
    if data[4:8] == b"ftyp":
        return "video/mp4"
    return None


def normal(mime: str | None) -> str | None:
    if not mime:
        return None
    mime = mime.split(";")[0].strip().lower()
    return ALIASES.get(mime, mime)


def markable(mime: str | None) -> bool:
    """Whether a type is signed with a manifest."""
    return normal(mime) in FORMATS


def marks(mime: str | None) -> bool:
    """Whether a type leaves with some mark: signed, or with the watermark alone (Opus, AAC and PCM), if it is on."""
    return markable(mime) or watermark.enabled() and normal(mime) in watermark.AUDIOS


# -- The signer, one per process --------------------------------------------------------------------------------------

_lock = threading.Lock()
_signers: dict[str | None, object] = {}


def _settings():
    import c2pa

    # Without a thumbnail: it would double the size of a small image, and the content is the thumbnail.
    return c2pa.Context.from_dict({"builder": {"thumbnail": {"enabled": False}}, "core": stamps.request_settings()})


def signer(authority: str | None = None):
    """The signer of C2PA of this process, made once from its credentials (ES256); with the address of a time-stamping
    authority, the one that asks it for the stamp of each signature. Several threads may sign with it at a time."""
    import c2pa

    with _lock:
        if authority not in _signers:
            credentials = _credentials()
            if credentials is None:
                raise MarkingUnavailable("content marking is on, but this process has no signer (CONTENT_SIGNING_CHAIN "
                                         "and CONTENT_SIGNING_KEY, or CONTENT_SIGNING_DIR)")
            chain, key = credentials
            _signers[authority] = c2pa.Signer.from_info(c2pa.C2paSignerInfo(
                c2pa.C2paSigningAlg.ES256, chain, key, authority.encode() if authority else None))
        return _signers[authority]


def reset() -> None:
    """Forget the signer and its time-stamping authorities (the tests, when they change the environment)."""
    with _lock:
        _signers.clear()
    stamps.reset()


def metrics() -> str:
    """What this process counts of its signatures, for Prometheus (stamps.lines)."""
    from .certs import load_chain

    credentials = _credentials() if enabled() else None
    return stamps.lines(load_chain(credentials[0])[0].not_valid_after_utc if credentials else None)


def manifest(origin: Origin, title: str = "", watermarked: bool = False) -> dict:
    """The manifest of C2PA of a content generated by queve, which says whether it has the watermark."""
    when = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    agent = {"name": origin.model, **({"version": origin.version} if origin.version else {})}
    return {
        "claim_generator_info": [{"name": SYSTEM, "version": os.environ.get("QUEVE_RELEASE", "") or "unknown"}],
        **({"title": title} if title else {}),
        "assertions": [{"label": "c2pa.actions.v2", "data": {"actions": [
            {"action": "c2pa.created", "digitalSourceType": DIGITAL_SOURCE_TYPE, "softwareAgent": agent,
             "when": when, "description": origin.description()},
            *([{"action": WATERMARKED, "when": when}] if watermarked else [])]}}],
    }


def is_marked(data: bytes, mime: str | None = None) -> bool:
    """Whether some bytes already carry a manifest of queve (signed or not, valid or not): marking twice would
    stack a second manifest on the first."""
    mime = normal(mime) or mime_of(data)
    if mime not in FORMATS:
        return False
    import c2pa

    try:
        active = c2pa.Reader(mime, io.BytesIO(data)).get_active_manifest() or {}
    except c2pa.C2paError:
        return False
    return any(g.get("name") == SYSTEM for g in active.get("claim_generator_info") or [])


def mark(data: bytes, origin: Origin, mime: str | None = None, title: str = "", again: bool = False, *,
         medium: str | None = None, rate: int = watermark.RATE, watermarked: bool | None = None) -> bytes:
    """The bytes with their marks: the watermark, the metadata of their format and the signed manifest, in this order. As
    they are with marking off, in a type without marks, or already signed by queve. `again`: signed whatever they bring
    (what comes from a node without the key: is_marked only reads the name of who signed, which anyone can write), and
    watermarked if they are not.

    `medium`: "music", for an audio that is not a speech. `rate`, that of a PCM. `watermarked`: whether who asks has
    already seen to the watermark (the merges, before they encode their result): True, it is there; False, there is none.
    None, this one puts it."""
    if not enabled():
        return data
    mime = normal(mime) or mime_of(data)
    if not marks(mime) or not again and is_marked(data, mime):
        return data
    if markable(mime):
        signer()                    # without it, MarkingUnavailable before the work of the watermark
    if watermarked is None and watermark.enabled():
        try:
            data = watermark.apply(data, mime, medium, rate, check=again)
        except watermark.Unavailable as e:
            raise MarkingUnavailable(str(e)) from e
        watermarked = True
    if not markable(mime):
        return data
    return sign(data, origin, mime, title, bool(watermarked))


def sign(data: bytes, origin: Origin, mime: str, title: str = "", watermarked: bool = False) -> bytes:
    """The bytes with the metadata of their format and the signed manifest, with its time stamp if there is who gives it
    (stamps.py)."""
    import c2pa

    data = metadata.add(data, mime, origin.description(), origin.tool())
    said = manifest(origin, title, watermarked)

    def attempt(authority: str | None) -> bytes:
        out = io.BytesIO()
        builder = c2pa.Builder(said, context=_settings())
        # Without the lock: a time-stamping authority that takes its time does not keep the other signatures waiting.
        builder.sign(signer(authority), mime, io.BytesIO(data), out)
        return out.getvalue()

    return stamps.signed(attempt, mime)


def mark_file(path: Path, origin: Origin, mime: str | None = None, *, medium: str | None = None,
              watermarked: bool | None = None) -> bool:
    """Mark a file in place; whether it changed."""
    mime = normal(mime) or SUFFIXES.get(path.suffix.lower())
    data = path.read_bytes()
    marked = mark(data, origin, mime, title=path.name, medium=medium, watermarked=watermarked)
    if marked is data:
        return False
    path.write_bytes(marked)
    return True


def watermark_file(path: Path, medium: str | None = None) -> bool:
    """The watermark alone, in place, in a piece of what a step is about to join or mix, if it does not have it (what the
    marking proxy or the step of an engine gave has it already); whether there is one, that is, whether it is on."""
    if not watermark.enabled():
        return False
    data = path.read_bytes()
    try:
        marked = watermark.apply(data, mime_of(data) or SUFFIXES.get(path.suffix.lower(), ""), medium, check=True)
    except watermark.Unavailable as e:
        raise MarkingUnavailable(str(e)) from e
    if marked is not data:
        path.write_bytes(marked)
    return True


def mark_answer(route: str, content_type: str, data: bytes, origin: Origin, rate: int = watermark.RATE) -> bytes:
    """The answer of a route of the models with what it generates marked (the calls and the batches that a node sends
    to its engine; docs/design/content-marking.md, 2.4): each image in base64 of a JSON of images/generations, or the
    body itself if it is an image or an audio; one without a place for a manifest (Opus, AAC, and PCM, at `rate`), with
    the watermark, if it does not have it: it has nothing else that says that the marking proxy gave it. Anything else (a
    text, a JSON of a chat), as it is."""
    kind = normal(content_type) or ""
    if route.strip("/").endswith("images/generations") and kind.endswith("json"):
        from .proxy import mark_images

        try:
            json.loads(data)
        except ValueError:
            return data
        return mark_images(data, origin)[0]
    if marks(kind):
        return mark(data, origin, kind, again=not markable(kind), rate=rate)
    return data


# -- Reading (the tests; the validator of step 3) ---------------------------------------------------------------------

@dataclass(frozen=True)
class Reading:
    """What the manifest of some bytes says: its state for c2pa-rs (Valid, Trusted or Invalid; None without one),
    whether it is of queve, the action that created the content, whether it says that it has the watermark, and whether it
    has a time stamp (of trust or not: who says that is the validator, verify/)."""
    state: str | None
    ours: bool
    action: dict
    manifest: dict
    failures: list
    watermarked: bool = False
    stamped: bool = False


def read(data: bytes, mime: str | None = None, anchors: str | None = None) -> Reading:
    """The manifest of some bytes, checked against the anchors of trust given (PEM): Trusted if its chain ends in
    one of them."""
    import c2pa

    mime = normal(mime) or mime_of(data)
    settings = {"verify": {"verify_trust": True}, "trust": {"user_anchors": anchors}} if anchors else {}
    try:
        reader = c2pa.Reader(mime, io.BytesIO(data), context=c2pa.Context.from_dict(settings))
    except c2pa.C2paError:
        return Reading(None, False, {}, {}, [])
    active = reader.get_active_manifest() or {}
    actions = [a for assertion in active.get("assertions") or []
               if assertion.get("label", "").startswith("c2pa.actions")
               for a in (assertion.get("data") or {}).get("actions") or []]
    created = next((a for a in actions if a.get("action") == "c2pa.created"), {})
    results = reader.get_validation_results() or {}
    codes = {kind: [f.get("code") for f in ((results.get("activeManifest") or {}).get(kind) or [])]
             for kind in ("failure", "success")}
    return Reading(reader.get_validation_state(),
                   any(g.get("name") == SYSTEM for g in active.get("claim_generator_info") or []),
                   created, json.loads(json.dumps(active)), codes["failure"],
                   any(a.get("action") == WATERMARKED for a in actions), "timeStamp.validated" in codes["success"])
