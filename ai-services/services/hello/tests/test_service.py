"""«Saludos» (service.py) with the double of queve of the SDK (the fixture queve): the same alone and installed in
queve, where the double takes the place of queve too. Against a deployed queve: tests/e2e/portal/test_added_services.py."""

import json
import types

import pytest
from django.urls import clear_url_caches, path
from queve_common import webhooks

from hello import service as hello
from hello.models import Greeting

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def routes(settings, queve):
    from importlib import import_module

    urls = types.ModuleType("hello_test_urls")
    urls.urlpatterns = [path("api/queve/v1/projects/<str:ref>/hello", hello.greetings_view), *hello.service.hook_urls(),
                        *import_module(settings.ROOT_URLCONF).urlpatterns]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    yield
    clear_url_caches()


@pytest.fixture
def api(queve) -> str:
    return f"/api/queve/v1/projects/{queve.project}/hello"


def bearer(queve) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {queve.token}"}


def greet(client, queve, name: str):
    return client.post(f"/api/queve/v1/projects/{queve.project}/hello", json.dumps({"name": name}),
                       content_type="application/json", **bearer(queve))


def hook(client, queve, route: str, body: dict, delivery: str = "1"):
    raw = json.dumps(body).encode()
    headers = {"HTTP_X_QUEVE_SERVICE_TOKEN": queve.credential, "HTTP_X_QUEVE_DELIVERY": delivery}
    if route == "events":
        headers["HTTP_X_QUEVE_SIGNATURE"] = webhooks.sign(queve.events_key, raw)
    return client.post(f"/internal/hello/v1/hooks/{route}", raw, content_type="application/json", **headers)


def test_a_greeting_by_the_model_on_behalf_of_the_person(client, queve, api):
    queve.models.answer("chat", "¡Hola, Ada!")
    answer = greet(client, queve, "Ada")
    assert answer.status_code == 201 and answer.json()["text"] == "¡Hola, Ada!"
    greeting = Greeting.objects.get()
    assert (greeting.project_id, greeting.person) == (queve.project, queve.person)
    listed = client.get(api, **bearer(queve)).json()
    assert listed["can_greet"] is True and [g["name"] for g in listed["greetings"]] == ["Ada"]
    # What it asked queve: the context of each request, the model, by the door, as the person, and the greeting kept,
    # as a job of its immediate type that queve charges by its characters; the same request again, its context kept
    # (the cache of the contract), nothing.
    assert [p for _, p in queve.requests] == ["/internal/v1/context", "/api/openai/v1/chat/completions",
                                               "/api/queve/v1/jobs", "/internal/v1/context"]
    assert client.get(api, **bearer(queve)).status_code == 200 and len(queve.requests) == 4
    [kept] = queve.jobs.values()
    assert (kept["type"], kept["status"], kept["params"]) == ("greeting", "completed",
                                                              {"characters": len("¡Hola, Ada!"), "greeting": greeting.pk})
    assert kept["cost"] == f"{queve.immediate_cost('greeting', kept['params']):.2f}"
    [asked] = queve.models.calls
    assert asked.model == "llm-chat" and asked.body["messages"][-1] == {"role": "user", "content": "Ada"}


def test_what_queve_refuses_is_said_as_queve_says_it(client, queve, api):
    refused = client.get(api, HTTP_AUTHORIZATION="Bearer otro")
    assert refused.status_code == 401 and refused.json()["error"]["code"] == "invalid_token"
    assert client.get("/api/queve/v1/projects/otro0proj1/hello", **bearer(queve)).status_code == 404
    queve.models.refuse("chat", 422, "Has alcanzado tu límite de esta semana.")
    answer = greet(client, queve, "Ada")
    assert answer.status_code == 422 and answer.json()["error"]["message"] == "Has alcanzado tu límite de esta semana."
    queve.models.allow()
    queve.models.unavailable()
    assert greet(client, queve, "Ada").status_code == 503
    assert greet(client, queve, "x" * 81).status_code == 400 and not Greeting.objects.exists()


def test_its_greetings_go_with_the_project_by_its_call_back(client, queve):
    Greeting.objects.create(project_id=queve.project, name="Ada", text="Hola")
    Greeting.objects.create(project_id="otro", name="Ada", text="Hola")
    assert hook(client, queve, "remaining", {"project": queve.project}).json() == {"remaining": 1}
    # An event signed with the credential, which travels in a header, is not taken: only with the key of the events.
    forged = json.dumps({"id": "e0", "type": "project.deleting", "project": queve.project, "data": {},
                         "created_at": "2026-12-12T10:00:00+00:00"}).encode()
    assert client.post("/internal/hello/v1/hooks/events", forged, content_type="application/json",
                       HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential, HTTP_X_QUEVE_DELIVERY="e0",
                       HTTP_X_QUEVE_SIGNATURE=webhooks.sign(queve.credential, forged)).status_code == 403
    event = {"id": "e1", "type": "project.deleting", "project": queve.project, "data": {"slug": queve.project},
             "created_at": "2026-12-12T10:00:00+00:00"}
    for _ in range(2):
        assert hook(client, queve, "events", event, delivery="e1").status_code == 200
    assert list(Greeting.objects.values_list("project_id", flat=True)) == ["otro"]
    assert queve.deletions == [{"project": queve.project, "event": "e1"}]
    assert hook(client, queve, "remaining", {"project": queve.project}, delivery="2").json() == {"remaining": 0}


