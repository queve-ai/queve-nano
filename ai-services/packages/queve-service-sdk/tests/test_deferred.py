"""A deferred call to a route of a service, with the SDK (docs/design/custom-services.md, 2.15):
what queve sends (the request as it came, with the token of the execution, Idempotency-Key and Queve-Deferred
with the job: queve.defer) gives ctx.deferred; the answer of each Idempotency-Key is kept, so a second execution of
the same job does not run the view again; a route with deferrable=False refuses it; and the question of the
reservation (Queve-Estimate: 1: queve.estimate) is answered with the estimator or the reserve of the route, without
running the view."""

from __future__ import annotations

import contextlib
import json
import types

import pytest
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse

from queve_service import ACT, Connection
from queve_service.deferred import Estimate, Fixed, History, Size
from queve_service.double import INTERNAL, OPENAI, Double

PATH = "/api/queve/v1/projects/0000000001/hello"
MANIFEST = {
    "service": [{"id": "hello", "name": "Saludos", "group": "Ejemplos", "order": 1, "web": True, "api": True,
                 "uses": ["chat"]}],
    "deferred": {"estimate": True, "reserve": "history", "default": 2},
}


@pytest.fixture
def double():
    return Double("hello", manifest=MANIFEST, token="tok", key="sk-key", credential="cred", events_key="events")


@pytest.fixture
def conn(double):
    found = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=MANIFEST,
                       events_key="events", platform_key=double.platform_key)
    double.connection = found
    yield found
    found.close()


@pytest.fixture
def ran():
    return []


@pytest.fixture
def routes(settings, conn, double, ran):
    from django.urls import clear_url_caches, path

    from queve_service import web

    service = web.Service("hello")
    answers = {"status": 201}

    @service.route(POST=ACT)
    def greet(request, ctx, ref):
        ran.append(("greet", ctx.deferred, ctx.job))
        if answers["status"] >= 500:
            return JsonResponse({"error": {"message": "x", "code": "busy"}}, status=answers["status"])
        said = ctx.models.chat([{"role": "user", "content": json.loads(request.body).get("name", "Ada")}])
        return JsonResponse({"said": said, "n": len(ran)}, status=answers["status"])

    @service.route(POST=ACT, deferrable=False)
    def link(request, ctx, ref):
        ran.append(("link", ctx.deferred, ctx.job))
        return JsonResponse({"url": "https://example.org/caduca"})

    def by_size(request, ctx, ref):
        ran.append(("estimate", ctx.person.subject))
        return Size(len(json.loads(request.body)["name"]), unit="characters")

    @service.route(POST=ACT, estimate=lambda request, ctx, ref: Estimate(credits=1.5))
    def costly(request, ctx, ref):
        ran.append(("costly",))
        return JsonResponse({})

    @service.route(POST=ACT, estimate=by_size)
    def sized(request, ctx, ref):
        ran.append(("sized",))
        return JsonResponse({})

    @service.route(POST=ACT, reserve=Fixed(3))
    def fixed(request, ctx, ref):
        return JsonResponse({})

    @service.route(POST=ACT, reserve=History(percentile=80, last=20, default=1))
    def history(request, ctx, ref):
        return JsonResponse({})

    @service.route(POST=ACT)
    def events(request, ctx, ref):
        ran.append(("events",))

        def chunks():
            yield b"data: uno\n\n"
            yield b"data: dos\n\n"
        return StreamingHttpResponse(chunks(), content_type="text/event-stream")

    @service.route(POST=ACT)
    def binary(request, ctx, ref):
        ran.append(("binary",))
        answer = HttpResponse(b"\x00\x01mp3", content_type="audio/mpeg")
        answer["Content-Disposition"] = 'attachment; filename="voz.mp3"'
        return answer

    urls = types.ModuleType("sdk_deferred_urls")
    urls.urlpatterns = [path(f"api/queve/v1/projects/<str:ref>/hello/{view.__name__}", view)
                        for view in (greet, link, costly, sized, fixed, history, events, binary)]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    web.use("hello", conn)
    yield answers
    web.use("hello", None)
    clear_url_caches()


