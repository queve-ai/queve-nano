"""How large a request to a route of the service may be (docs/operations-guide.md, 12.9), refused before the view reads it with
413 too_large, as the proxy does before it: a body that is not a file, INLINE_MAX_MB of env/; the files of a request, what the
[[route]] of the manifest says (max_body_mb: the most of its routes) or, if it is less, what the route says of itself
(`service.route(max_upload_mb=…)`), never more than FILE_MAX_MB; without any, no file, only an inline body."""

from __future__ import annotations

import os

from queve_common.texts import texts_of

from .errors import QueveError

t = texts_of(__file__)

MB = 1 << 20
INLINE_TYPES = ("application/json", "application/x-www-form-urlencoded")


def _mb(name: str, default: int) -> int:
    return int(os.environ.get(name) or default)


def largest_body(manifest: dict, content_type: str, max_upload_mb: int | None = None) -> int:
    """The largest body of that type, in MB."""
    inline = _mb("INLINE_MAX_MB", 20)
    kind = (content_type or "").partition(";")[0].strip().lower()
    if kind in INLINE_TYPES or kind.endswith("+json"):
        return inline
    files = max((r.get("max_body_mb") or 0 for r in manifest.get("route") or []), default=0)
    if max_upload_mb is not None:
        files = min(files, max_upload_mb)
    return min(files, _mb("FILE_MAX_MB", 2048)) + inline


def check(request, manifest: dict, max_upload_mb: int | None = None) -> None:
    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    most = largest_body(manifest, request.META.get("CONTENT_TYPE", ""), max_upload_mb)
    if length > most * MB:
        raise QueveError(413, t("The request is over the limit of {0} MB.", most), "too_large")
