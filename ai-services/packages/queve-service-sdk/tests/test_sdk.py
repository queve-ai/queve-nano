"""The SDK (queve_service; docs/service-development-guide.md, 13) against its double: the context of a request with
its cache and its refusals, the public API with its cache forgotten by the events, the keys of the data in the process,
the receiver of the calls back (the credential, the signature, the idempotency and each call of the contract), the
capabilities, and a route of Django with its context. Its double against the contract: portal/tests/
test_service_sdk_contract.py; against a deployed queve: tests/e2e/contract/test_queve_double.py."""

from __future__ import annotations

import hashlib
import json
import types
from pathlib import Path

import httpx
import pytest
from queve_common import webhooks

from queve_service import ACT, MEMBER, Connection, Person, Project, QueveError, Refused, Unavailable, capabilities, hooks
from queve_service.double import INTERNAL, OPENAI, Double
from queve_service.files import NotFound, QueveFile
from queve_service.model_double import silent_mp3

CONTRACT = Path(__file__).resolve().parents[3] / "config" / "api"
MANIFEST = {
    "service": [{"id": "hello", "name": "Saludos", "group": "Ejemplos", "order": 1, "web": True, "api": True,
                 "uses": ["chat"]}],
    "event": [{"name": "greeting.saved", "description": "x", "data": {"greeting": "integer"}}],
    "job_type": [{"name": "greetings", "service": "hello", "pattern": "map-merge", "hooks": "test_sdk:Greetings"},
                 {"name": "greeting", "service": "hello", "pattern": "immediate",
                  "max_cost": 1, "cost": [{"model": "hello", "characters": "params.characters",
                                           "limits": {"characters": 200000}}]}],
    "price": [{"id": "hello", "name": "Saludos", "group": "Ejemplos", "gateway": False, "concepts": [
        {"id": "text", "name": "Texto", "field": "input_cost_per_character", "per": 1000, "unit": "1.000 caracteres",
         "noun": "caracteres", "base": 0.01}]}],
}


@pytest.fixture
def double():
    return Double("hello", manifest=MANIFEST, token="tok", key="sk-key", credential="cred", events_key="events")


@pytest.fixture
def conn(double):
    found = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=MANIFEST,
                       events_key="events", platform_key=double.platform_key)
    yield found
    found.close()


def ctx_of(conn, token="tok", **kwargs):
    kwargs.setdefault("delegate", True)
    return conn.context(method="GET", path="/api/queve/v1/projects/0000000001/hello",
                         headers={"authorization": f"Bearer {token}"}, project="0000000001", **kwargs)


# -- The context ----------------------------------------------------------------------------------------------------

def test_nobody_on_a_project_with_anonymous_access_is_a_visitor_with_its_public_use():
    """anonymous-access@1: the context of nobody in another project (within: that of what the route finds, as a public
    expert) sees it as a visitor, with its footprint; its delegated token is that of the public use of the project, only
    for the models (ctx.models), never the public API on behalf of a person."""
    manifest = {**MANIFEST, "capabilities": ["anonymous-access@1"]}
    double = Double("hello", manifest=manifest, token="tok", credential="cred", events_key="events")
    conn = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest)
    anybody = conn.context(method="GET", path="/api/queve/v1/experts/e1/ask", headers={})
    assert anybody.via == "anonymous" and anybody.project is None and not anybody.public
    ctx = anybody.within("0000000001")
    assert (ctx.project.id, ctx.seen_as, ctx.visitor, ctx.person) == ("0000000001", "visitor", double.visitor, None)
    assert len(double.visitor) == 64 and anybody.visitor == double.visitor   # as queve: on any anonymous route
    assert ctx.public and ctx.token == ""                  # asked when the models are first used
    assert ctx.models.chat([{"role": "user", "content": "Ada"}]) == "[simulado] Ada"
    assert double.model_auth[-1] == "public-0000000001"
    with pytest.raises(Refused) as e:
        ctx.api.project("0000000001")
    assert e.value.status == 403
    with pytest.raises(Refused) as e:
        anybody.within("otro").project_or_refusal()
    assert e.value.status == 404
    # Without the capability, nobody sees no project.
    plain = Double("hello", manifest=MANIFEST, credential="cred")
    other = Connection(INTERNAL, OPENAI, "cred", "hello", transport=plain.transport, manifest=MANIFEST)
    with pytest.raises(Refused):
        other.context(method="GET", path="/x", headers={}).within("0000000001").project_or_refusal()


def test_the_context_says_who_calls_and_gives_the_delegated_token(conn, double):
    ctx = ctx_of(conn, scope=MEMBER)
    assert (ctx.via, ctx.person.subject, ctx.project.id, ctx.role) == ("context", "standalone", "0000000001", "owner")
    assert ctx.permissions.view and ctx.permissions.manage and ctx.may(ACT) and ctx.project.offers("hello")
    assert ctx.token == "delegated-standalone-0000000001" and ctx.audit == {"via": "context", "client": "hello"}
    assert ctx.project.url == "/p/0000000001/" and ctx.project.address is None and ctx.project.ref == "0000000001"
    assert ctx.models.default("chat") == "llm-chat"
    # One call: the second request of the same person is answered from the cache, also to another route of the
    # project (the key is who calls and what the route asks, not the request); another token, its own.
    ctx_of(conn, scope=MEMBER)
    conn.context(method="GET", path="/api/queve/v1/projects/0000000001/hello/7", query="x=1",
                  headers={"authorization": "Bearer tok"}, project="0000000001", scope=MEMBER, delegate=True)
    assert [p for _, p in double.requests] == ["/internal/v1/context"]
    with pytest.raises(Refused):
        ctx_of(conn, token="tok2", scope=MEMBER)
    assert len(double.requests) == 2


def test_the_session_of_the_web_never_reaches_the_context(conn, double):
    """The SDK does not send a cookie, and queve (here its double) refuses it if it came."""
    ctx = conn.context(method="GET", path="/x", headers={"Cookie": "sessionid=abc", "X-CSRFToken": "t"},
                        project="0000000001")
    assert ctx.via == "anonymous"
    with pytest.raises(Refused) as refused:
        conn.call("POST", "context", json={"request": {"method": "GET", "path": "/x",
                                                        "headers": {"cookie": "sessionid=abc"}}})
    assert refused.value.status == 400


def test_what_queve_refuses_is_the_answer_of_the_request(conn):
    with pytest.raises(Refused) as refused:
        ctx_of(conn, token="otro")
    assert refused.value.status == 401 and refused.value.code == "invalid_token"
    assert refused.value.headers == {"WWW-Authenticate": "Bearer"}
    anonymous = conn.context(method="GET", path="/x", headers={}, project="0000000001")
    assert anonymous.via == "anonymous" and anonymous.project is None
    with pytest.raises(Refused) as missing:
        anonymous.project_or_refusal()
    assert missing.value.status == 404
    with pytest.raises(Refused) as person_only:
        _ = anonymous.api
    assert person_only.value.code == "person_only"


def test_a_key_is_asked_every_time_and_an_event_forgets_a_context(conn, double):
    for _ in range(2):
        assert ctx_of(conn, token="sk-key", keys=True).via == "key"
    assert len(double.requests) == 2
    ctx_of(conn)
    conn.forget("member.removed", project="0000000001", subject="standalone")
    ctx_of(conn)
    assert len(double.requests) == 4
    conn.forget("job.finished", project="0000000001")       # not one that changes it
    ctx_of(conn)
    assert len(double.requests) == 4


def test_the_credential_of_the_process_is_for_its_services(double):
    other = Connection(INTERNAL, OPENAI, "cred", "media", transport=double.transport)
    with pytest.raises(Refused) as refused:
        ctx_of(other)
    assert refused.value.code == "service_not_hosted"


# -- The public API -------------------------------------------------------------------------------------------------

def test_a_signed_link_of_the_double_is_only_for_its_path(conn, double):
    """As queve's (identity/links.py, read): the link is the person only for the path that was signed."""
    link = ctx_of(conn).api.link("/api/queve/v1/x/original")
    path, _, query = link.partition("?")
    access = query.split("=", 1)[1]
    found = conn.context(method="GET", path=path, access=access)
    assert (found.via, found.person.subject) == ("link", "standalone")
    with pytest.raises(Refused) as refused:
        conn.context(method="GET", path="/api/queve/v1/x/pdf", access=access)
    assert (refused.value.status, refused.value.code) == (401, "invalid_token")


def test_the_public_api_on_behalf_of_the_person_with_its_cache(conn, double):
    api = ctx_of(conn).api
    found = api.project("0000000001")
    assert isinstance(found, Project) and found.effective.services == ("hello",) and found.offers("hello")
    assert api.prices()["deferred_factor"] == "0.50"
    # The members, only as the process (as in queve: the person's token does not read them).
    assert conn.api().member("0000000001", "standalone")["permissions"]["manage"] is True
    assert conn.api().member("0000000001", "nadie") is None
    with pytest.raises(Refused) as refused:
        api.member("0000000001", "standalone")
    assert refused.value.status == 403
    assert api.usage()["refusal"] == "" and api.my_projects()[0]["role"] == "owner"
    assert api.link("/api/queve/v1/x").startswith("/api/queve/v1/x?access=double-")
    asked = len(double.requests)
    api.project("0000000001")
    api.prices()
    assert len(double.requests) == asked                       # kept
    conn.forget("project.changed", project="0000000001")
    api.project("0000000001")
    api.prices()                                               # not an event of the prices: still kept
    assert len(double.requests) == asked + 1
    conn.forget("prices.changed")                              # of no project: it forgets them all the same
    api.prices()
    assert len(double.requests) == asked + 2
    # Kept by the credential that asked: the process asks its own.
    conn.api().prices()
    assert len(double.requests) == asked + 3


def test_a_project_approved_is_not_kept_as_it_was(conn, double):
    """The approval changes the status of a project (requested to active): what the process kept of it, and the lists
    of the active projects, are forgotten then, as with any other change of its status (closed, reopened)."""
    api = conn.api()
    api.project("0000000001")
    api.projects(["0000000001"], status="active")
    asked = len(double.requests)
    conn.forget("project.approved", project="0000000001")
    api.project("0000000001")
    api.projects(["0000000001"], status="active")
    assert len(double.requests) == asked + 2


def test_the_public_api_of_the_process_in_bulk(conn, double):
    api = conn.api()
    assert set(api.projects(["0000000001", "0000000009"])) == {"0000000001"}
    people = api.people(["standalone", "nadie"])
    assert isinstance(people["standalone"], Person) and people["standalone"].name == "Persona suelta"
    assert all(isinstance(p, Project) for p in api.projects(["0000000001"]).values())
    api.notify("standalone", "Hola")
    assert double.notices == [("standalone", "Hola")]
    with pytest.raises(Refused) as refused:
        ctx_of(conn).api.request("POST", "/people/standalone/notices", json={"message": "Hola"})
    assert refused.value.status == 403                         # only the process, as in queve


def test_the_double_takes_the_credentials_and_gives_the_codes_of_queve(double):
    """SECURITY and STATUS: those of queve-v1.yaml (portal/tests/test_service_sdk_contract.py compares them)."""
    import httpx

    client = httpx.Client(transport=double.transport, base_url=INTERNAL)
    process = {"X-Queve-Service-Token": "cred", "X-Queve-Service": "hello"}
    person = {"Authorization": "Bearer tok"}
    key = {"Authorization": "Bearer sk-key"}
    assert client.get("/api/queve/v1/people?subject=standalone", headers=person).status_code == 403
    assert client.get("/api/queve/v1/people?subject=standalone", headers=process).status_code == 200
    assert client.get("/api/queve/v1/me/usage", headers=process).status_code == 401
    assert client.get("/api/queve/v1/me/usage", headers=key).status_code == 200
    assert client.get("/api/queve/v1/projects/0000000001", headers=key).status_code == 401
    assert client.post("/api/queve/v1/me/links", json={"path": "/api/x"}, headers=key).status_code == 403
    # A key in the routes of the process of the API of management is not a token there; in the others, 403 (the contract
    # layer compares these with queve).
    assert client.post("/api/queve/v1/people/standalone/notices", json={"message": "x"}, headers=key).status_code == 403
    assert client.get("/api/queve/v1/people?subject=standalone", headers=key).status_code == 401
    assert client.get("/api/queve/v1/projects/0000000001/members", headers=key).status_code == 401
    assert client.post("/api/queve/v1/me/links", json={"path": "/api/x"}, headers=person).status_code == 201
    assert client.post("/api/queve/v1/people/standalone/notices", json={"message": "x"},
                       headers=process).status_code == 201
    assert client.get("/api/queve/v1/prices").status_code == 401


def test_the_models_on_behalf_of_the_person(conn, double):
    models = ctx_of(conn).models
    assert models.chat([{"role": "user", "content": "Ada"}]) == "[simulado] Ada"
    # Its quota, by default: as LiteLLM 1.114.1 answers a budget that ran out, 422 budget_exceeded, as it came.
    double.models.refuse("chat")
    with pytest.raises(Refused) as refused:
        models.chat([{"role": "user", "content": "Ada"}])
    assert (refused.value.status, refused.value.type) == (422, "budget_exceeded")
    assert refused.value.message.startswith("Has alcanzado tu límite semanal")
    # Its limit per minute, 429 as it came too.
    double.models.refuse("chat", 429, "Has alcanzado tu límite.")
    with pytest.raises(Refused) as refused:
        models.chat([{"role": "user", "content": "Ada"}])
    assert refused.value.status == 429 and refused.value.message == "Has alcanzado tu límite."


