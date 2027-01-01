"""What the SDK of the error tracker may send (docs/design/error-monitoring.md, 4.4): the test of privacy of the filter
that every own piece uses, and how the SDK starts."""

import json
import sys

import pytest

from queve_common import errors

LONG = "Pregunta confidencial de una persona sobre su expediente " * 10


def _event():
    return {
        "message": LONG,
        "logentry": {"message": "Fallo con %s", "params": [LONG, "corto"], "formatted": LONG},
        "request": {"url": "https://ai.localhost/p/x/experts/1/?q=secreto&token=abc", "method": "POST",
                    "query_string": "q=secreto", "data": {"question": LONG}, "cookies": {"portal_session": "s"},
                    "env": {"REMOTE_ADDR": "10.0.0.1"},
                    "headers": {"Authorization": "Bearer sk-1", "Cookie": "a=b", "X-Portal-Token": "t",
                                "X-Api-Key": "k", "X-Forwarded-For": "1.2.3.4", "User-Agent": "Firefox"}},
        "user": {"id": "42", "email": "ana@example.org", "username": "ana", "ip_address": "1.2.3.4"},
        "exception": {"values": [{"type": "ValueError", "value": LONG,
                                  "stacktrace": {"frames": [{"function": "f", "vars": {"text": LONG}}]}}]},
        "extra": {"answer": LONG, "count": 3},
        "breadcrumbs": {"values": [{"category": "httplib", "data": {"url": "http://gateway:4000/v1/x?key=1",
                                                                    "http.query": "key=1", "method": "POST"}},
                                   {"category": "log", "message": LONG}]},
    }


def test_the_filter_leaves_no_content_no_credentials_and_no_identity():
    event = errors.scrub(_event())
    text = json.dumps(event)
    assert "confidencial" not in text and "secreto" not in text and "ana@example.org" not in text
    for secret in ("sk-1", "a=b", '"t"', '"k"', "1.2.3.4", "portal_session", "10.0.0.1"):
        assert secret not in text, secret
    assert event["user"] == {"id": "42"}
    assert event["request"]["url"] == "https://ai.localhost/p/x/experts/1/"
    assert event["request"]["headers"] == {"User-Agent": "Firefox"}
    assert event["extra"]["count"] == 3
    assert event["logentry"]["params"][1] == "corto"
    assert "vars" not in event["exception"]["values"][0]["stacktrace"]["frames"][0]
    assert event["breadcrumbs"]["values"][0]["data"] == {"url": "http://gateway:4000/v1/x", "method": "POST"}


def test_the_sdk_is_configured_key_by_key(monkeypatch):
    """With a DSN, the SDK starts with what the design fixes, whatever its defaults are."""
    import sentry_sdk

    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: seen.update(kwargs))
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda *a: None)
    monkeypatch.setenv("ERROR_TRACKING_DSN_SERVER", "http://key@glitchtip:8000/1")
    monkeypatch.setenv("QUEVE_RELEASE", "v1")
    assert errors.init_error_tracking("portal") is True
    assert seen["send_default_pii"] is False and seen["include_local_variables"] is False
    assert seen["max_request_body_size"] == "never" and seen["traces_sample_rate"] is None
    assert seen["before_send"] is errors.scrub and seen["release"] == "v1"
    assert seen["auto_session_tracking"] is False and seen["enable_logs"] is False
    monkeypatch.setenv("ERROR_TRACKING_DSN_SERVER", "")
    assert errors.init_error_tracking("portal") is False


def test_with_the_tracker_off_nothing_starts_even_with_a_dsn(monkeypatch):
    """A deployment without GlitchTip (sim, the slots of the deployment but the first) shares the secrets file, and
    with it the DSN that another one wrote: ERROR_TRACKING_ENABLED=false keeps the piece from sending to a host that
    does not exist."""
    import sentry_sdk

    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: None)
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda *a: None)
    monkeypatch.setenv("ERROR_TRACKING_DSN_SERVER", "http://key@glitchtip:8000/1")
    for off in ("false", "0", "no", " False "):
        monkeypatch.setenv("ERROR_TRACKING_ENABLED", off)
        assert errors.init_error_tracking("portal") is False
    monkeypatch.setenv("ERROR_TRACKING_ENABLED", "true")
    assert errors.init_error_tracking("portal") is True
    monkeypatch.delenv("ERROR_TRACKING_ENABLED")          # a piece that is not told: as before, the DSN decides
    assert errors.init_error_tracking("portal") is True


def test_without_the_sdk_nothing_starts_and_nothing_is_captured(monkeypatch):
    """The images of the GPUs do not have the SDK: with a DSN, nothing starts, and capture() does nothing."""
    monkeypatch.setenv("ERROR_TRACKING_DSN_SERVER", "http://key@glitchtip:8000/1")
    monkeypatch.setitem(sys.modules, "sentry_sdk", None)       # import sentry_sdk -> ImportError
    assert errors.init_error_tracking("ocr") is False
    monkeypatch.delitem(sys.modules, "sentry_sdk")             # never imported
    errors.capture(ValueError("x"))


@pytest.mark.parametrize("crumb", [None, "text", 3])
def test_a_breadcrumb_that_is_not_a_dict_passes_as_it_is(crumb):
    assert errors.scrub_breadcrumb(crumb) == crumb


def test_a_signed_address_reaches_the_tracker_without_its_signature():
    """A short one is not cut by its length, and it opens an object for a while."""
    said = "it answers 403: https://o.example/jobs/a?X-Amz-Signature=0a1b2c"
    event = errors.scrub({"message": said, "logentry": {"message": said, "params": [said]}, "extra": {"way": {"url": said}},
                   "exception": {"values": [{"type": "Down", "value": said}]}, "breadcrumbs": {"values": [{"message": said, "data": {"why": said}}]}})
    assert "0a1b2c" not in str(event) and "https://o.example/jobs/a" in str(event)
