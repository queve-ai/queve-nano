"""The old addresses of the experts, under /assistants/ (until 27/11/2026): to the new ones, for good."""

from __future__ import annotations

from django.http import HttpResponsePermanentRedirect


def moved(request, rest: str | None = "", project: str = "", area: str = ""):
    """The old addresses of the assistants, /p/<project>/assistants/… and /admin|help/assistants:
    to the same one under experts/, for good (docs/design/addresses.md). With the same method, so
    that a web that embeds an expert with the old address keeps working (308 when it is not a GET)."""
    base = f"/p/{project}/experts" if project else f"/{area}/experts"
    target = base + (rest or "")
    if request.META.get("QUERY_STRING"):
        target += "?" + request.META["QUERY_STRING"]
    response = HttpResponsePermanentRedirect(target)
    if request.method not in ("GET", "HEAD"):
        response.status_code = 308
    return response
