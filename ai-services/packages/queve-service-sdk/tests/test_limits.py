"""How large a request to a route of a service may be (queve_service/limits.py; docs/operations-guide.md, 12.9): what its
manifest says of the files of its routes, or what a route says of itself, refused before the view reads the body."""

from __future__ import annotations

import types

import pytest
from django.http import JsonResponse

from queve_service import ACT, Connection, limits
from queve_service.double import INTERNAL, OPENAI, Double

PATH = "/api/queve/v1/projects/0000000001/hello"
MB = limits.MB
SERVICE = {"service": [{"id": "hello", "name": "Saludos", "group": "Ejemplos", "order": 1, "web": True, "uses": []}]}


@pytest.fixture
def ask(client, settings):
    """(manifest routes, name of the view, length, type) -> the status and the code."""
    from django.urls import clear_url_caches, path

    from queve_service import web

    service, read = web.Service("hello"), []

    @service.route(POST=ACT)
    def anything(request, ctx, ref):
        read.append(len(request.body))
        return JsonResponse({})

    @service.route(POST=ACT, max_upload_mb=5)
    def small(request, ctx, ref):
        return JsonResponse({})

    urls = types.ModuleType("sdk_limits_urls")
    urls.urlpatterns = [path(f"api/queve/v1/projects/<str:ref>/hello/{v.__name__}", v) for v in (anything, small)]
    settings.ROOT_URLCONF = urls
    clear_url_caches()

    def send(routes: list, name: str, length: int, content_type: str) -> tuple[int, str]:
        manifest = {**SERVICE, "route": routes}
        double = Double("hello", manifest=manifest, token="tok", key="sk-key", credential="cred", events_key="events")
        conn = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest,
                          events_key="events", platform_key=double.platform_key)
        web.use("hello", conn)
        try:
            r = client.generic("POST", f"{PATH}/{name}", b"", CONTENT_TYPE=content_type, HTTP_AUTHORIZATION="Bearer tok",
                               CONTENT_LENGTH=str(length))
            return r.status_code, (r.json().get("error") or {}).get("code")
        finally:
            web.use("hello", None)
            conn.close()

    yield send
    clear_url_caches()


FORM, JSON = "multipart/form-data; boundary=x", "application/json"
UP_TO_50 = [{"name": "api", "max_body_mb": 50}, {"name": "pages"}]


@pytest.mark.django_db
@pytest.mark.parametrize("routes, name, content_type, most", [
    ([{"name": "api"}], "anything", FORM, 20),              # without a limit of files: only an inline body
    (UP_TO_50, "anything", FORM, 70), (UP_TO_50, "anything", JSON, 20), (UP_TO_50, "small", FORM, 25),
    ([{"name": "api", "max_body_mb": 9000}], "anything", FORM, 2068)])
def test_a_request_over_the_limit_never_reaches_the_view(ask, routes, name, content_type, most):
    assert ask(routes, name, most * MB + 1, content_type) == (413, "too_large")
    assert limits.largest_body({"route": routes}, content_type, 5 if name == "small" else None) == most


@pytest.mark.django_db
def test_one_within_the_limit_does(ask):
    assert ask(UP_TO_50, "small", 0, FORM) == (200, None)