def test_the_double_gives_the_headers_of_litellm_of_the_door():
    """Those that queve gives in each answer of a model (model_contract.ANSWER_HEADERS; the layer contract compares
    them with the real ones): the identifier, the model asked, the duration and, in a whole answer, its cost; the 429,
    its type and when it resets."""
    from queve_service import model_contract as contract
    from queve_service.model_double import Double as Models

    models = Models(("chat",))
    with httpx.Client(base_url="https://queve.test", transport=httpx.MockTransport(models.handle)) as c:
        chat = {"model": "llm-chat", "messages": [{"role": "user", "content": "Ada"}]}
        whole = c.post("/api/openai/v1/chat/completions", json=chat)
        streamed = c.post("/api/openai/v1/chat/completions", json={**chat, "stream": True})
        models.refuse("chat", 429, "Has alcanzado tu límite.")
        limited = c.post("/api/openai/v1/chat/completions", json=chat)
    assert all(whole.headers.get(h) for h in contract.ANSWER_HEADERS)
    # The model that answered is the exact one of the alias asked, also in each piece of a stream.
    assert whole.headers["Queve-Model"] == whole.json()["model"] == "qwen3.6-35b-a3b"
    assert {p["model"] for p in contract.chunks(streamed.text)} == {"qwen3.6-35b-a3b"}
    assert whole.headers["x-litellm-model-group"] == "llm-chat" and float(whole.headers[contract.COST_HEADER]) == 0
    assert all(streamed.headers.get(h) for h in contract.ANSWER_HEADERS) and contract.COST_HEADER not in streamed.headers
    assert limited.status_code == 429 and all(limited.headers.get(h) for h in contract.RATE_LIMIT_HEADERS)
    assert limited.headers["Retry-After"] == "60" and "x-litellm-call-id" not in limited.headers


def test_the_double_answers_a_completion_of_the_old_format():
    """/v1/completions (docs/design/custom-services.md, 4.10.1), with the uses of the chat: its text, its usage and
    the headers of the door, whole and in a stream (the usage at the end, if asked); and the chat keeps its route."""
    from queve_service import model_contract as contract
    from queve_service.model_double import Double as Models

    assert contract.USE_ROUTES["chat"] is contract.CHAT and contract.USE_ROUTES["reasoning"] is contract.CHAT
    models = Models(("chat",))
    with httpx.Client(base_url="https://queve.test", transport=httpx.MockTransport(models.handle)) as c:
        asked = {"model": "llm-chat", "prompt": "La capital de Francia es", "max_tokens": 5}
        whole = c.post("/api/openai/v1/completions", json=asked)
        streamed = c.post("/api/openai/v1/completions",
                          json={**asked, "stream": True, "stream_options": {"include_usage": True}})
        with pytest.raises(Exception, match="uses"):
            c.post("/api/openai/v1/completions", json={**asked, "model": "reranker"})
    answer = whole.json()
    assert whole.status_code == 200 and answer["object"] == "text_completion"
    assert answer["choices"][0]["text"] == "[simulado] La capital de Francia es" and answer["usage"]["total_tokens"]
    assert all(whole.headers.get(h) for h in contract.ANSWER_HEADERS)
    pieces = contract.chunks(streamed.text)
    assert "".join(p["choices"][0]["text"] for p in pieces if p["choices"]) == answer["choices"][0]["text"]
    assert pieces[-1]["usage"]["completion_tokens"] and contract.COST_HEADER not in streamed.headers
    assert [c.route for c in models.calls] == ["completion", "completion"]


def test_what_the_person_has_left_in_the_double(conn, double):
    """GET /me/usage of the double: what is left is its quota (`double.quota`), and why the person cannot ask anything
    at once now, `double.refusal`."""
    api = ctx_of(conn).api
    assert (api.usage()["remaining"], api.usage()["refusal"]) == (None, "")
    double.quota, double.refusal = 1.5, "Has alcanzado tu límite de 5 horas."
    assert (api.usage()["remaining"], api.usage()["refusal"]) == ("1.50", "Has alcanzado tu límite de 5 horas.")


def test_the_images_by_their_address():
    """As queve gives them (door/images.py): an address that opens that image without a key, and no other."""
    import httpx
    from queve_service import model_double

    double = model_double.Double(("image",))
    with httpx.Client(base_url=model_double.BASE, transport=httpx.MockTransport(double.handle)) as c:
        asked = {"model": "image", "prompt": "Un faro", "n": 2, "response_format": "url"}
        made = c.post("/api/openai/v1/images/generations", json=asked).json()["data"]
        assert len({m["url"] for m in made}) == 2 and [m["b64_json"] for m in made] == [None, None]
        assert c.get(made[0]["url"]).content.startswith(b"\x89PNG")
        with pytest.raises(model_double.Unexpected):
            c.get(made[0]["url"].replace("access=f.", "access=f.1"))
        with pytest.raises(model_double.Unexpected):
            c.post("/api/openai/v1/images/generations", json={**asked, "response_format": "png"})


def test_the_voice_and_the_images_on_behalf_of_the_person():
    """ctx.models.speak and ctx.models.image (a service of media): by the door, with the delegated token, the models of
    the catalog by default; their refusals as those of the chat."""
    manifest = {**MANIFEST, "service": [{**MANIFEST["service"][0], "uses": ["tts", "image"]}]}
    double = Double("hello", manifest=manifest, token="tok", credential="cred", events_key="events")
    connection = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest,
                            events_key="events")
    try:
        models = ctx_of(connection).models
        assert models.speak("Hola", voice="em_alex") == silent_mp3()
        assert double.models.calls[-1].body == {"model": "tts", "input": "Hola", "response_format": "mp3",
                                                "voice": "em_alex"}
        images = models.image("Un faro", n=2, size="512x512")
        assert len(images) == 2 and all(i.startswith(b"\x89PNG") for i in images)
        assert double.models.calls[-1].body["size"] == "512x512" and double.model_auth[-1] != ""
        double.models.refuse("image", 422, "Has alcanzado tu límite semanal.")
        with pytest.raises(Refused) as refused:
            models.image("Un faro")
        # As the person reads it: the message of the error of the door.
        assert refused.value.status == 422 and refused.value.message == "Has alcanzado tu límite semanal."
        double.models.unavailable("tts")
        with pytest.raises(Unavailable):
            models.speak("Hola")
    finally:
        connection.close()


def test_a_job_without_a_person_in_the_request_is_ordered_on_behalf_of_the_one_it_names(conn, double):
    """A hook or a periodic task (service.api(), the process): `on_behalf=(project, subject)` names whose job it is, an
    active member of a project of the service (as jobs/api/service.py, on_behalf_caller); without it, 401; with a person
    in the request, 400. queve keeps it in its audit (the double, in `audits`)."""
    jobs = conn.api().jobs
    part = {"kind": "batch.run", "resource": "llm-chat", "units": 2000}
    job = jobs.create("greetings", parts=[part], on_behalf=("0000000001", "standalone"))
    assert job["subject"] == "standalone" and job["status"] == "queued"
    done = jobs.immediate("greeting", params={"characters": 42}, on_behalf=("0000000001", "standalone"))
    assert done["status"] == "completed"
    assert [a["action"] for a in double.audits] == ["job.on-behalf", "job.on-behalf"]
    with pytest.raises(Refused) as refused:
        jobs.create("greetings", parts=[part])
    assert refused.value.status == 401
    with pytest.raises(Refused) as refused:
        jobs.create("greetings", parts=[part], on_behalf=("0000000001", "otra"))
    assert refused.value.status == 404
    with pytest.raises(Refused) as refused:
        ctx_of(conn).api.jobs.create("greetings", parts=[part], on_behalf=("0000000001", "standalone"))
    assert refused.value.status == 400


def test_the_double_refuses_and_fails_jobs_as_queve_for_the_quota_and_the_cap(conn, double):
    """What a service needs to test those failures: over the cap of the job (max_cost of its [[job_type]], or 50) or
    over the quota of the person (`double.quota`, the credits left this week), a 429 job_cost_cap or a 422
    quota_exceeded (budget_exceeded, as LiteLLM) when it is ordered or started ( a job that may wait queues with very low priority instead); what a hook adds while
    it runs (`double.grow`), the job fails with its code in `error_code`. As jobs/queue/costs.py."""
    jobs = ctx_of(conn).api.jobs
    part = {"kind": "batch.run", "resource": "llm-chat", "units": 10 ** 7}      # 500 credits: over 50
    with pytest.raises(Refused) as refused:
        jobs.create("greetings", parts=[part])
    assert (refused.value.status, refused.value.code) == (429, "job_cost_cap") and not double.jobs
    held = jobs.create("greetings", hold=True)
    with pytest.raises(Refused) as refused:
        conn.api().jobs.start(held["id"], parts=[part])
    assert refused.value.code == "job_cost_cap" and not double.parts[held["id"]]          # still held
    # The quota of the person: refused if it may not wait, with very low priority if it may.
    double.quota = 0.05
    small = {**part, "units": 2000}                                                         # 0.10 credits
    with pytest.raises(Refused) as refused:
        jobs.create("greetings", parts=[small], allow_very_low=False)
    assert (refused.value.status, refused.value.code, refused.value.type) == (422, "quota_exceeded", "budget_exceeded")
    assert jobs.create("greetings", parts=[small])["priority"] == "very_low"
    with pytest.raises(Refused) as refused:
        jobs.create("greetings", parts=[small], now=True)
    assert refused.value.code == "quota_exceeded"
    # While it runs: what a hook adds over the cap or the quota fails it, with its code.
    double.quota = None
    running = jobs.create("greetings", parts=[small])
    assert double.grow(running["id"], [small])["status"] == "queued"
    failed = double.grow(running["id"], [part])
    assert failed["status"] == "failed" and failed["error_code"] == "job_cost_cap" and "tope" in failed["error"]
    assert jobs.get(running["id"])["error_code"] == "job_cost_cap"
    double.quota = 0
    other = jobs.create("greetings", parts=[{**small, "units": 0}])
    assert double.grow(other["id"], [small])["error_code"] == "quota_exceeded"
    # And a failure that the test says.
    assert double.fail(jobs.create("greetings", parts=[])["id"], "Se acabó.", "quota_exceeded")["error"] == "Se acabó."


def test_the_chat_in_a_stream_gives_each_piece_as_it_comes(conn, double):
    """ctx.models.stream reads the answer as it comes, not whole before its first piece: here, when the service has
    its first piece, the double has sent only the beginning of the answer."""
    double.models.answer("chat", "uno dos tres cuatro cinco")
    pieces = ctx_of(conn).models.stream([{"role": "user", "content": "Cuenta"}])
    assert next(pieces) == {"delta": "uno"}
    assert 0 < double.models.streamed < 5
    rest = list(pieces)
    assert "".join(p["delta"] for p in rest if "delta" in p) == " dos tres cuatro cinco"
    assert rest[-1]["usage"]["completion_tokens"] > 0
    # A refusal, before any piece.
    double.models.refuse("chat", 422, "Has alcanzado tu límite.")
    with pytest.raises(Refused) as refused:
        next(ctx_of(conn).models.stream([{"role": "user", "content": "Cuenta"}]))
    assert refused.value.status == 422 and refused.value.message == "Has alcanzado tu límite."


def test_a_turn_of_an_agent_gives_its_text_and_the_tools_that_it_asks_for(conn, double):
    """ctx.models.turn: the text as it comes and, before the tokens, the tools that the model asks for, whole (their
    arguments come in pieces), with the definitions of the tools in the request."""
    tools = [{"type": "function", "function": {"name": "buscar", "parameters": {"type": "object"}}}]
    double.models.answer("chat", {"content": "Busco", "tool_calls": [
        {"id": "call-1", "name": "buscar", "arguments": '{"q": "plazos"}'},
        {"id": "call-2", "name": "leer", "arguments": '{"art": 3}'}]})
    pieces = list(ctx_of(conn).models.turn([{"role": "user", "content": "¿Plazos?"}], tools=tools))
    assert "".join(p["delta"] for p in pieces if "delta" in p) == "Busco"
    [asked] = [p["tool_calls"] for p in pieces if "tool_calls" in p]
    assert asked == [{"id": "call-1", "name": "buscar", "arguments": '{"q": "plazos"}'},
                     {"id": "call-2", "name": "leer", "arguments": '{"art": 3}'}]
    assert "usage" in pieces[-1] and pieces.index({"tool_calls": asked}) < len(pieces) - 1
    assert double.models.calls[-1].body["tools"] == tools
    # Without tools asked, only the text and the tokens.
    double.models.answer("chat", "Hecho")
    assert [k for p in ctx_of(conn).models.turn([{"role": "user", "content": "Hola"}]) for k in p] == [
        "delta", "usage"]


