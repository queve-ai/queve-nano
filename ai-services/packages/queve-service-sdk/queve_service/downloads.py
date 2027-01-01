"""A file of queve on disk, for a program with a key of API (docs/api-guide.md, 6.9): files.download. Straight from the store where it
is, if its project has direct access and the store is open to this machine (GET /api/queve/v1/files/{id}/location), decrypted here
with the key of that file; if not, or if that does not work, from queve (GET /v1/files/{id}/content), which decrypts it.

    from queve_service.files import download

    download("https://queve.example", key, "file-…", "clase.wav")
    download("https://queve.example", key, "file-…", "part.bin", start=0, end=1023)          a range, both ends included

**What is written is the file or nothing:** each piece is checked while it is decrypted and, whole, its SHA-256; it takes the place of
`target` only at the end. **The signed URL and the key are secrets:** they are in no log nor error of here. That is why the store is
asked with the client of the standard library and not with httpx, which writes the address of each request."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import logging
import os
import secrets
import ssl
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

from queve_common import objects
from queve_common.texts import texts_of

from .connection import refused_of
from .errors import Refused, Unavailable

t = texts_of(__file__)

log = logging.getLogger("queve_service.downloads")
FORMAT = "queve-sealed-1"
TIMEOUT = 60


class _Failed(Exception):
    """The store did not give it: why, without its address."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """What is signed is for that address and no other."""

    def redirect_request(self, *args, **kwargs):
        return None


class _There(objects.Bucket):
    """An object by its signed URL, read by ranges."""

    name = ""

    def __init__(self, url: str, size: int, verify: bool | str):
        if urlsplit(url).scheme not in ("https", "http"):
            raise _Failed("its address is not of the web")
        context = ssl.create_default_context(cafile=verify if isinstance(verify, str) else None)
        if verify is False:
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        self.url, self.length = url, size
        self.http = urllib.request.build_opener(_NoRedirects, urllib.request.HTTPSHandler(context=context))

    def size(self, key: str) -> int:
        return self.length

    def open(self, key: str, start: int | None = None, end: int | None = None):
        asked = urllib.request.Request(self.url, headers={"Range": f"bytes={start or 0}-{self.length - 1 if end is None else end}"})
        try:
            answer = self.http.open(asked, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001 - its text, or what it carries, may have the address
            raise _Failed(f"{type(e).__name__} {getattr(e, 'code', '')}".strip()) from None
        if answer.status != 206:
            answer.close()
            raise _Failed(f"it answers {answer.status}")
        return answer


def signed(url: str, size: int, verify: bool | str = True) -> objects.Bucket:
    """The object of a signed URL, of `size` bytes, to be read by ranges: a bucket with only it, whatever the key. Its failures say
    neither its address nor what the store answers."""
    return _There(url, size, verify)


def download(url: str, key: str, file_id: str, target: str | Path, *, start: int | None = None, end: int | None = None,
             verify: bool | str = True, transport: httpx.BaseTransport | None = None) -> Path:
    """`url`, the address of queve; `verify`, whether its certificate is checked, or the file of its CA. Refused, with what queve says,
    if it does not exist or it is not of who asks; Unavailable if neither way gives it."""
    target = Path(target)
    partial = target.with_name(f".{target.name}.{secrets.token_hex(4)}.partial")
    path = f"{url.rstrip('/')}/api"
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=httpx.Timeout(30, read=900), verify=verify, transport=transport) as c:
        try:
            if not _straight(c, f"{path}/queve/v1/files/{quote(file_id, safe='')}/location", partial, start, end, verify):
                _by_queve(c, f"{path}/openai/v1/files/{quote(file_id, safe='')}/content", partial, start, end)
            os.replace(partial, target)
        except httpx.HTTPError as e:
            raise Unavailable(t("queve does not answer ({0}).", type(e).__name__)) from None
        finally:
            with contextlib.suppress(FileNotFoundError):
                partial.unlink()
    return target


def _straight(c: httpx.Client, where: str, partial: Path, start: int | None, end: int | None, verify: bool | str) -> bool:
    """Whether it came straight from the store. What says that it does not exist says it of the other way too."""
    from queve_common import sealing

    answer = c.get(where)
    if answer.status_code == 404:
        raise refused_of(answer)
    if answer.status_code != 200:
        return False
    try:
        found = answer.json()
        if found["format"] != FORMAT:
            raise _Failed("a format that is not known")
        sealed = sealing.sealed_size(int(found["bytes"]))
        there: objects.Bucket = _There(found["url"], sealed, verify)
        if found.get("digests"):
            there = objects.Checked(there, base64.b64decode(found["digests"]))
        content = sealing.open_object(there, "", sealing.ObjectKey.from_text(found["key"]), sealed, start or 0, end)
        whole = start is None and end is None
        with content, partial.open("wb") as out:
            digest, size = hashlib.sha256(), 0
            while chunk := content.read(objects.COPY_CHUNK):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        if not whole and not size:
            raise _Failed("nothing in that range")        # queve says why
        if whole and (size != found["bytes"] or found.get("sha256") not in (None, digest.hexdigest())):
            raise _Failed("it is not the file")
        return True
    except Exception as e:  # noqa: BLE001 - whatever it is, queve gives it; without the text of what may have the address
        log.warning("the store does not give the file (%s): from queve", e if isinstance(e, _Failed) else type(e).__name__)
        return False


def _by_queve(c: httpx.Client, where: str, partial: Path, start: int | None, end: int | None) -> None:
    ranged = {"Range": f"bytes={start or 0}-{'' if end is None else end}"} if start is not None or end is not None else {}
    with c.stream("GET", where, headers=ranged) as answer:
        if answer.status_code >= 400:
            answer.read()
            raise refused_of(answer)
        if ranged and answer.status_code != 206:
            raise Refused(answer.status_code, t("queve has not given the range that was asked."), "invalid_range")
        with partial.open("wb") as out:
            for chunk in answer.iter_bytes(objects.COPY_CHUNK):
                out.write(chunk)
