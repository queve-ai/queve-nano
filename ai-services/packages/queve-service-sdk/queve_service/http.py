"""The pieces of a route of a service of the SDK: its answers and its body, with the errors of errors.py.

    ok(body, status=200, **headers)       the JSON answer
    json_body(request)                    the JSON object of the body, or 400
    check_keys(body, allowed)             400 with the unknown fields
    require_open(project)                 409 if the project is not open
    when(value)                           a date or a moment as ISO 8601

The pages of a list, in pagination.py. The portal takes these from here too (portal/config/apitools.py).
"""

from __future__ import annotations

import json

from queve_common.texts import texts_of

from .errors import QueveError

t = texts_of(__file__)


def ok(body, status: int = 200, **headers):
    from django.http import JsonResponse

    response = JsonResponse(body, status=status, safe=isinstance(body, dict), json_dumps_params={"ensure_ascii": False})
    for name, value in headers.items():
        response[name] = value
    return response


def json_body(request) -> dict:
    if not request.body:
        return {}
    try:
        body = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        raise QueveError(400, t("The body is not valid JSON."), "invalid_json") from None
    if not isinstance(body, dict):
        raise QueveError(400, t("The body has to be a JSON object."), "invalid_json")
    return body


def check_keys(body: dict, allowed, where: str = "") -> None:
    unknown = [k for k in body if k not in allowed]
    if unknown:
        raise QueveError(400, t("Unknown fields in {0}: {1}.", where, ", ".join(unknown)) if where
                         else t("Unknown fields: {0}.", ", ".join(unknown)),
                         "invalid_request")


def require_open(project) -> None:
    """A project that is not open (its `status`, as the API gives it) takes no changes."""
    if getattr(project, "status", "active") != "active":
        raise QueveError(409, t("The project is not open."), "invalid_status")


def when(value):
    """A date or a moment as ISO 8601, in the local time zone; None stays None."""
    if value is None:
        return None
    if hasattr(value, "tzinfo") and value.tzinfo:
        from django.utils import timezone

        return timezone.localtime(value).isoformat()
    return value.isoformat()