def test_rerank_gives_the_relevance_of_each_document_in_their_order():
    """ctx.models.rerank, of a service whose manifest says that it uses the reranker."""
    manifest = {**MANIFEST, "service": [{**MANIFEST["service"][0], "uses": ["rerank"]}]}
    double = Double("hello", manifest=manifest, token="tok", credential="cred", events_key="events")
    connection = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest,
                            events_key="events")
    try:
        models = ctx_of(connection).models
        found = models.rerank("plazo de matrícula", ["el horario", "el plazo de matrícula", "matrícula"])
        assert found[1] == 1.0 and found[0] == 0.0 and 0 < found[2] < 1
        assert double.models.calls[-1].body["model"] == "reranker"
        assert models.rerank("nada", []) == []
    finally:
        connection.close()


def test_a_job_of_a_type_of_the_service_with_its_parts_and_files(conn, double):
    jobs = ctx_of(conn).api.jobs
    made = jobs.create("greetings", title="Saludos", params={"names": 2},
                       parts=[{"kind": "batch.run", "resource": "llm-chat", "input": "line\n", "units": 2000}],
                       inputs={"input/names.json": b'["Ada", "Grace"]'})
    assert made["status"] == "queued" and made["progress"]["parts_total"] == 1
    # What it reserves, the double says it as queve: 2000 tokens at the highest deferred price of the model.
    assert made["estimated_cost"] == "0.10" and made["subject"] == "standalone" and made["details"] == {}
    double.complete(made["id"], [b'{"custom_id": "0"}\n'])
    process = conn.api().jobs
    [(part, output)] = process.outputs(made["id"], "batch.run")
    assert part["kind"] == "batch.run" and output.read() == b'{"custom_id": "0"}\n' and "data" not in part
    assert process.read(made["id"], "input/names.json") == b'["Ada", "Grace"]'
    process.write(made["id"], "result/greetings.txt", "Ada: hola\n")
    assert "result/greetings.txt" in process.files(made["id"], "result/")
    double.finish(made["id"])
    assert jobs.result(made["id"]) == b"Ada: hola\n" and jobs.get(made["id"])["results"] == ["txt"]
    # Its parts and its files, only with the credential of the process (which Jobs sends for them).
    alone = ctx_of(conn).api.request
    with pytest.raises(Refused) as refused:
        alone("GET", f"/jobs/{made['id']}/parts")
    assert refused.value.status == 403


# -- The keys of the data -------------------------------------------------------------------------------------------

def test_the_keys_of_the_data_seal_and_open_in_the_process(conn, double):
    keys = conn.keys
    sealed = [keys.seal(f"nota {n}", ("0000000001", "standalone")) for n in range(100)]
    assert all(s.startswith("qvk1:") for s in sealed) and len(set(sealed)) == 100
    assert keys.seal("", ("0000000001", "")) == "" and keys.seal("libre", None) == "libre"
    assert double._keys[("0000000001", "standalone")]          # asked by its subject
    keys.clear()
    asked = len(double.requests)
    assert keys.unseal_many(sealed) == [f"nota {n}" for n in range(100)]
    assert len(double.requests) == asked + 1                   # 100 values, one call
    assert keys.unseal("sin cifrar") == "sin cifrar"


def test_a_key_destroyed_leaves_its_values_unreadable(conn, double):
    sealed = conn.keys.seal("secreto", ("0000000001", ""))
    double.destroy("0000000001")
    conn.forget("project.deleting", project="0000000001")
    assert conn.keys.unseal(sealed) is None
    # Without a key, nothing is kept in the clear: an error.
    with pytest.raises(Unavailable) as missing:
        conn.keys.seal("otro", ("0000000001", ""))
    assert missing.value.code == "data_key_unavailable" and isinstance(missing.value, QueveError)


def test_the_keys_of_a_person_whose_account_went_are_forgotten_in_every_project(conn, double):
    double.open_project("0000000002", "Otro")
    for project in ("0000000001", "0000000002"):
        double.join("standalone", project)
        for owner in ((project, "standalone"), (project, "")):
            conn.keys.seal("x", owner)
    assert len(conn.keys._by_owner) == 4
    conn.forget("person.deleted", subject="standalone")
    assert set(conn.keys._by_owner) == {("0000000001", ""), ("0000000002", "")}
    conn.forget("person.deleted")                              # of nobody: nothing
    assert len(conn.keys._by_owner) == 2


# -- The receiver of the calls back ---------------------------------------------------------------------------------

def call(receiver, path, body: dict | bytes, *, delivery="d1", credential="cred", signed="events"):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    headers = {"X-Queve-Service-Token": credential, "X-Queve-Delivery": delivery}
    if path == "/events" and signed:
        headers["X-Queve-Signature"] = webhooks.sign(signed, raw)
    return receiver.handle("POST", path, headers, raw)


@pytest.fixture
def receiver(conn):
    return hooks.Receiver("hello", conn)


def test_an_event_is_signed_forgets_what_it_changes_and_is_taken_once(receiver, conn):
    got = []
    receiver.event("project.deleting")(got.append)
    ctx_of(conn)
    event = {"id": "e1", "type": "project.deleting", "project": "0000000001", "data": {"slug": "0000000001"},
             "created_at": "2026-12-12T10:00:00+00:00"}
    assert call(receiver, "/events", event) == (200, {"ok": True})
    assert call(receiver, "/events", event) == (200, {"ok": True})          # the same delivery: once
    assert [(e.id, e.project) for e in got] == [("e1", "0000000001")]
    assert len(conn.cache) == 0
    assert call(receiver, "/events", event, delivery="d2", signed="")[0] == 403
    assert call(receiver, "/events", event, delivery="d3", credential="otra")[0] == 403
    # Signed with the credential, which travels in a header: not taken.
    assert call(receiver, "/events", event, delivery="d4", signed="cred")[0] == 403


@pytest.mark.django_db
def test_an_event_that_one_process_gets_makes_every_process_of_the_service_forget(double):
    """queve delivers each event once, to one process of the service (the services host has several workers, and two
    replicas during an update): what that process forgets, the others forget too before they use what they kept, by
    the table of the forgotten events in the database of the service (forgets.py). Without it, a member kept seeing
    for up to 60 s what an owner had just changed (tests/e2e/documents/test_member_experts.py)."""
    def process():
        return Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=MANIFEST,
                          events_key="events", platform_key=double.platform_key, shared=True)

    one, other = process(), process()
    other.api().project("0000000001")
    other.api().prices()
    asked = len(double.requests)
    other.api().project("0000000001")
    assert len(double.requests) == asked                       # kept in that process
    event = {"id": "e9", "type": "offer.changed", "project": "0000000001", "data": {"slug": "0000000001"}}
    assert call(hooks.Receiver("hello", one), "/events", event) == (200, {"ok": True})
    other.api().project("0000000001")
    assert len(double.requests) == asked + 1                   # forgotten there too, though the event reached the other
    other.api().prices()
    assert len(double.requests) == asked + 1                   # not an event of the prices: still kept
    other.api().project("0000000001")
    assert len(double.requests) == asked + 1                   # forgotten once, not at every read
    one.close()
    other.close()


def test_a_failure_of_the_service_is_tried_again(receiver):
    calls = []

    def fails(event):
        calls.append(event)
        if len(calls) == 1:
            raise RuntimeError("boom")

    receiver.event("member.removed")(fails)
    event = {"id": "e2", "type": "member.removed", "project": "0000000001", "data": {"subject": "x"}}
    assert call(receiver, "/events", event)[0] == 500
    assert call(receiver, "/events", event)[0] == 200 and len(calls) == 2


def test_each_call_back_of_the_contract(receiver):
    receiver.remaining(lambda project: 0)
    receiver.inactive_person(lambda person: 3)
    receiver.probe(lambda project, subject: {"expert": "k2"})
    receiver.served_models(lambda project, subject, model: ["hello-1"] if not model else model == "hello-1")
    receiver.check("hello-greetings")(lambda now: (1, "lento"))
    receiver.signal(lambda now: "nada guardado hoy")
    receiver.contribution("service-buttons")(lambda project, subject, manage: [{"title": "Saludos", "url": "/x"}])
    receiver.contribution("a-new-point")(lambda project, subject, manage: [{"seen_by": subject}])
    receiver.periodic("forget-old")(lambda: 2)
    assert call(receiver, "/remaining", {"project": "p"}) == (200, {"remaining": 0})
    assert call(receiver, "/inactive-person", {"subject": "s"}) == (200, {"deleted": 3})
    assert call(receiver, "/probe", {"project": "p", "subject": "s"}) == (200, {"given": {"expert": "k2"}})
    assert call(receiver, "/served-models", {"project": "p"}) == (200, {"models": ["hello-1"]})
    assert call(receiver, "/served-models", {"project": "p", "model": "hello-1"}, delivery="d2") == \
        (200, {"serves": True})
    assert call(receiver, "/checks", {"now": "2026-12-12T10:00:00+00:00"}) == \
        (200, {"checks": [{"name": "hello-greetings", "status": 1, "text": "lento"}], "signals": ["nada guardado hoy"]})
    assert call(receiver, "/contributions", {"point": "service-buttons", "project": "p"})[1] == \
        {"items": [{"title": "Saludos", "url": "/x"}]}
    assert call(receiver, "/contributions", {"point": "custom-cards", "project": "p"}, delivery="d3")[0] == 404
    # The points are open: a new one, without changing the SDK.
    assert call(receiver, "/contributions", {"point": "a-new-point", "project": "p", "subject": "s"},
                delivery="d4")[1] == {"items": [{"seen_by": "s"}]}
    with pytest.raises(ValueError):
        receiver.contribution("Not A Point")
    assert call(receiver, "/periodic/forget-old", {}) == (200, {"ok": True, "result": 2})
    assert call(receiver, "/periodic/otra", {})[0] == 404
    assert call(receiver, "/nada", {})[0] == 404


class Greetings(hooks.JobType):
    def on_split(self, call):
        return [hooks.Part("batch.run", "llm-chat", input_path="input/0.jsonl", units=90)]

    def on_merge(self, call):
        [(_, output)] = call.jobs.outputs(call.job["id"], "batch.run")
        call.jobs.write(call.job["id"], "result/greetings.txt", output)
        call.job["state"]["written"] = True             # what it changes of the call is not sent: only its value
        return hooks.JobUpdate(results={"txt": "result/greetings.txt"}, params={**call.job["params"], "greeted": 1})

    def offered(self, call):
        return call.project == "0000000001"

    def describe(self, call):
        return {"notice": "Saludos listos."} if "notice" in call.aspects else {}

    def finish(self, call):
        raise QueveError(422, "Los saludos no se pueden unir.", "not_joinable")

    def order(self, ctx, fields, files, estimate_only):
        if not fields.get("names"):
            raise QueveError(400, "Falta un nombre.", "missing_names")
        if estimate_only:
            return [hooks.Part("batch.run", "llm-chat", units=90)]
        return ctx.api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "llm-chat",
                                                        "input": "x\n"}])


def test_the_hooks_of_a_type_of_job(receiver, conn, double):
    receiver.job_type("greetings", Greetings)
    made = ctx_of(conn).api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "llm-chat",
                                                              "input": "x\n"}])
    double.complete(made["id"], [b"hola"])
    job = {"id": made["id"], "type": "greetings", "project": "0000000001", "subject": "standalone",
           "status": "merging", "params": {"names": 1}, "state": {}, "results": {}}
    status, answer = call(receiver, "/jobs/greetings/on_merge", {"job": job})
    assert (status, answer) == (200, {"results": {"txt": "result/greetings.txt"}, "params": {"names": 1, "greeted": 1}})
    assert double.files[made["id"]]["result/greetings.txt"] == b"hola"
    assert call(receiver, "/jobs/greetings/on_split", {"job": job}, delivery="d2")[1] == {
        "parts": [{"kind": "batch.run", "resource": "llm-chat", "input_path": "input/0.jsonl", "units": 90}]}
    assert call(receiver, "/jobs/greetings/offered", {"job": job, "project": "0000000001"})[1] == {"offered": True}
    assert call(receiver, "/jobs/greetings/describe", {"job": job, "aspects": ["notice"]})[1] == \
        {"describe": {"notice": "Saludos listos."}}
    refused = call(receiver, "/jobs/greetings/finish", {"job": job})[1]
    assert refused == {"refused": {"status": 422, "error": {"message": "Los saludos no se pueden unir.",
                                                              "type": "invalid_request_error", "code": "not_joinable"}}}
    assert call(receiver, "/jobs/greetings/notice", {"job": job})[0] == 404
    assert call(receiver, "/jobs/otro/on_merge", {"job": job})[0] == 404


class Chapters(hooks.JobType):
    """A type with every hook of the cycle: its division gives a part per line, each part may add one more, and its
    finish gives the part that joins them."""

    def on_split(self, call):
        if call.output.read() == b"":
            raise QueveError(422, "No hay nada que dividir.", "empty")
        return [hooks.Part("batch.run", "llm-chat", params={"line": line}, units=10000)
                for line in call.output.read().decode().splitlines()]

    def on_part_done(self, call):
        done = call.job["state"].get("done", 0) + 1
        more = [hooks.Part("batch.run", "llm-chat", params={"line": "otra"}, units=10000)] \
            if call.part["params"].get("line") == "más" else []
        return hooks.JobUpdate(parts=more, state={"done": done})

    def finish(self, call):
        return hooks.JobUpdate(parts=[hooks.Part("chapters.merge", "cpu")])

    def on_merge(self, call):
        call.jobs.write(call.job["id"], "result/all.txt", call.output)
        return hooks.JobUpdate(results={"txt": "result/all.txt"},
                               params={**call.job["params"], "done": call.job["state"]["done"]})


