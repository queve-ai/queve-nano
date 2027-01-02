"""What every process of the image of the portal does with each request, the Governance and those that run the services
(config/settings.py and config/settings_services.py, MIDDLEWARE): its identifier (docs/design/error-monitoring.md, 4.1), its
result for Prometheus (4.2) and the header of the key of LiteLLM. Middleware of Django that needs nothing of Django."""

from __future__ import annotations

import json
import logging
import re
import uuid

from . import errors, logs

log = logging.getLogger("queve.requests")

# What the proxy sends: a UUID that it generates itself, whatever came from outside. A request that
# does not go through it (the gateway, the workers inside the network) gets one here.
_VALID = re.compile(r"^[0-9A-Za-z-]{8,64}$")


def request_id_middleware(get_response):
    """The identifier of the request: in the log of every line (queve_common.logs), in the answer, in the
    body of the errors of the API ("request_id", next to "message") and as a tag of the events of the
    error tracker."""

    def middleware(request):
        given = request.headers.get("X-Request-Id", "")
        rid = given if _VALID.match(given) else uuid.uuid4().hex
        request.request_id = rid
        token = logs.request_id.set(rid)
        try:
            errors.tag_request(rid)
            response = get_response(request)
        finally:
            logs.request_id.reset(token)
        response["X-Request-Id"] = rid
        if response.status_code >= 400 and request.path.startswith(("/api/", "/v1/")):
            _add_to_error(response, rid)
        return response

    return middleware


# The header in which the clients of LiteLLM send their key (docs/design/custom-services.md, 4.10.1).
LITELLM_KEY = "HTTP_X_LITELLM_API_KEY"


def litellm_key_middleware(get_response):
    """The key, or the token, in x-litellm-api-key is that of the request, as if it came in Authorization, before it as in
    LiteLLM (which reads it first, so that a client may use Authorization for something else): every view of the API
    reads Authorization (projects/apikeys.py, projects/tokens.py), and the door does the same (door/entry.py,
    client_key)."""

    def middleware(request):
        value = request.META.get(LITELLM_KEY, "").strip()
        if value:
            value = value[len("Bearer "):].strip() if value[:7].lower() == "bearer " else value
            request.META["HTTP_AUTHORIZATION"] = f"Bearer {value}"
            request.__dict__.pop("headers", None)       # read again (HttpRequest.headers is cached)
        return get_response(request)

    return middleware


def _add_to_error(response, rid: str) -> None:
    """{"error": {...}} of the API, with "request_id": the code that the person gives when they report the
    problem (the gateway gives it only in the header)."""
    if getattr(response, "streaming", False) or "json" not in response.get("Content-Type", ""):
        return
    try:
        body = json.loads(response.content)
    except ValueError:
        return
    if isinstance(body, dict) and isinstance(body.get("error"), dict) and "request_id" not in body["error"]:
        body["error"]["request_id"] = rid
        response.content = json.dumps(body, ensure_ascii=False).encode()
        if response.has_header("Content-Length"):
            response["Content-Length"] = str(len(response.content))


def outcome_middleware(get_response):
    """The result of each request, correct, rejected or failed, in queve_requests_total (queve_common.outcomes)."""
    from . import outcomes

    def middleware(request):
        response = get_response(request)
        try:
            outcomes.count(request, response)
        except Exception:  # noqa: BLE001 - counting must never break an answer
            log.exception("a request was not counted")
        return response

    return middleware
