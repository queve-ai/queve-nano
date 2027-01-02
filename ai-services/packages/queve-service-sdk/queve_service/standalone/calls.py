"""What a service in a queve that is running was asked (linked.py, --calls; the fixture registered_queve): a line of JSON for
each request that its process answers, with its method, its path (without its query), its status and, of an event, its type.
Never its content nor its headers."""

from __future__ import annotations

import json
import re

from django.conf import settings

_EVENTS = re.compile(r"^/internal/[^/]+/v1/hooks/events$")


def middleware(get_response):
    def inner(request):
        event = _type(request) if _EVENTS.match(request.path) else None
        response = get_response(request)
        line = {"method": request.method, "path": request.path, "status": response.status_code, **({"event": event} if event else {})}
        with open(settings.STANDALONE_CALLS, "a", encoding="utf-8") as out:
            out.write(json.dumps(line, ensure_ascii=False) + "\n")
        return response
    return inner


def _type(request) -> str | None:
    try:
        found = json.loads(request.body).get("type")
    except (ValueError, AttributeError):
        return None
    return found if isinstance(found, str) else None