def test_the_double_runs_a_job_through_every_hook_of_its_type(receiver, conn, double):
    """queve.run: the division, each part with on_part_done (and what it adds), finish and the merge part with
    on_merge, as the Distribution; what each hook answers changes the job (its params, its state, its results)."""
    receiver.job_type("greetings", Chapters)
    jobs = ctx_of(conn).api.jobs
    made = jobs.create("greetings", params={"n": 1}, split={"kind": "chapters.split", "resource": "cpu", "input": "x"})
    outputs = {"chapters.split": "uno\nmás", "chapters.merge": "todo"}
    job = double.run(made["id"], lambda part: outputs.get(part["kind"], f"hecho {part['params'].get('line')}"),
                     receiver=receiver)
    assert job["status"] == "completed" and job["results"] == ["txt"]
    assert [(p["kind"], p["params"].get("line"), p["status"]) for p in double.parts[made["id"]]] == [
        ("chapters.split", None, "completed"), ("batch.run", "uno", "completed"), ("batch.run", "más", "completed"),
        ("batch.run", "otra", "completed"), ("chapters.merge", None, "completed")]
    assert job["params"] == {"n": 1, "done": 3} and double.states[made["id"]] == {"done": 3}
    assert double.files[made["id"]]["result/all.txt"] == b"todo"
    # What the hooks add is reserved as queve reserves it (grow): over the cap, the job fails with its code.
    assert float(job["estimated_cost"]) > 0
    # A failed part: no on_part_done, and the merge goes on with the rest.
    made = jobs.create("greetings", split={"kind": "chapters.split", "resource": "cpu", "input": "x"})
    job = double.run(made["id"], ["uno\ndos", "a", "todo"], receiver=receiver, failed={2: "sin respuesta"})
    assert job["status"] == "completed" and double.states[made["id"]] == {"done": 1}
    # A division refused fails the job with its message, nothing else run.
    made = jobs.create("greetings", split={"kind": "chapters.split", "resource": "cpu", "input": "x"})
    job = double.run(made["id"], [""], receiver=receiver)
    assert job["status"] == "failed" and job["error"] == "No hay nada que dividir."
    assert [p["kind"] for p in double.parts[made["id"]]] == ["chapters.split"]


def test_the_double_runs_a_type_without_a_merge_part_with_on_merge_alone(receiver, conn, double):
    """Without finish, on_merge without a part (map-merge), and a finish that rejects fails the job."""
    receiver.job_type("greetings", Greetings)
    made = ctx_of(conn).api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "llm-chat",
                                                              "input": "x\n"}])
    job = double.run(made["id"], [b"hola"], receiver=receiver)
    assert job["status"] == "failed" and "Los saludos no se pueden unir." in job["error"]

    class NoFinish(Greetings):
        finish = None

    receiver.job_type("greetings", NoFinish)
    made = ctx_of(conn).api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "llm-chat",
                                                              "input": "x\n"}])
    job = double.run(made["id"], [b"hola"], receiver=receiver)
    assert job["status"] == "completed" and job["results"] == ["txt"] and job["params"] == {"greeted": 1}
    assert double.files[made["id"]]["result/greetings.txt"] == b"hola"


def test_the_double_of_the_models_gives_logprobs(conn, double):
    """The probabilities of the tokens (a classifier reads the letter of its answer): given by the test, or each word
    certain when the service asks them."""
    models = ctx_of(conn).models
    double.models.answer("chat", {"content": "B", "logprobs": {"content": [
        {"token": "B", "logprob": -0.1, "top_logprobs": [{"token": "B", "logprob": -0.1},
                                                          {"token": "A", "logprob": -2.4}]}]}})
    found = models.complete({"model": "llm-chat", "messages": [{"role": "user", "content": "¿A o B?"}],
                            "logprobs": True, "top_logprobs": 2})
    choice = found["choices"][0]
    assert choice["message"]["content"] == "B" and choice["logprobs"]["content"][0]["top_logprobs"][1]["token"] == "A"
    found = models.complete({"model": "llm-chat", "messages": [{"role": "user", "content": "hola mundo"}],
                            "logprobs": True, "top_logprobs": 1})
    tokens = found["choices"][0]["logprobs"]["content"]
    assert "".join(t["token"] for t in tokens) == "[simulado] hola mundo"
    assert all(t["logprob"] == 0.0 and len(t["top_logprobs"]) == 1 for t in tokens)
    assert "logprobs" not in models.complete({"model": "llm-chat",
                                            "messages": [{"role": "user", "content": "x"}]})["choices"][0]


def test_a_job_ordered_by_the_api_of_the_jobs(receiver, conn, double):
    receiver.job_type("greetings", Greetings)
    context = conn.call("POST", "context", json={"request": {"method": "POST", "path": "/api/queve/v1/jobs",
                                                              "headers": {"authorization": "Bearer tok"}},
                                                  "delegate": True}).json()

    order = {"type": "greetings", "context": context, "fields": {"names": ["Ada"]}}
    status, answer = call(receiver, "/jobs/greetings/create", order)
    assert status == 200 and answer["job"].startswith("job_qdouble")
    assert call(receiver, "/jobs/greetings/create", {**order, "fields": {}}, delivery="d2")[1]["refused"]["error"][
        "code"] == "missing_names"
    assert call(receiver, "/jobs/greetings/create", {**order, "fields": {"names": ["A"]}, "estimate_only": True},
                delivery="d3")[1] == {"parts": [{"kind": "batch.run", "resource": "llm-chat", "units": 90}]}
    # A file of the job: its reference (QueveFile), with the name and the type that the person gave it (the title of
    # the job), never its bytes; the service reads it from queve (docs/service-development-guide.md, 13.4).
    given = []
    receiver.job_type("greetings", type("Named", (Greetings,), {"order": lambda self, ctx, fields, files, only: (
        given.append(files["file"]), [hooks.Part("batch.run", "llm-chat", units=1)])[1]}))
    reference = double.upload(b"ID3 an audio", "clase.mp3", "audio/mpeg")
    meta = {"type": "greetings", "context": context, "fields": {}, "estimate_only": True, "files": [reference]}
    assert call(receiver, "/jobs/greetings/create", meta, delivery="d4")[0] == 200
    file = given[0]
    assert isinstance(file, QueveFile) and (file.id, file.name, file.content_type, file.size) == (
        reference["id"], "clase.mp3", "audio/mpeg", 12)
    assert file.read() == b"ID3 an audio" and file.sha256 == hashlib.sha256(b"ID3 an audio").hexdigest()
    # Several files in the same field (a batch of documents): all of them, with getlist; by its name, the last one.
    lists = []
    receiver.job_type("greetings", type("Many", (Greetings,), {"order": lambda self, ctx, fields, files, only: (
        lists.append((files.getlist("file"), files["file"], files.getlist("other"))),
        [hooks.Part("batch.run", "llm-chat", units=1)])[1]}))
    meta["files"] = [double.upload(n.encode(), f"{n}.md", "text/markdown") for n in ("a", "b")]
    assert call(receiver, "/jobs/greetings/create", meta, delivery="d5")[0] == 200
    every, last, none = lists[0]
    assert [(f.name, f.read()) for f in every] == [("a.md", b"a"), ("b.md", b"b")] and last.name == "b.md"
    assert none == []


def test_a_file_of_queve_is_read_by_pieces_and_given_to_a_job_by_its_reference(double, conn):
    """QueveFile (files.py): open by pieces and by ranges, local (a temporary file), and jobs.create(inputs=…) with its
    reference, which queve links into the job without its bytes (docs/service-development-guide.md, 13.4)."""
    data = bytes(range(256)) * 4096                      # 1 MiB
    file = QueveFile.from_json(conn, double.upload(data, "clase.wav", "audio/wav"))
    with file.open() as f:
        assert f.read(10) == data[:10] and f.read() == data[10:]
    with file.open(100, 109) as f:
        assert f.read() == data[100:110]
    with file.local() as path:
        assert path.read_bytes() == data and path.suffix == ".wav"
    assert not path.exists()
    with pytest.raises(NotFound):
        QueveFile(conn, "file-nothing").read()
    api = ctx_of(conn).api
    made = api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "cpu", "input_path": "input/source"}],
                           inputs={"input/source": file})
    assert double.files[made["id"]]["input/source"] == data
    # A file of another person (or of another project) does not exist for a job of this one.
    other = QueveFile.from_json(conn, double.upload(b"x", "b.wav", person="someone"))
    with pytest.raises(Refused) as refused:
        api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "cpu"}], inputs={"input/source": other})
    assert refused.value.status == 404 and refused.value.code == "file_not_found"


def test_what_the_receiver_registers_against_the_manifest(receiver):
    receiver.event("project.deleting")(print)
    receiver.contribution("service-buttons")(print)
    manifest = {"consumer": [{"events": ["project.deleting", "member.removed"]}], "contributions": ["service-buttons"],
                "hooks": ["remaining"]}
    assert receiver.problems(manifest) == ["event member.removed: declared, not registered",
                                           "hook remaining: declared, not registered"]


@pytest.mark.skipif(not (CONTRACT / "queve-hooks-v1.yaml").exists(), reason="without the working tree (config/api)")
def test_the_receiver_serves_every_call_back_of_the_contract():
    yaml = pytest.importorskip("yaml")

    doc = yaml.safe_load((CONTRACT / "queve-hooks-v1.yaml").read_text(encoding="utf-8"))
    assert set(doc["paths"]) == set(hooks.PATHS)
    hook = doc["paths"]["/jobs/{type}/{hook}"]["post"]["parameters"][2]["schema"]["enum"]
    assert set(hook) == set(hooks.JOB_HOOKS)
    points = doc["paths"]["/contributions"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert points["properties"]["point"]["pattern"] == hooks.POINT.pattern
    answer = doc["components"]["schemas"]["JobHookAnswer"]["properties"]
    assert set(answer) == {f.name for f in __import__("dataclasses").fields(hooks.JobUpdate)} | {"refused"}


# -- The capabilities -----------------------------------------------------------------------------------------------

def test_the_capabilities_and_the_version_of_the_contract():
    found = capabilities.Capabilities({"capabilities": ["served-models@1"]})
    assert found.has("served-models@1") and not found.has("own-pages@1")
    with pytest.raises(capabilities.Missing):
        found.require("own-pages@1")
    assert capabilities.compatible("1.0") and not capabilities.compatible("2.0") and not capabilities.compatible("1.9")
    assert capabilities.problems({"contract": "2.0", "capabilities": ["telepathy@1"]}) == [
        "it asks the contract 2.0, and this SDK speaks 1.2", "unknown capability telepathy@1"]


def test_a_service_asks_what_the_platform_has_and_what_it_lacks_says_so(conn, double):
    """queve has every optional part; a platform that lacks one says it, and answers 501 to what needs it."""
    assert all(conn.platform.has(name) for name in capabilities.PLATFORM)
    conn.platform.require("jobs@1")
    double.lack("jobs@1", "events@1")
    other = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, events_key="events")
    assert not other.platform.has("jobs@1") and other.platform.has("prices@1")
    with pytest.raises(QueveError) as asked:
        other.platform.require("jobs@1")
    with pytest.raises(Refused) as used:
        ctx_of(other).api.get("/jobs")
    assert (asked.value.status, asked.value.error) == (used.value.status, used.value.error)
    assert used.value.status == 501 and used.value.code == "capability_absent"
    # An event that it will never take does not wait in the outbox.
    from queve_service import outbox

    with pytest.raises(Refused) as event:
        other.emit("greeting.saved", double.project)
    assert not outbox._retryable(event.value)
    with pytest.raises(ValueError, match="telepathy@1"):
        other.platform.has("telepathy@1")


def test_a_platform_that_does_not_say_what_it_has_is_queve(conn, monkeypatch):
    """A queve of the contract 1.0, before `capabilities`."""
    monkeypatch.setattr(conn, "_default_models", lambda: {"models": {}})
    assert conn.platform.has("jobs@1")


def test_a_service_that_asks_what_this_sdk_does_not_have_does_not_start(settings, monkeypatch):
    """The process that runs a service (alone, or the services host) checks its manifest when it starts (the app of the
    state of the SDK, ready), as queve does when it loads the manifests (portal/config/manifests.py)."""
    from django.apps import apps

    manifests = {"hello": {"contract": "1.0", "capabilities": ["own-pages@1"]},
                 "other": {"contract": "1.0", "capabilities": ["shared-identifiers@1"]}}
    monkeypatch.setattr(capabilities, "manifest_of", lambda service: manifests[service])
    capabilities.check(["hello"])
    with pytest.raises(capabilities.Incompatible, match="other: unknown capability shared-identifiers@1"):
        capabilities.check(["hello", "other"])
    settings.HOSTED_SERVICES = ["other"]
    with pytest.raises(capabilities.Incompatible):
        apps.get_app_config("queve_sdk").ready()
    settings.HOSTED_SERVICES = ["hello"]
    apps.get_app_config("queve_sdk").ready()