def test_the_greetings_stay_without_the_person_whose_account_was_deleted(client, queve):
    from queve_service.ids import rows_of_person

    for person in ("kc-ana", "kc-luis"):
        Greeting.objects.create(project_id=queve.project, person=person, name="Ada", text="Hola")
    for _ in range(2):
        assert queve.emit("person.deleted", "", {"subject": "kc-ana", "person": 7})[0] == 200
    assert sorted(Greeting.objects.values_list("person", flat=True)) == ["", "kc-luis"]
    assert rows_of_person("hello", "kc-ana") == 0 and rows_of_person("hello", "kc-luis") == 1


def test_its_button_in_the_services_of_the_project(client, queve):
    found = hook(client, queve, "contributions", {"point": "service-buttons", "project": queve.project})
    assert found.json() == {"items": [{"id": "hello", "title": "Saludos", "page": "hello_page",
                                       "note": "Al momento"}]}
    # Only the projects of the service, as the process: what it read, with its credential.
    assert queve.requests[-1] == ("GET", f"/api/queve/v1/projects/{queve.project}")


def test_greetings_in_a_batch_ordered_and_joined_by_the_public_api(client, queve):
    """POST /api/queve/v1/jobs with its type: queve asks the service to order it (hooks/jobs/greetings/create), and
    when its part ends, to join it (on_merge), which reads the outputs and writes its result by the public API."""
    context = queve.connection.call("POST", "context", json={"request": {"method": "POST", "path": "/api/queve/v1/jobs",
                                                              "headers": {"authorization": f"Bearer {queve.token}"}},
                                                    "delegate": True}).json()
    meta = {"type": "greetings", "context": context, "fields": {"names": ["Ada", "Grace"]}}
    body = json.dumps(meta).encode()
    made = client.post("/internal/hello/v1/hooks/jobs/greetings/create", body,
                       content_type="application/json",
                       HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential, HTTP_X_QUEVE_DELIVERY="c1").json()
    job_id = made["job"]
    job = queve.jobs[job_id]
    # What it reserves, queve says it from the size of its part (its tokens) and the price of its model.
    [part] = queve.parts[job_id]
    assert job["params"] == {"names": 2} and part["units"] == hello.tokens(["Ada", "Grace"])
    assert float(job["estimated_cost"]) == pytest.approx(float(queve.reservation([part])), abs=0.01)
    assert float(job["estimated_cost"]) > 0
    lines = queve.files[job_id][part["input"]].decode().splitlines()
    assert [json.loads(line)["body"]["messages"][-1]["content"] for line in lines] == ["Ada", "Grace"]
    outputs = "".join(json.dumps({"custom_id": str(i), "response": {"body": {"choices": [
        {"message": {"content": f"¡Hola, {n}!"}}]}}}) + "\n" for i, n in enumerate(["Ada", "Grace"]))
    queve.complete(job_id, [outputs])
    merged = hook(client, queve, "jobs/greetings/on_merge", {"job": {
        "id": job_id, "type": "greetings", "project": queve.project, "subject": queve.person, "status": "merging",
        "params": job["params"], "state": {}, "results": {}}}).json()
    assert merged["results"] == {"txt": "result/greetings.txt", "json": "result/greetings.json"}
    assert merged["params"] == {"names": 2, "greeted": 2}
    assert queve.files[job_id]["result/greetings.txt"] == "Ada: ¡Hola, Ada!\nGrace: ¡Hola, Grace!\n".encode()
    # Its answer is its value: what changes of the job, and nothing else (the state, as it was).
    assert set(merged) == {"results", "params"}


def test_an_estimate_is_the_parts_that_queve_prices(client, queve):
    """With estimate_only the service orders nothing: it says the parts that it would order, and queve prices them."""
    context = queve.connection.call("POST", "context", json={"request": {"method": "POST", "path": "/api/queve/v1/jobs",
                                                              "headers": {"authorization": f"Bearer {queve.token}"}},
                                                    "delegate": True}).json()
    meta = {"type": "greetings", "context": context, "fields": {"names": ["Ada"]}, "estimate_only": True}
    body = json.dumps(meta).encode()
    found = client.post("/internal/hello/v1/hooks/jobs/greetings/create", body,
                        content_type="application/json",
                        HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential, HTTP_X_QUEVE_DELIVERY="e1").json()
    assert found == {"parts": [{"kind": "batch.run", "resource": "llm-chat", "units": hello.tokens(["Ada"])}]}
    assert not queve.jobs
    refused = client.post("/internal/hello/v1/hooks/jobs/greetings/create", body.replace(b'"Ada"', b'""'),
                          content_type="application/json",
                          HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential, HTTP_X_QUEVE_DELIVERY="e2").json()
    assert refused["refused"]["status"] == 400 and refused["refused"]["error"]["code"] == "missing_names"


def test_its_code_registers_what_its_manifest_names():
    """The manifest in the format of the contract names no code: what answers each call back, its code registers it."""
    from queve_service.capabilities import manifest_of

    assert hello.service.receiver.problems(manifest_of("hello")) == []


def test_what_queve_refuses_to_charge_is_not_kept(client, queve, monkeypatch):
    """The greeting and its charge go together: if queve refuses the job of the greeting (its quota), nothing stays."""
    import httpx

    refusal = {"error": {"message": "Has agotado la cuota del proyecto.", "type": "budget_exceeded",
                         "code": "quota_exceeded"}}
    monkeypatch.setattr(queve, "_immediate_job", lambda request, body: httpx.Response(422, json=refusal))
    queve.models.answer("chat", "¡Hola, Ada!")
    answer = greet(client, queve, "Ada")
    assert answer.status_code == 422 and answer.json()["error"]["message"] == "Has agotado la cuota del proyecto."
    assert not Greeting.objects.exists()
