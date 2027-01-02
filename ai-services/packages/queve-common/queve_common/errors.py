"""The errors of the code to the error tracker, GlitchTip, with the SDK of Sentry 2.x
(docs/design/error-monitoring.md, 4.4).

Every own piece (the portal, the admission queue, the worker, the web scraper, the engines of video and music
and the OCR service) starts it from here. It depends neither on Django nor on the SDK: an image without the SDK
(those of the GPUs) sends nothing.

Nothing is sent while ERROR_TRACKING_DSN_SERVER is empty (the tests, a deployment without GlitchTip) or the piece is
told ERROR_TRACKING_ENABLED=false (sim, the slots of the deployment but the first: they share the secrets file, and
with it the DSN that another deployment wrote, of a GlitchTip that is not in their network). What
is sent is only what explains an error: the trace, the version, the route without its parameters and the
opaque identifier of the person. Never the content of what is asked or generated: no bodies, no headers
with credentials, no cookies, no local variables, and no string longer than MAX_STRING characters in the
message, the exception or the extra data. scrub() is the last filter, and its tests are the proof.
"""

from __future__ import annotations

import os
import re
import sys

from .objects import without_signature

# Headers that never leave the piece (the SDK already leaves out some of them without send_default_pii).
SECRET_HEADERS = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-portal-token", "x-api-key",
                  "x-csrftoken", "x-queve-embed", "x-forwarded-for", "x-real-ip"}
MAX_STRING = 200
FILTERED = "[filtered]"
_QUERY = re.compile(r"\?.*$")


def tracking_enabled() -> bool:
    """ERROR_TRACKING_ENABLED of the deployment (env/; true if the piece is not told, as before)."""
    return os.environ.get("ERROR_TRACKING_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")


def init_error_tracking(service: str, integrations: list | None = None) -> bool:
    """Starts the SDK if the piece has a DSN and GlitchTip is on; True if it did. `service` names the piece in the
    events."""
    dsn = os.environ.get("ERROR_TRACKING_DSN_SERVER", "").strip()
    if not dsn or not tracking_enabled():
        return False
    try:
        import sentry_sdk
    except ImportError:  # an image without the SDK (those of the GPUs): its errors reach the worker
        return False

    sentry_sdk.init(
        dsn=dsn,
        release=os.environ.get("QUEVE_RELEASE") or None,
        environment=os.environ.get("QUEVE_ENVIRONMENT") or None,
        server_name=service,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=None,
        # Neither sessions (release health) nor logs: only the errors, through before_send.
        auto_session_tracking=False,
        enable_logs=False,
        before_send=scrub,
        before_breadcrumb=scrub_breadcrumb,
        integrations=integrations or [],
    )
    sentry_sdk.set_tag("service", service)
    return True


def _short(value):
    """A string longer than MAX_STRING may be content (a question, an answer, a document): out. And of an address of the store
    of objects, its signature."""
    if isinstance(value, str):
        return f"{FILTERED} ({len(value)} characters)" if len(value) > MAX_STRING else without_signature(value)
    if isinstance(value, dict):
        return {k: _short(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_short(v) for v in value]
    return value


def scrub(event: dict, hint: dict | None = None) -> dict:
    """The last filter of every event before it leaves (before_send)."""
    request = event.get("request")
    if isinstance(request, dict):
        headers = request.get("headers") or {}
        if isinstance(headers, dict):
            request["headers"] = {k: v for k, v in headers.items() if k.lower() not in SECRET_HEADERS}
        for name in ("cookies", "data", "query_string", "env"):
            request.pop(name, None)
        if isinstance(request.get("url"), str):
            request["url"] = _QUERY.sub("", request["url"])
    user = event.get("user")
    if isinstance(user, dict):
        event["user"] = {"id": user["id"]} if user.get("id") else {}
    for name in ("message",):
        if name in event:
            event[name] = _short(event[name])
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        for name in ("message", "formatted"):
            if name in logentry:
                logentry[name] = _short(logentry[name])
        if "params" in logentry:
            logentry["params"] = _short(logentry["params"])
    for exception in (event.get("exception") or {}).get("values") or []:
        if isinstance(exception, dict) and "value" in exception:
            exception["value"] = _short(exception["value"])
        for frame in ((exception.get("stacktrace") or {}).get("frames") or []) if isinstance(exception, dict) else []:
            frame.pop("vars", None)
    if "extra" in event:
        event["extra"] = _short(event["extra"])
    crumbs = event.get("breadcrumbs")
    values = crumbs.get("values") if isinstance(crumbs, dict) else crumbs
    if isinstance(values, list):
        cleaned = [scrub_breadcrumb(c) for c in values]
        cleaned = [c for c in cleaned if c is not None]
        if isinstance(crumbs, dict):
            crumbs["values"] = cleaned
        else:
            event["breadcrumbs"] = cleaned
    return event


def scrub_breadcrumb(crumb: dict, hint: dict | None = None) -> dict | None:
    """The trail before an error: the address without parameters and short messages only."""
    if not isinstance(crumb, dict):
        return crumb
    data = crumb.get("data")
    if isinstance(data, dict):
        for name in ("url", "from", "to"):
            if isinstance(data.get(name), str):
                data[name] = _QUERY.sub("", data[name])
        for name in ("http.query", "http.fragment", "query", "body"):
            data.pop(name, None)
        crumb["data"] = _short(data)
    if "message" in crumb:
        crumb["message"] = _short(crumb["message"])
    return crumb


def capture(error: BaseException) -> None:
    """An error that the code handles (a part that fails, a task) and that must still be seen."""
    if "sentry_sdk" in sys.modules:
        import sentry_sdk

        sentry_sdk.capture_exception(error)


def tag_request(rid: str) -> None:
    """The identifier of the request (queve_common.requests) in the events of this one, when the tracker is on."""
    sdk = sys.modules.get("sentry_sdk")
    if sdk is not None and sdk.get_client().is_active():
        sdk.set_tag("request_id", rid)