@pytest.mark.skipif(not (CONTRACT / "queve-manifest-v1.schema.json").exists(), reason="without the working tree")
def test_the_capabilities_are_those_of_the_schema_of_the_manifest():
    schema = json.loads((CONTRACT / "queve-manifest-v1.schema.json").read_text(encoding="utf-8"))
    assert set(schema["$defs"]["capability"]["enum"]) == set(capabilities.KNOWN)


# -- A route of Django ----------------------------------------------------------------------------------------------

@pytest.fixture
def routes(settings, conn, double):
    from django.http import JsonResponse
    from django.urls import clear_url_caches, path

    from queve_service import web

    service = web.Service("hello")

    @service.route(GET=MEMBER, POST=ACT)
    def view(request, ctx, ref):
        project = ctx.project_or_refusal()
        if request.method == "POST":
            return JsonResponse({"said": ctx.models.chat([{"role": "user", "content": "Ada"}])}, status=201)
        return JsonResponse({"project": project.id, "person": ctx.person.subject})

    def served(request, ctx):
        return JsonResponse({"choices": [{"message": {"content": f"{ctx.person.subject} en {ctx.project.id}"}}]})

    urls = types.ModuleType("sdk_urls")
    urls.urlpatterns = [path("api/queve/v1/projects/<str:ref>/hello", view), *service.hook_urls(),
                        *service.served_urls(served)]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    web.use("hello", conn)
    yield
    web.use("hello", None)
    clear_url_caches()


@pytest.mark.django_db
def test_a_route_with_its_context(client, routes, double):
    api = "/api/queve/v1/projects/0000000001/hello"
    ok = client.get(api, HTTP_AUTHORIZATION="Bearer tok")
    assert ok.status_code == 200 and ok.json() == {"project": "0000000001", "person": "standalone"}
    assert client.post(api, HTTP_AUTHORIZATION="Bearer tok").json() == {"said": "[simulado] Ada"}
    refused = client.get(api, HTTP_AUTHORIZATION="Bearer otro")
    assert refused.status_code == 401 and refused["WWW-Authenticate"] == "Bearer"
    assert client.get("/api/queve/v1/projects/otro/hello", HTTP_AUTHORIZATION="Bearer tok").status_code == 404
    assert client.delete(api, HTTP_AUTHORIZATION="Bearer tok").status_code == 405
    double.models.unavailable()
    assert client.post(api, HTTP_AUTHORIZATION="Bearer tok").status_code == 503


@pytest.mark.django_db
def test_the_models_that_it_serves_by_their_route(client, routes):
    """served-models@1: queve sends each request with a token of context of who asks; the view gets its context."""
    url = "/internal/hello/v1/openai/chat/completions"
    answer = client.post(url, json.dumps({"model": "hello-x"}), content_type="application/json",
                         HTTP_AUTHORIZATION="Bearer tok")
    assert answer.status_code == 200, answer.content
    assert answer.json()["choices"][0]["message"]["content"] == "standalone en 0000000001"
    assert client.post(url, "{}", content_type="application/json").status_code == 401
    assert client.get(url, HTTP_AUTHORIZATION="Bearer tok").status_code == 405


@pytest.mark.django_db
def test_the_calls_back_by_their_route(client, routes):
    from queve_service import web

    web.receiver("hello").remaining(lambda project: 2)
    answer = client.post("/internal/hello/v1/hooks/remaining", json.dumps({"project": "p"}),
                         content_type="application/json", HTTP_X_QUEVE_SERVICE_TOKEN="cred", HTTP_X_QUEVE_DELIVERY="1")
    assert answer.status_code == 200 and answer.json() == {"remaining": 2}
    assert client.post("/internal/hello/v1/hooks/remaining", "{}", content_type="application/json").status_code == 403


@pytest.mark.django_db
def test_the_service_emits_after_the_commit_confirms_and_audits(routes, conn, double):
    from django.db import transaction

    from queve_service import web

    service = web.Service("hello")
    with transaction.atomic():
        service.emit("greeting.saved", "0000000001", {"greeting": 1})
    assert double.events == []                                  # inside the transaction of the test: not committed
    ctx = ctx_of(conn)
    assert service.confirm_deletion("0000000001", "e1") is True and double.deletions == [
        {"project": "0000000001", "event": "e1"}]
    service.audit(ctx, "greeting.created", "greeting:1", name="Ada")
    assert double.audits == [{"subject": "standalone", "action": "greeting.created", "target": "greeting:1",
                              "details": {"name": "Ada"}, "context": {"via": "context", "client": "hello"},
                              "project": "0000000001"}]


@pytest.mark.django_db
def test_a_service_emits_its_event_once_committed(routes, double, django_capture_on_commit_callbacks):
    from queve_service import web

    with django_capture_on_commit_callbacks(execute=True):
        web.Service("hello").emit("greeting.saved", "0000000001", {"greeting": 1})
    assert [(e["type"], e["data"]) for e in double.events] == [("greeting.saved", {"greeting": 1})]


@pytest.mark.django_db(transaction=True)
def test_the_event_goes_after_the_commit_without_the_request_waiting_for_queve(routes, double, monkeypatch):
    """After the commit, the event goes in the background: the request of the person does not wait for queve (nor for
    the lock of the outbox, while another sends). It is in the table until queve takes it (outbox.BACKGROUND; in the
    tests, the event goes at once, as the others here assume)."""
    import threading
    import time as clock

    from django.db import transaction

    from queve_service import outbox, web

    monkeypatch.setattr(outbox, "BACKGROUND", True)
    internal, slow, arrived = double._internal, threading.Event(), threading.Event()

    def waiting(request, op):
        if op == "events":
            slow.wait(10)
            answer = internal(request, op)
            arrived.set()
            return answer
        return internal(request, op)

    monkeypatch.setattr(double, "_internal", waiting)
    service = web.Service("hello")
    started = clock.monotonic()
    with transaction.atomic():
        sent = service.emit("greeting.saved", "0000000001", {"greeting": 1})
    assert clock.monotonic() - started < 5 and not arrived.is_set()          # committed: the request goes on
    assert [e.id for e in service.outbox.pending()] == [sent]
    slow.set()
    assert arrived.wait(10) and [e["id"] for e in double.events] == [sent]
    with service.outbox._lock:          # its flush, done (not polling the table meanwhile: SQLite locks it)
        pass
    assert service.outbox.pending() == []


# A process that emits and ends at once, while the thread of its outbox is sending (tests/test_sdk.py runs it).
EXITING = """
import os, sys, threading, time
import django
django.setup()
from django.core.management import call_command
from django.db import connections
from queve_service import outbox
from queve_service.state.models import PendingEvent

call_command("migrate", "queve_sdk", verbosity=0)
started, marks = threading.Event(), sys.argv[1]

class Queve:
    service = "hello"

    def emit(self, type, project, data, id):
        started.set()
        time.sleep(1)                                     # queve answering, while the process ends
        PendingEvent.objects.exists()                     # and the database, after
        open(marks, "a").write("taken " + id + "\\n")

box = outbox.Outbox(Queve())
box.save(outbox.Pending("e1", "greeting.saved", None, {}))
box.soon()
assert started.wait(10)
"""


def test_a_process_that_ends_while_its_outbox_sends_waits_for_it_and_loses_nothing(tmp_path):
    """The thread of the outbox may be sending (asking queve, querying the table) when the process ends: it was a daemon
    thread, cut in the middle of a query, and the process aborted («Fatal Python error ... at interpreter shutdown»;
    seen in tests/test_services_host.py, under load). As it ends, the process stops the threads of the outbox and waits
    for the pass in course, with a limit (outbox.stop): what is sent is deleted from the table, and what is not stays
    there for the next pass."""
    import os
    import sqlite3
    import subprocess
    import sys

    marks, db = tmp_path / "marks", tmp_path / "service.sqlite3"
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "queve_service.standalone.settings", "STANDALONE_DB": str(db),
           "QUEVE_SERVICE": "", "QUEVE_OUTBOX_SECONDS": "0", "STANDALONE_FILES": str(tmp_path)}
    out = subprocess.run([sys.executable, "-c", EXITING, str(marks)], env=env, capture_output=True, text=True,
                         timeout=60)
    assert out.returncode == 0, out.stderr[-3000:]
    assert marks.exists() and marks.read_text() == "taken e1\n"
    with sqlite3.connect(db) as found:
        assert found.execute("select count(*) from queve_sdk_pendingevent").fetchone() == (0,)


@pytest.mark.django_db(transaction=True)
def test_each_pass_of_the_outbox_in_the_background_closes_its_connections(routes, double, monkeypatch):
    """A pass of the outbox in a thread of its own (the waits after a failure, _later; the task of each minute,
    pending/apps.py; the thread of the outbox) opens its own connection to the database: closed when it ends, not left
    open until the database closes it."""
    import threading

    from django.db import connections

    from queve_service import outbox, web

    monkeypatch.setattr(outbox, "WAITS", (0,))
    internal, sending, closed, calls = double._internal, [], [], []
    close_all = connections.close_all

    def closing():
        closed.append(threading.current_thread())             # (SQLite in memory never closes: who asked it to)
        close_all()

    def failing_once(request, op):
        if op == "events":
            calls.append(1)
            if len(calls) == 1:
                raise httpx.ConnectError("down")
            sending.append(threading.current_thread())
        return internal(request, op)

    monkeypatch.setattr(connections, "close_all", closing)
    monkeypatch.setattr(double, "_internal", failing_once)
    service = web.Service("hello")
    service.outbox.save(outbox.Pending("e1", "greeting.saved", "0000000001", {"greeting": 1}))
    assert service.outbox.flush() == 0                         # queve down: again in the background (_later)
    service.outbox._timer.join(10)
    assert sending and sending[0] is not threading.current_thread() and sending[0] in closed
    assert service.outbox.pending() == []


@pytest.mark.django_db(transaction=True)
def test_a_pass_of_the_outbox_that_fails_stays_in_its_thread(routes, double, monkeypatch, caplog):
    """A pass in the background that fails (the database does not answer, its table is not there) is said in the log by
    its thread, which goes on: the error went out of the thread, which ended, and Python wrote it after the thread was
    no longer waited for, while the process ended («Fatal Python error: _enter_buffered_busy ... at interpreter
    shutdown, possibly due to daemon threads», tests/test_services_host.py)."""
    import threading

    from queve_service import outbox, web

    monkeypatch.setattr(outbox, "BACKGROUND", True)
    escaped, pending, sent = [], outbox.Outbox.pending, threading.Event()
    monkeypatch.setattr(threading, "excepthook", lambda args: escaped.append(args.exc_value))
    service = web.Service("hello")
    failing = [True]

    def reading(self):
        if failing[0]:
            failing[0] = False
            raise RuntimeError("no such table")
        found = pending(self)
        if not found:
            sent.set()
        return found

    monkeypatch.setattr(outbox.Outbox, "pending", reading)
    service.outbox.soon()
    worker = service.outbox._worker
    for _ in range(100):
        if "no such table" in caplog.text:
            break
        threading.Event().wait(0.05)
    assert "no such table" in caplog.text
    service.outbox.soon()
    assert sent.wait(10) and service.outbox._worker is worker and escaped == []


@pytest.mark.django_db(transaction=True)
def test_the_outbox_tries_again_while_queve_does_not_take_the_event(routes, double, monkeypatch):
    """A failed attempt in the background (_later) plans the next one, with its growing wait: the timer that failed is
    still running when it plans it, and was taken for one already planned, so the event waited for the task of each
    minute."""
    import threading

    from queve_service import outbox, web

    monkeypatch.setattr(outbox, "WAITS", (0,))
    internal, calls, done = double._internal, [], threading.Event()

    def failing_twice(request, op):
        if op == "events":
            calls.append(1)
            if len(calls) <= 2:
                raise httpx.ConnectError("down")
            answer = internal(request, op)
            done.set()
            return answer
        return internal(request, op)

    monkeypatch.setattr(double, "_internal", failing_twice)
    service = web.Service("hello")
    service.outbox.save(outbox.Pending("e1", "greeting.saved", "0000000001", {"greeting": 1}))
    assert service.outbox.flush() == 0
    assert done.wait(10) and len(calls) == 3
    service.outbox._timer.join(10)
    assert service.outbox.pending() == []


def test_a_route_of_the_sdk_never_sees_the_session_whoever_serves_it(settings, conn):
    """Without [[route]] in the proxy (a route that the portal serves, as that of «Saludos»), the session does not reach
    the view either: service.route takes the cookies out of the request before anything reads them."""
    from django.http import JsonResponse
    from django.test import Client
    from django.urls import clear_url_caches, path

    from queve_service import web

    service = web.Service("hello")

    @service.route(GET=MEMBER)
    def view(request, ctx, ref):
        user = getattr(request, "user", None)
        if hasattr(request, "session"):
            request.session["seen"] = True                  # a session of its own would be written back
        return JsonResponse({"cookies": dict(request.COOKIES), "header": request.META.get("HTTP_COOKIE", ""),
                             "user": bool(user and user.is_authenticated)})

    urls = types.ModuleType("sdk_cookie_urls")
    urls.urlpatterns = [path("api/queve/v1/projects/<str:ref>/hello", view)]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    web.use("hello", conn)
    try:
        client = Client()
        client.cookies["sessionid"] = "a-session"
        client.cookies["queve_ui"] = "dev"
        got = client.get("/api/queve/v1/projects/0000000001/hello", HTTP_AUTHORIZATION="Bearer tok")
        assert got.status_code == 200, got.content
        assert got.json() == {"cookies": {}, "header": "", "user": False}
        assert "sessionid" not in got.cookies                    # nor a session written back
    finally:
        web.use("hello", None)
        clear_url_caches()


