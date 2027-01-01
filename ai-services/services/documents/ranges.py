"""A file of the library served with HTTP Range (docs/design/documents.md, 3.5): PDF.js asks for the parts it needs,
so that the first page is painted without downloading the whole PDF. FileResponse of Django answers every request with
the whole file. The file is read from the store of objects, only the range asked (storage.py, by the SDK)."""

from __future__ import annotations

import re

from django.http import Http404, HttpResponse, StreamingHttpResponse

from . import storage

RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")
BLOCK = 64 * 1024


def _part(handle, length: int):
    while length > 0:
        data = handle.read(min(BLOCK, length))
        if not data:
            break
        length -= len(data)
        yield data
    handle.close()


def ranged(request, key: str, name: str, *, inline: bool, content_type: str = "application/pdf"):
    try:
        size = storage.size(key) if key else None
    except ValueError:
        size = None
    if size is None:
        raise Http404
    disposition = f'{"inline" if inline else "attachment"}; filename="{name}"'
    asked = RANGE.match(request.headers.get("Range", "").strip())
    if not asked or (not asked.group(1) and not asked.group(2)):
        response = storage.response(key, content_type=content_type)
        response["Content-Disposition"] = disposition
    else:
        first, last = asked.group(1), asked.group(2)
        if first:
            start, end = int(first), min(int(last), size - 1) if last else size - 1
        else:   # the last N bytes
            start, end = max(size - int(last), 0), size - 1
        if start >= size or start > end:
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response
        handle = storage.open_file(key, start, end)
        response = StreamingHttpResponse(_part(handle, end - start + 1), status=206, content_type=content_type)
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
        response["Content-Length"] = str(end - start + 1)
        response["Content-Disposition"] = disposition
    response["Accept-Ranges"] = "bytes"
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, max-age=300"
    return response