def post(client, name: str, body=None, token="tok", **headers):
    return client.post(f"{PATH}/{name}", json.dumps(body or {"name": "Ada"}), content_type="application/json",
                       HTTP_AUTHORIZATION=f"Bearer {token}", **headers)


# -- What the service sees ------------------------------------------------------------------------------------------

def test_the_context_of_the_execution_says_its_job(conn, double):
    token = double.execution("job-1")
    ctx = conn.context(method="POST", path=PATH, headers={"authorization": f"Bearer {token}"}, project="0000000001",
                       delegate=True)
    assert ctx.deferred and ctx.job == "job-1" and ctx.person.subject == double.person
    # Its delegated token is that same token: what it asks the models goes with the job (5.5).
    assert ctx.token == token
    ctx.models.chat([{"role": "user", "content": "Ada"}])
    assert double.model_auth[-1] == token
    at_once = conn.context(method="POST", path=PATH, headers={"authorization": "Bearer tok"}, project="0000000001")
    assert not at_once.deferred and at_once.job == ""


def test_a_deferred_call_to_a_service_only_by_api_is_offered():
    """Asked by a program with its key and Prefer: respond-async: queve runs it with the token of the execution, which is a
    token of context, and only the web was looked at: the job of a service without a page ended with a 404."""
    manifest = {**MANIFEST, "service": [{**MANIFEST["service"][0], "web": False}]}
    double = Double("hello", manifest=manifest, token="tok", key="sk-key", credential="cred", events_key="events")

    def offered(token: str) -> bool:
        with contextlib.closing(Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest)) as conn:
            return conn.context(method="POST", path=PATH, headers={"Authorization": f"Bearer {token}"},
                                project="0000000001", scope=ACT).offered
    assert offered(double.execution("job-1"))
    assert not offered("tok")                                # at once, with a token of context: that is the web
    double.open_project("0000000001", services=[], api=[])
    assert not offered(double.execution("job-2"))


@pytest.mark.django_db
def test_a_deferred_call_runs_the_view_with_ctx_deferred(client, routes, double, ran):
    answer = double.defer(client, f"{PATH}/greet", {"name": "Ada"}, job="job-1")
    assert answer.status_code == 201 and answer.json()["said"] == "[simulado] Ada"
    assert ran == [("greet", True, "job-1")]
    assert post(client, "greet").status_code == 201 and ran[-1] == ("greet", False, "")


# -- The idempotency ------------------------------------------------------------------------------------------------

@pytest.mark.django_db
def test_two_executions_of_the_same_job_run_the_view_once(client, routes, double, ran):
    first = double.defer(client, f"{PATH}/greet", {"name": "Ada"}, job="job-1")
    again = double.defer(client, f"{PATH}/greet", {"name": "Ada"}, job="job-1")
    assert len(ran) == 1
    assert (again.status_code, again.json(), again["Content-Type"]) == (201, first.json(), first["Content-Type"])
    assert again["Idempotent-Replayed"] == "true" and not first.has_header("Idempotent-Replayed")
    # Another job is another call.
    assert double.defer(client, f"{PATH}/greet", {"name": "Ada"}, job="job-2").json()["n"] == 2


@pytest.mark.django_db
def test_without_the_token_of_the_execution_the_key_keeps_nothing(client, routes, ran):
    """A program that sends Idempotency-Key at once gets the view each time: only the execution keeps its answer."""
    for _ in range(2):
        assert post(client, "greet", HTTP_IDEMPOTENCY_KEY="k", HTTP_QUEVE_DEFERRED="k").status_code == 201
    assert len(ran) == 2


@pytest.mark.django_db
def test_an_answer_of_5xx_is_not_kept_so_queve_tries_again(client, routes, double, ran):
    routes["status"] = 503
    assert double.defer(client, f"{PATH}/greet", job="job-1").status_code == 503
    routes["status"] = 201
    assert double.defer(client, f"{PATH}/greet", job="job-1").status_code == 201
    assert double.defer(client, f"{PATH}/greet", job="job-1")["Idempotent-Replayed"] == "true"
    assert len(ran) == 2


@pytest.mark.django_db
def test_an_answer_of_4xx_is_kept_as_it_was(client, routes, double, ran):
    routes["status"] = 422
    assert double.defer(client, f"{PATH}/greet", job="job-1").status_code == 422
    routes["status"] = 201
    assert double.defer(client, f"{PATH}/greet", job="job-1").status_code == 422
    assert len(ran) == 1