@pytest.mark.django_db
def test_an_event_that_queve_does_not_take_after_the_commit_is_not_lost_nor_a_500(routes, double, monkeypatch,
                                                                                   django_capture_on_commit_callbacks,
                                                                                   caplog):
    """The change is done: the person does not see an error, and the event waits in the table of the outbox of the
    service (written in the transaction of the change: the decisions of 12/12/2026, docs/design/software-architecture.md, 2.12),
    which the SDK sends again with the same id (queve takes it once) until queve takes it, also from another process
    (when it starts, and from time to time: outbox.flush_all). What was rolled back was never written."""
    from django.db import transaction

    from queve_service import outbox, web
    from queve_service.state.models import PendingEvent

    internal, down = double._internal, {"events": 2}

    def flaky(request, route):
        if route == "events" and down["events"]:
            down["events"] -= 1
            return httpx.Response(503, json={"error": {"message": "Ahora no.", "type": "service_unavailable",
                                                       "code": "unavailable"}})
        return internal(request, route)

    monkeypatch.setattr(double, "_internal", flaky)
    monkeypatch.setattr(outbox.Outbox, "_later", lambda self: None)              # no timer in the tests
    service = web.Service("hello")
    with django_capture_on_commit_callbacks(execute=True):
        with transaction.atomic():
            sent = service.emit("greeting.saved", "0000000001", {"greeting": 1})  # it does not raise
            assert PendingEvent.objects.filter(event_id=sent).exists()           # in the transaction of the change
    assert double.events == [] and [e.id for e in service.outbox.pending()] == [sent]
    assert "greeting.saved" in caplog.text
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(RuntimeError):
        with transaction.atomic():
            service.emit("greeting.saved", "0000000001", {"greeting": 2})
            raise RuntimeError("the change does not happen")
    assert [e.id for e in service.outbox.pending()] == [sent]                     # never told
    assert service.outbox.flush() == 0                                            # still down: it keeps it
    another = outbox.Outbox(service.connection)                                  # another process, as it starts
    assert outbox.flush_all() == 1 and another.pending() == [] and not PendingEvent.objects.exists()
    assert [e["id"] for e in double.events] == [sent]
    # One that queve refuses (not declared): a mistake of the service, not retried, and said in the log.
    with django_capture_on_commit_callbacks(execute=True):
        service.emit("greeting.unknown", "0000000001", {})
    assert service.outbox.pending() == [] and "greeting.unknown" in caplog.text


@pytest.mark.django_db
def test_the_outbox_of_every_service_skips_a_database_that_the_process_does_not_have(caplog):
    """The services host has no database of the Governance: its «default» is empty (config/settings_services.py), and
    a query to it raises ImproperlyConfigured. The task of each minute (outbox.flush_all) looked there too, and wrote
    every minute «the outbox could not be sent»: a database without an engine is not one of the process."""
    from django.db import connections

    from queve_service import outbox

    connections.settings["nothing"] = connections.configure_settings({"default": {}, "nothing": {}})["nothing"]
    try:
        assert outbox.flush_all() == 0
    finally:
        del connections.settings["nothing"]
        if hasattr(connections._connections, "nothing"):
            delattr(connections._connections, "nothing")


# -- The API between services (peers.py) ----------------------------------------------------------------------------

PEER_MANIFEST = {**MANIFEST, "service": [{**MANIFEST["service"][0], "uses": ["chat", "service:other"]}]}


def test_the_api_of_another_service_as_the_process_and_on_behalf_of_the_person():
    """service.peer(name): the API of another service, as the process or with ctx on behalf of its person (their
    delegated token), always with the credential of the process and its name; only one that its manifest says that it
    uses. Alone, the double answers what the test programs (queve.peer) and keeps each call."""
    from queve_service.model_double import Unexpected
    from queve_service.peers import Peer

    double = Double("hello", manifest=PEER_MANIFEST, token="tok", key="sk-key", credential="cred",
                    events_key="events")
    conn = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=PEER_MANIFEST,
                       events_key="events", platform_key=double.platform_key)
    double.peer("other", "GET", "plugins", lambda call: {"person": call["person"], "projects": call["params"]["project"]})
    other = Peer(conn, "other")
    assert other.get("plugins", params={"project": ["a", "b"]}) == {"person": "", "projects": ["a", "b"]}
    assert other.get("plugins", ctx=ctx_of(conn), params={"project": "a"}) == {"person": "standalone",
                                                                               "projects": ["a"]}
    assert [c["caller"] for c in double.peer_calls] == ["hello", "hello"]
    double.peer("other", "POST", "projects/a/key", {"error": {"message": "No.", "type": "permission_error",
                                                              "code": "forbidden"}}, status=403)
    with pytest.raises(Refused) as refused:
        other.post("projects/a/key")
    assert refused.value.status == 403 and refused.value.code == "forbidden"
    double.peer("other", "GET", "down", {}, status=500)
    with pytest.raises(Unavailable):
        other.get("down")
    with pytest.raises(Unexpected, match="queve.peer"):
        other.get("nothing")
    with pytest.raises(ValueError, match="service:third"):
        Peer(conn, "third").get("plugins")


@pytest.mark.django_db
def test_a_route_of_the_api_for_the_other_services_in_this_process(settings, conn, double, monkeypatch):
    """service.peer_route: only with the credential of the process and a caller that it accepts; on behalf of the
    person of the delegated token that the caller sent, their context, asked to queve as for their own request. In the
    same process (the services host), the call goes to its view without the network."""
    from django.urls import clear_url_caches

    from queve_service import peers, web

    service = web.Service("hello")

    @service.peer_route("projects/<str:project>/greetings", methods=("GET", "POST"), callers=("other",))
    def greetings(request, call, project):
        if call.on_behalf:
            ctx = call.context(project)
            return {"caller": call.caller, "person": ctx.person.subject, "role": ctx.role}
        return {"caller": call.caller, "person": None, "n": int(request.GET.get("n", "0"))}

    urls = types.ModuleType("sdk_peer_urls")
    urls.urlpatterns = service.peer_urls()
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    web.use("hello", conn)
    monkeypatch.setattr(peers, "installed_here", lambda name: name == "hello")
    monkeypatch.setattr(peers, "in_process", lambda connection: True)      # as in the services host, without the double
    caller = Connection(INTERNAL, OPENAI, "cred", "other", transport=double.transport,
                        manifest={"service": [{"id": "other", "uses": ["service:hello"]}]})
    try:
        hello = peers.Peer(caller, "hello")
        sent = len(double.requests)
        assert hello.get("projects/0000000001/greetings", params={"n": 2}) == {"caller": "other", "person": None,
                                                                               "n": 2}
        assert len(double.requests) == sent                     # in the process: nothing went to the network
        ctx = ctx_of(conn)
        assert hello.get("projects/0000000001/greetings", ctx=ctx) == {"caller": "other", "person": "standalone",
                                                                       "role": "owner"}
        # Another caller, another credential, or a method that it does not take.
        stranger = Connection(INTERNAL, OPENAI, "cred", "third", transport=double.transport,
                              manifest={"service": [{"id": "third", "uses": ["service:hello"]}]})
        with pytest.raises(Refused) as refused:
            peers.Peer(stranger, "hello").get("projects/0000000001/greetings")
        assert refused.value.status == 403 and refused.value.code == "caller_not_allowed"
        forged = Connection(INTERNAL, OPENAI, "otra", "other", transport=double.transport,
                            manifest={"service": [{"id": "other", "uses": ["service:hello"]}]})
        with pytest.raises(Refused) as refused:
            peers.Peer(forged, "hello").get("projects/0000000001/greetings")
        assert refused.value.status == 403
        with pytest.raises(Refused) as refused:
            hello.request("DELETE", "projects/0000000001/greetings")
        assert refused.value.status == 405
        # What came through the proxy: nobody of queve asked it, though it carries the credential.
        from django.test import Client

        asked = {"HTTP_X_QUEVE_SERVICE_TOKEN": "cred", "HTTP_X_QUEVE_SERVICE": "other"}
        route = peers.address("hello", "projects/0000000001/greetings")
        assert Client().get(route, **asked).status_code == 200
        assert Client().get(route, HTTP_X_FORWARDED_FOR="10.0.0.9", **asked).status_code == 403
    finally:
        web.use("hello", None)
        clear_url_caches()


def test_a_service_without_the_outbox_does_not_start(settings):
    """The tables of the SDK (queve_service.state) are in every process of a service: one with its own Django
    that does not install it fails as it starts, with what to do (before, emit gave a 500)."""
    from django.core import checks
    from django.core.exceptions import ImproperlyConfigured

    from queve_service import web

    assert not [e for e in checks.run_checks() if e.id == "queve_service.E001"]
    settings.INSTALLED_APPS = [a for a in settings.INSTALLED_APPS if a != web.STATE_APP]
    with pytest.raises(ImproperlyConfigured, match="queve_service.state"):
        web.Service("nooutbox")
    with pytest.raises(ImproperlyConfigured, match="INSTALLED_APPS"):
        web.connection("nooutbox")
    assert [e.id for e in checks.run_checks() if e.id.startswith("queve_service")] == ["queve_service.E001"]


def test_against_a_real_queve_with_the_key_of_a_member(double):
    """The mode «against queve»: the internal API, the double; the public API and the models, a real queve (here,
    another double that only takes the key of the member) with the key, never the delegated token nor the process."""
    import httpx

    real = []

    def conn(request):
        real.append((request.url.host, request.url.path, request.headers.get("Authorization"),
                     request.headers.get("X-Queve-Service-Token")))
        return httpx.Response(200, json={"id": "0000000001", "effective": {"services": ["hello"]}})

    connection = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, events_key="events",
                            queve="https://queve.example.org", key="sk-member")
    connection._real = httpx.Client(transport=httpx.MockTransport(conn))
    ctx = ctx_of(connection)
    assert ctx.project.id == "0000000001"                      # the context: the double
    ctx.api.project("0000000001")
    assert real == [("queve.example.org", "/api/queve/v1/projects/0000000001", "Bearer sk-member", None)]
    # As the process (its credential, which queve never gives outside its network): refused here, saying why,
    # without asking queve (which would answer a 403 without saying it).
    with pytest.raises(Refused) as refused:
        connection.api().members("0000000001")
    assert refused.value.status == 403 and refused.value.code == "process_not_against"
    assert "contra queve" in refused.value.message and "/projects/0000000001/members" in refused.value.message
    with pytest.raises(Refused):
        ctx.api.jobs.create("greetings", parts=[{"kind": "batch.run", "resource": "llm-chat", "input": "x"}])
    assert len(real) == 1


def test_the_double_reserves_as_queve_also_held_split_and_now(conn, double):
    """What queve reserves (jobs/queue/costs.py): the parts when it is ordered, those of its start when it was held, the
    division only (the parts that come from it, later), and asked «now», at the interactive price."""
    jobs = ctx_of(conn).api.jobs
    part = {"kind": "batch.run", "resource": "llm-chat", "input": "x\n", "units": 2000}
    held = jobs.create("greetings", hold=True)
    assert held["estimated_cost"] == "0.00"
    assert jobs.start(held["id"], parts=[part])["estimated_cost"] == "0.10"
    # The division on the CPU: 30 seconds while its kind has no history, at 0,05 per minute, the half deferred.
    split = jobs.create("greetings", split={"kind": "greetings.split", "resource": "cpu", "input": "x"})
    assert split["estimated_cost"] == "0.01" and double.reservation([{"resource": "cpu"}]) == pytest.approx(0.0125)
    assert jobs.create("greetings", parts=[part], now=True)["estimated_cost"] == "0.20"


def test_a_job_that_splits_reserves_its_estimate_in_the_double_as_in_queve(conn, double):
    """`estimate` (all the parts of the job, also those of its division, without their input): it reserves the larger
    of its first parts and those, which decides whether it fits in the quota; what its division adds uses that margin
    first (jobs/queue/costs.py, estimated and from_margin)."""
    jobs = ctx_of(conn).api.jobs
    split = {"kind": "greetings.split", "resource": "cpu", "input": "x", "units": 0}
    piece = {"kind": "batch.run", "resource": "llm-chat", "units": 2000}                  # 0.10 credits
    made = jobs.create("greetings", split=split, estimate=[split, {**piece, "input": b"y"}, piece])
    assert made["estimated_cost"] == "0.21" and made["priority"] == "medium"                 # and 0,0125 of the CPU
    assert double.grow(made["id"], [piece])["estimated_cost"] == "0.21"                     # inside the margin
    assert double.grow(made["id"], [piece, piece])["estimated_cost"] == "0.31"              # beyond it, the rest
    # What decides whether it fits: a division alone always fits; with its estimate, it waits with very low priority.
    double.quota = 0.05
    assert jobs.create("greetings", split=split)["priority"] == "medium"
    assert jobs.create("greetings", split=split, estimate=[piece])["priority"] == "very_low"
    with pytest.raises(Refused) as refused:
        jobs.create("greetings", split=split, estimate=[piece], allow_very_low=False)
    assert refused.value.code == "quota_exceeded"
    # A held job reserves it when it is ordered; its start uses it.
    double.quota = None
    held = jobs.create("greetings", hold=True, estimate=[piece])
    assert held["estimated_cost"] == "0.10"
    assert jobs.start(held["id"], parts=[{**piece, "units": 1000}])["estimated_cost"] == "0.10"


def test_the_model_by_default_is_what_queve_says_never_the_last_context_nor_the_double(conn, double):
    """With a context, the one of its answer; without one (a hook, a periodic task), queve says it (GET
    /internal/v1/default-models), whatever context the process resolved before; a use that queve does not know, an error."""
    double.uses = {"chat": "llm-small", "embedding": "embed-small"}
    assert conn.api().models.default("chat") == "llm-small"
    assert ("GET", "/internal/v1/default-models") in double.requests
    ctx = ctx_of(conn)
    assert ctx.models.default("chat") == "llm-small"
    double.uses = {"chat": "llm-reasoning"}
    other = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, events_key="events")
    assert other.api().models.default("chat") == "llm-reasoning"          # its own answer, not another's context
    with pytest.raises(QueveError) as unknown:
        other.api().models.default("teleportation")
    assert unknown.value.code == "unknown_use"


def test_the_fields_that_ask_a_model_not_to_reason_are_what_queve_says(conn, double):
    """Of each model that reasons, how it is asked not to and for which types of request (GET
    /internal/v1/default-models, kept a while: the catalog of compute; docs/design/notebooks.md, 8.4): the double, as
    that of cpu (llm-chat, Qwen)."""
    models = conn.api().models
    off = {"chat_template_kwargs": {"enable_thinking": False}}
    assert models.without_reasoning("notebook-materials", "llm-chat") == off
    assert models.without_reasoning("notebook-materials", "llm-agent") == off
    # A type of request that reasons there, or a model that is not in the list: nothing.
    assert models.without_reasoning("notebook-chat", "llm-chat") == {}
    assert models.without_reasoning("expert-answer", "llm-chat") == {}
    assert models.without_reasoning("notebook-materials", "llm-small") == {}
    # A test changes it, as the catalog of a deployment would.
    double.reasoning = {"llm-reasoning": {"disable": {"reasoning_effort": "low"}, "without": ["notebook-chat"]}}
    other = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, events_key="events")
    assert other.api().models.without_reasoning("notebook-chat", "llm-reasoning") == {"reasoning_effort": "low"}
    # By default, the model of the chat.
    assert other.api().models.without_reasoning("notebook-chat") == {}
    # A request with the fields, as the materials send them.
    assert models.chat([{"role": "user", "content": "Hola"}], model="llm-chat",
                       **models.without_reasoning("notebook-materials", "llm-chat"))


def test_the_delegated_token_is_asked_only_when_the_api_or_the_models_are_used(conn, double):
    """A route reads its own data with the context alone: no token signed; the first ctx.api, the context again with
    its delegated token, once."""
    ctx = conn.context(method="GET", path="/x", headers={"authorization": "Bearer tok"}, project="0000000001")
    assert ctx.token == "" and ctx.role == "owner" and ctx.seen_as is None
    assert len(double.requests) == 1
    ctx.api.project("0000000001")
    ctx.models.chat([{"role": "user", "content": "Hola"}])
    assert ctx.token and [p for _, p in double.requests].count("/internal/v1/context") == 2


def test_only_a_person_and_what_its_project_offers(conn, double):
    ctx = ctx_of(conn)
    ctx.person_only()
    assert ctx.offered and ctx.offer_refusal == ""
    nobody = conn.context(method="GET", path="/x", project="0000000001")
    with pytest.raises(Refused) as refused:
        nobody.person_only()
    assert refused.value.code == "person_only"


def test_units_by_concept_are_reserved_each_at_its_price_by_the_double(conn, double):
    jobs = ctx_of(conn).api.jobs
    by_concept = {"kind": "batch.run", "resource": "llm-chat", "input": "x\n",
                  "units": {"input_tokens": 1000, "output_tokens": 1000}}
    assert jobs.create("greetings", parts=[by_concept])["estimated_cost"] == "0.10"
    assert double.reservation([by_concept]) == pytest.approx(0.10)


def test_the_receiver_says_a_type_of_job_that_the_manifest_declares_and_the_code_does_not_register():
    receiver = hooks.Receiver("hello")
    manifest = {"job_type": [{"name": "greetings", "hooks": True}, {"name": "plain"}]}
    assert receiver.problems(manifest) == ["job type greetings: declared, not registered"]
    receiver.job_type("greetings", hooks.JobType)
    assert receiver.problems(manifest) == []


def test_what_a_service_does_of_its_own_is_paid_by_the_platform_or_by_who_asks(conn, double):
    """Service.models_for: the search of a question, with the key of the platform; without one, on behalf of the person."""
    from queve_service import web

    service, ctx = web.Service("hello"), ctx_of(conn)
    web.use("hello", conn)
    try:
        service.models_for(ctx).chat([{"role": "user", "content": "Hola"}])
        assert double.model_auth[-1] == double.platform_key
        conn.platform_key = ""
        service.models_for(ctx).chat([{"role": "user", "content": "Hola"}])
        assert double.model_auth[-1] == ctx.token
    finally:
        web.use("hello", None)


def test_what_its_project_offers_is_by_the_channel_of_the_request(conn, double):
    """A request with a key of API (via "key") asks whether the project offers the service by API, not by the web."""
    from dataclasses import replace

    ctx = ctx_of(conn)
    effective = replace(ctx.project.effective, api=(), refusals={"hello": "Por API, no."})
    by_key = replace(ctx, via="key", project=replace(ctx.project, effective=effective))
    assert by_key.project.offers("hello") and not by_key.offered and by_key.offer_refusal == "Por API, no."
    assert replace(by_key, via="context").offered


def test_without_a_person_the_models_are_those_of_the_platform(conn, double):
    """A hook or a periodic task has no person: its models are those of the platform, with the key of the service in
    the gateway (never an empty Bearer), and a use that queve does not know is a mistake of configuration (500), not a
    refusal for a person (400)."""
    assert conn.api().models.chat([{"role": "user", "content": "Hola"}])
    assert double.model_auth[-1] == double.platform_key
    with pytest.raises(QueveError) as unknown:
        conn.api().models.default("teleportation")
    assert (unknown.value.status, unknown.value.code) == (500, "unknown_use")
    ctx = ctx_of(conn)
    ctx.models.chat([{"role": "user", "content": "Hola"}])
    assert double.model_auth[-1] == ctx.token
    with pytest.raises(QueveError) as for_person:
        ctx.models.default("teleportation")
    assert for_person.value.status == 400


def test_the_features_on_a_platform_that_is_not_queve():
    """features.of: the variable or the default of each one, what it needs of the others and of the platform."""
    from queve_service import features

    def feature(name, default=True, **more):
        return {"name": name, "variable": f"FEATURE_{name.upper()}", "default": default, **more}

    manifests = [{"feature": [feature("papers", needs="jobs"), feature("open", needs="papers", capability="anonymous-access@1"),
                              feature("figures", False, needs="papers")]}, {}, {"feature": [feature("notes"), feature("odd", needs="elsewhere")]}]
    assert features.of(manifests, {}, lambda name: True) == {"jobs", "papers", "open", "notes"}
    assert features.of(manifests, {}, lambda name: name == "jobs@1") == {"jobs", "papers", "notes"}
    assert features.of(manifests, {}, lambda name: False) == {"notes"}
    assert features.of(manifests, {"FEATURE_FIGURES": "on", "FEATURE_NOTES": "false", "FEATURE_OPEN": ""}, lambda name: True) == {
        "jobs", "papers", "open", "figures"}


def test_the_features_of_the_deployment_as_queve_says_or_as_the_environment(monkeypatch):
    """features.py: alone, FEATURE_<NAME> (on without it); with the answer of queve (use), that one."""
    from queve_service import features

    monkeypatch.delenv("FEATURE_SKILLS", raising=False)
    assert features.enabled("skills")
    monkeypatch.setenv("FEATURE_SKILLS", "false")
    assert not features.enabled("skills")
    with pytest.raises(QueveError) as off:
        features.require("skills")
    assert (off.value.status, off.value.code) == (404, "feature_disabled")
    features.use(lambda name: name == "skills")
    try:
        assert features.enabled("skills") and not features.enabled("other")
    finally:
        features.use(None)


def test_a_form_of_django_described_and_its_errors_by_field():
    """forms.py: what an interface paints of a form."""
    from django import forms

    from queve_service.forms import errors_json, form_schema, form_text

    class Form(forms.Form):
        name = forms.CharField(label="Nombre", max_length=10)
        key = forms.CharField(required=False, widget=forms.PasswordInput)
        only = forms.BooleanField(required=False)

    form = Form({"name": "x" * 11, "key": "secreta", "only": form_text(True)})
    described = {f["name"]: f for f in form_schema(form)}
    assert described["name"]["maxLength"] == 10 and described["key"]["value"] == ""
    assert described["only"] == {**described["only"], "type": "checkbox", "value": True}
    assert not form.is_valid() and list(errors_json(form)) == ["name"]
    assert form_text(None) == "" and form_text(False) == "" and form_text(3) == "3"


def test_what_the_service_has_done_is_an_immediate_job_charged_by_queve(conn, double):
    """An immediate type (pattern = "immediate"): the service says what it did, measured (its params), and queve keeps
    it completed and charges it now, at the interactive price, by the paths of its [[job_type.cost]]."""
    jobs = ctx_of(conn).api.jobs
    done = jobs.immediate("greeting", params={"characters": 2000}, title="Saludo a Ada")
    assert (done["type"], done["status"], done["title"], done["subject"]) == ("greeting", "completed",
                                                                              "Saludo a Ada", "standalone")
    assert done["cost"] == "0.02" and done["params"] == {"characters": 2000}       # 2.000 characters at 0,01 / 1.000
    assert double.requests[-1] == ("POST", "/api/queve/v1/jobs")
    # Only with the credential of its process, and only what it did: never a cost.
    with pytest.raises(Refused) as refused:
        jobs.api.request("POST", "/jobs", json={"type": "greeting", "immediate": True, "params": {}})
    assert refused.value.status == 403
    with pytest.raises(Refused) as refused:
        jobs.api.request("POST", "/jobs", json={"type": "greeting", "immediate": True, "cost": "1"}, process=True)
    assert refused.value.code == "invalid_body"



@pytest.mark.parametrize("characters, status, code", [(200001, 400, "implausible_quantity"),
                                                     (-1, 400, "implausible_quantity"),
                                                     (150000, 429, "job_cost_cap")],
                         ids=["over-its-limit", "negative", "over-its-cap"])
def test_the_double_believes_what_the_service_measured_only_up_to_its_limit(conn, double, characters, status, code):
    """As queve (jobs/services/service_types.py; docs/design/custom-services.md, 2.12): beyond the limit of its rule, a negative
    quantity or over the cap of its type (1 credit here: 150.000 characters at 0,01 / 1.000 are 1,5), refused, and
    nothing kept."""
    jobs = ctx_of(conn).api.jobs
    with pytest.raises(Refused) as refused:
        jobs.immediate("greeting", params={"characters": characters})
    assert (refused.value.status, refused.value.code) == (status, code)
    assert not double.jobs


def test_its_own_files_sealed_in_the_process_under_the_prefix_of_their_project(conn, double, tmp_path):
    """A bucket of the service (files.py), each file under its project, sealed with the key of the data of its owner:
    what is kept is not readable without it, and deleting the project deletes them."""
    from queve_common.objects import FolderStore

    from queve_service import files

    conn.objects = FolderStore(tmp_path)
    own = conn.files
    assert own.name == "service-hello" and files.bucket_name("my_svc") == "service-my-svc"
    assert own.save("0000000001", "uploads/a.jsonl", b'{"a": 1}\n' * 10000, subject="standalone") == 90000
    assert own.read("0000000001", "uploads/a.jsonl") == b'{"a": 1}\n' * 10000
    with own.open("0000000001", "uploads/a.jsonl", 9, 17) as f:
        assert f.read() == b'{"a": 1}\n'
    assert own.size("0000000001", "uploads/a.jsonl") == 90000 and not own.exists("0000000001", "x")
    stored = (tmp_path / "service-hello" / "projects" / "0000000001" / "uploads" / "a.jsonl").read_bytes()
    assert stored.startswith(b"QVO1") and b'{"a": 1}' not in stored
    assert own.total("0000000001") == len(stored)
    with pytest.raises(files.NotFound):
        own.read("0000000001", "uploads/b.jsonl")
    with pytest.raises(ValueError):
        own.save("0000000001", "../other/a", b"x")
    # Its key destroyed (the project deleted in queve): it cannot be read, as if it were not there.
    conn.keys.clear()
    double.destroy("0000000001")
    with pytest.raises(files.NotFound):
        own.read("0000000001", "uploads/a.jsonl")
    assert own.delete_project("0000000001") == 1 and own.total("0000000001") == 0