@pytest.mark.django_db
def test_a_stream_and_a_binary_answer_are_kept_whole(client, routes, double, ran):
    for _ in range(2):
        events = double.defer(client, f"{PATH}/events", job="job-e")
        body = b"".join(events.streaming_content) if events.streaming else events.content
        assert body == b"data: uno\n\ndata: dos\n\n"
        assert events["Content-Type"].startswith("text/event-stream")
        voice = double.defer(client, f"{PATH}/binary", job="job-b")
        assert voice.content == b"\x00\x01mp3" and voice["Content-Disposition"] == 'attachment; filename="voz.mp3"'
    assert ran == [("events",), ("binary",)]


@pytest.mark.django_db
def test_the_answers_are_kept_for_a_while(client, routes, double, ran):
    from datetime import timedelta

    from django.utils import timezone

    from queve_service import deferred
    from queve_service.state.models import IdempotentAnswer

    double.defer(client, f"{PATH}/greet", job="job-1")
    assert IdempotentAnswer.objects.filter(service="hello", job="job-1").count() == 1
    IdempotentAnswer.objects.update(at=timezone.now() - timedelta(days=deferred.KEEP_DAYS, seconds=1))
    double.defer(client, f"{PATH}/greet", job="job-2")
    assert list(IdempotentAnswer.objects.values_list("job", flat=True)) == ["job-2"]


# -- deferrable=False -----------------------------------------------------------------------------------------------

@pytest.mark.django_db
def test_a_route_that_is_not_deferrable_refuses_the_execution(client, routes, double, ran):
    refused = double.defer(client, f"{PATH}/link", job="job-1")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "not_deferrable"
    assert ran == []
    assert post(client, "link").status_code == 200 and ran == [("link", False, "")]
    # The question of the reservation says so, and queve does not even take the order.
    assert double.estimate(client, f"{PATH}/link") == {"credits": 0, "deferrable": False}


# -- The question of the reservation (5.3) --------------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("name, expected", [
    ("costly", {"credits": 1.5}),
    ("sized", {"size": 3, "unit": "characters"}),
    ("fixed", {"reserve": 3}),
    ("history", {"reserve": "history", "percentile": 80, "last": 20, "default": 1}),
    # A route without estimate nor reserve: that of the service ([deferred] of its manifest).
    ("greet", {"reserve": "history", "default": 2}),
])
def test_the_question_of_the_reservation_does_not_run_the_view(client, routes, double, ran, name, expected):
    assert double.estimate(client, f"{PATH}/{name}", {"name": "Ada"}) == expected
    assert [r for r in ran if r[0] != "estimate"] == []


@pytest.mark.django_db
def test_the_estimator_has_the_context_of_who_asks(client, routes, double, ran):
    assert double.estimate(client, f"{PATH}/sized", {"name": "Ada"}) == {"size": 3, "unit": "characters"}
    assert ran == [("estimate", double.person)]
    # Who may not call the route at once gets no estimate: queve reserves as without an answer.
    assert double.estimate(client, f"{PATH}/sized", {"name": "Ada"}, token="otro") is None


def test_the_double_asks_only_a_service_whose_manifest_says_so(client):
    """As queve: without `estimate = true` in [deferred] queve never asks the routes (a service without the SDK would
    run its view), so asking it in a test is a mistake of the manifest."""
    from queve_service.model_double import Unexpected

    double = Double("hello", manifest={**MANIFEST, "deferred": {"reserve": 1}})
    with pytest.raises(Unexpected, match="estimate = true"):
        double.estimate(client, f"{PATH}/costly")


def test_the_answers_of_an_estimator():
    assert Estimate(credits=2).json() == {"credits": 2}
    assert Size(12.5, unit="seconds").json() == {"size": 12.5, "unit": "seconds"}
    assert Fixed(0).json() == {"reserve": 0}
    assert History().json() == {"reserve": "history"}
    with pytest.raises(ValueError):
        Estimate(credits=-1)
    with pytest.raises(ValueError):
        Size(1, unit="")