def test_a_setting_of_the_manifest_with_its_default_or_its_value(monkeypatch):
    from queve_service import settings

    manifest = {**MANIFEST, "setting": [{"name": "HELLO_GREETING", "default": "Hola", "description": "x"},
                                        {"name": "HELLO_KEY", "secret": True, "description": "x"}]}
    assert settings.value(manifest, "HELLO_GREETING", {}) == "Hola"
    assert settings.value(manifest, "HELLO_GREETING", {"HELLO_GREETING": "Buenas"}) == "Buenas"
    assert settings.value(manifest, "HELLO_GREETING", {"HELLO_GREETING": ""}) == "Hola"
    assert settings.value(manifest, "HELLO_KEY", {}) == "" and settings.value(manifest, "HELLO_KEY", {"HELLO_KEY": "k"}) == "k"
    with pytest.raises(ValueError, match=r'add \[\[setting\]\] name = "HELLO_OTHER"'):
        settings.value(manifest, "HELLO_OTHER", {})


def test_the_double_turns_a_feature_off_in_a_test(queve):
    from queve_service import features

    assert features.enabled("hello_extra")
    queve.feature("hello_extra", False)
    assert not features.enabled("hello_extra")
    with pytest.raises(QueveError) as refused:
        features.require("hello_extra")
    assert refused.value.status == 404 and refused.value.code == "feature_disabled"


def test_the_double_runs_a_job_through_the_receiver_of_its_service(conn, double):
    """queve.run without a receiver: that of the service of the double, which answers with the connection of the double
    (that of the fixture queve, its credential), as when queve calls it by HTTP (web.hook_urls), also before any call
    back of the test."""
    from queve_service import web

    receiver = web.receiver("hello")
    receiver.connection, double.connection = None, conn
    receiver.job_type("greetings", Chapters)
    try:
        made = ctx_of(conn).api.jobs.create("greetings", split={"kind": "chapters.split", "resource": "cpu",
                                                                 "input": "x"})
        job = double.run(made["id"], ["uno", "hecho", "todo"])
        assert job["status"] == "completed" and double.files[made["id"]]["result/all.txt"] == b"todo"
    finally:
        receiver.job_types.pop("greetings", None)


# -- An own page (own-pages@1) ----------------------------------------------------------------------------------------

@pytest.mark.django_db
def test_an_own_page_says_its_service_only_where_the_tokens_are_of_one(settings):
    from queve_service import pages

    page = pages.Page(element="queve-x", script="/x.js", title="X")
    assert b"data-token-service" not in pages.render(page, "0000000001", "x").content
    settings.CONTEXT_TOKEN_OF_SERVICE = True
    assert b'data-token-service="x"' in pages.render(page, "0000000001", "x").content


def test_an_own_page_knows_what_the_platform_has_only_where_it_is_not_queve(monkeypatch):
    from queve_service import pages

    page = pages.Page(title="T", element="queve-x", script="x.js")
    assert b"data-capabilities" not in pages.render(page, "0000000001", "x").content
    monkeypatch.setattr(pages, "_platform", None)
    pages.on_a_platform_with({"jobs@1", "files@1"})
    assert b"data-capabilities=\"[&quot;files@1&quot;, &quot;jobs@1&quot;]\"" in pages.render(page, "0000000001", "x").content


def test_an_own_page_is_the_same_for_everybody_and_asks_queve_nothing(client, settings, conn, double):
    """pages.py: the page of an address of the service carries its component, the project of its address and what is
    public; never its session nor anything of who looks at it, and it asks queve nothing (the component asks the API
    with the token of context)."""
    from django.core.exceptions import ImproperlyConfigured
    from django.urls import clear_url_caches, path

    from queve_service import pages, web

    service = web.Service("hello")
    service._manifest = {**MANIFEST, "capabilities": ["own-pages@1"]}
    seen = []

    @service.page()
    def greeting_page(request, ref, name):
        seen.append((dict(request.COOKIES), request.META.get("HTTP_COOKIE")))
        if name == "nadie":
            from django.http import Http404
            raise Http404
        return pages.Page(element="queve-greeting", script="hello/own.js", title=f"Saludo a {name}",
                          attributes={"name": name, "x": '"<b>'}, fallback="<p>Hola, mundo</p>",
                          frame=name == "fuera", headers={"Content-Security-Policy": "frame-ancestors 'self'"})

    urls = types.ModuleType("sdk_page_urls")
    urls.urlpatterns = [path("p/<str:ref>/hello/<str:name>/", greeting_page)]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    web.use("hello", conn)
    try:
        before = len(double.requests)
        anybody = client.get("/p/0000000001/hello/Ada/")
        client.cookies["portal_session"] = "the-session"
        person = client.get("/p/0000000001/hello/Ada/", HTTP_AUTHORIZATION="Bearer tok")
        assert anybody.status_code == person.status_code == 200
        assert anybody.content == person.content and len(double.requests) == before
        assert seen == [({}, None), ({}, None)] and "Set-Cookie" not in person
        html = person.content.decode()
        assert '<div id="queve-own-page" data-element="queve-greeting" data-project="0000000001"' in html
        assert 'data-service="hello"' in html and 'data-api="/api/queve/v1"' in html and "data-frame" not in html
        assert "&quot;name&quot;: &quot;Ada&quot;" in html and "&lt;b&gt;" in html and "<p>Hola, mundo</p>" in html
        assert "<title>Saludo a Ada</title>" in html and 'src="/static/hello/own.js"' in html
        assert person["Cache-Control"] == "no-cache" and person["Content-Security-Policy"] == "frame-ancestors 'self'"
        assert 'data-frame="1"' in client.get("/p/0000000001/hello/fuera/").content.decode()
        assert client.get("/p/0000000001/hello/nadie/").status_code == 404
        assert client.post("/p/0000000001/hello/Ada/").status_code == 405
        service._manifest = MANIFEST
        with pytest.raises(ImproperlyConfigured, match="own-pages@1"):
            client.get("/p/0000000001/hello/Ada/")
    finally:
        web.use("hello", None)
        clear_url_caches()

# -- The federated identities (federated-identity@1) ------------------------------------------------------------------

def test_the_federated_identities_of_a_service():
    """One per project and person, made the first time and kept; None for who may not use the service there now; the
    lists by project, by person and of who left before a moment; and one forgotten."""
    from datetime import datetime, timezone

    from queve_service.identities import Identity

    manifest = {**MANIFEST, "capabilities": ["federated-identity@1"]}
    fake = Double("hello", manifest=manifest, credential="cred")
    conn = Connection(INTERNAL, OPENAI, "cred", "hello", transport=fake.transport, manifest=manifest)
    found = conn.identities.identity(fake.project, fake.person)
    assert isinstance(found, Identity) and (found.project, found.subject) == (fake.project, fake.person)
    assert found.claims["sub"] == found.identity and found.left_at is None
    asked = conn.counts["internal"]
    assert conn.identities.identity(fake.project, fake.person) == found and conn.counts["internal"] == asked
    fake.not_allowed.add("otra")
    assert conn.identities.identity(fake.project, "otra") is None
    assert conn.identities.identity("0000000009", fake.person) is None
    assert conn.identities.list(project=fake.project) == [found]
    assert conn.identities.list(subject=fake.person) == [found] and conn.identities.list(subject="otra") == []
    asked = conn.counts["internal"]
    others = [f"{n:010d}" for n in range(100, 249)]
    many = conn.identities.of_projects([fake.project, *others])
    assert many == {fake.project: [found], **dict.fromkeys(others, [])}
    assert conn.counts["internal"] == asked + 2                  # a request for each hundred
    assert conn.identities.of_projects([]) == {} and conn.counts["internal"] == asked + 2
    now = datetime.now(timezone.utc)
    assert conn.identities.list(left_before=now) == []
    fake.identities[(fake.project, fake.person)]["left_at"] = "2026-01-01T00:00:00+00:00"
    gone = conn.identities.list(left_before=now)
    assert [i.identity for i in gone] == [found.identity] and gone[0].left_at.year == 2026
    conn.identities.delete(found)
    conn.identities.delete(found)                    # twice, nothing more
    assert conn.identities.list() == []
    # Without the capability in its manifest, queve refuses it.
    bare = Connection(INTERNAL, OPENAI, "cred", "hello", transport=Double("hello", manifest=MANIFEST,
                                                                            credential="cred").transport)
    with pytest.raises(Refused) as e:
        bare.identities.identity(fake.project, fake.person)
    assert e.value.code == "capability_not_declared"


def test_the_double_delivers_an_event_signed_as_queve_and_marks_who_leaves():
    """emit: the event of queve to the service, with its JSON signed with the key of the events, the credential of
    the process and its delivery (events/webhooks.py); leave: the federated identity says when its person left, and
    join again clears it, as in queve. A project says its services by API and the models of its chat."""
    manifest = {**MANIFEST, "capabilities": ["federated-identity@1"]}
    double = Double("hello", manifest=manifest, credential="cred", events_key="events")
    conn = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=manifest,
                      events_key="events")
    receiver = hooks.Receiver("hello", conn)
    seen = []
    receiver.event("member.removed")(seen.append)
    status, answer = double.emit("member.removed", data={"subject": "ana"}, receiver=receiver)
    assert (status, answer) == (200, {"ok": True})
    assert (seen[0].type, seen[0].project, seen[0].subject) == ("member.removed", double.project, "ana")
    assert seen[0].id.startswith("evt_qdouble") and seen[0].created_at.endswith("Z")
    # As queve (events/webhooks.py, body): `project` of the envelope is the identifier, and the data of an event of a
    # project repeat it in `slug`; an event that is not of a project has a null `project`.
    assert seen[0].data == {"slug": double.project, "subject": "ana"}
    receiver.event("prices.changed")(seen.append)
    double.emit("prices.changed", "", {"number": 1, "valid_from": "2026-12-01"}, receiver=receiver)
    assert (seen[-1].project, seen[-1].data) == ("", {"number": 1, "valid_from": "2026-12-01"})
    # Another key of the events: not taken.
    double.events_key = "other"
    assert double.emit("member.removed", data={"subject": "ana"}, receiver=receiver)[0] == 403
    # The identity of who leaves, and of who comes back.
    double.join("ana")
    who = conn.identities.identity(double.project, "ana")
    assert who is not None and double.identities[(double.project, "ana")]["left_at"] is None
    double.leave("ana")
    assert double.identities[(double.project, "ana")]["left_at"].endswith("Z")
    double.join("ana")
    assert double.identities[(double.project, "ana")]["left_at"] is None
    # What a project offers by API and the models of its chat.
    double.open_project("0000000002", services=["hello", "chat"], api=["chat"], models=["llm-chat", "llm-reasoning"])
    found = conn.api().project("0000000002")
    assert found.offers("chat", api=True) and found.effective.chat_models == ("llm-chat", "llm-reasoning")
    # What only who manages it sees (its conditions), by the route itself.
    assert conn.api().get("/projects/0000000002")["conditions"]["api"] == ["chat"]


def test_the_process_of_the_double_reaches_only_the_projects_and_people_of_its_service():
    """As queve (projects/process.py, reach and people; portal/tests/test_service_sdk_contract.py): the projects that
    have one of the services of its catalog, by the web or by API, and their members; another one is not found."""
    double = Double("hello", manifest=MANIFEST, credential="cred")
    conn = Connection(INTERNAL, OPENAI, "cred", "hello", transport=double.transport, manifest=MANIFEST)
    double.open_project("0000000002", services=["chat"], api=[])
    double.join("stranger", "0000000002")
    double.open_project("0000000003", services=["chat"], api=["hello"])
    api = conn.api()
    assert sorted(api.projects([double.project, "0000000002", "0000000003"])) == [double.project]
    assert set(api.people([double.person, "stranger"])) == {double.person}
    with pytest.raises(Refused) as refused:
        api.project("0000000002")
    assert refused.value.status == 404
    with pytest.raises(Refused):
        api.members("0000000002")


def test_a_file_of_a_donated_gpu_is_given_to_a_job_by_its_reference_and_nobody_has_it(double, conn):
    """LocalFile (files.py; docs/design/custom-services.md, 2.14): the job is ordered with its reference, and it is not among its files."""
    from queve_service.files import LocalFile

    ref = "runner://gpu-vision/corpus/clase.wav"
    double.local_files.add(ref)
    api, part = ctx_of(conn).api, {"kind": "batch.run", "resource": "cpu", "input_path": "input/source"}
    made = api.jobs.create("greetings", parts=[part], inputs={"input/source": LocalFile(ref)})
    assert "input/source" not in double.files[made["id"]] and ref not in repr(LocalFile(ref))
    with pytest.raises(Refused) as refused:
        api.jobs.create("greetings", parts=[part], inputs={"input/source": LocalFile("runner://gpu-vision/corpus/otra.wav")})
    assert refused.value.status == 404 and refused.value.code == "local_data_not_found"
    with pytest.raises(ValueError):
        LocalFile("runner://gpu-vision/corpus/../secreto")


def test_a_platform_that_gives_no_key_to_the_services_is_not_a_mistake_of_them(monkeypatch, caplog):
    from queve_service.connection import Connection

    for name in ("CHAT_GATEWAY_KEY", "QUEVE_SERVICE_KEYS_SECRET"):
        monkeypatch.delenv(name, raising=False)
    assert Connection("http://x", "http://x", "credential", "chat", platform_key="").api().models.platform
    assert not caplog.records
    assert Connection("http://x", "http://x", "credential", "chat").api().models.platform      # a queve without its key
    assert "without its key" in caplog.text
