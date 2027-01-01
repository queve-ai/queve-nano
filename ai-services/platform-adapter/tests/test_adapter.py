"""The adapter as a service of the SDK sees it, with a connection of the SDK and the double of vLLM behind: by HTTP, as a
service apart, and in this process."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from queve_common import model_doubles
from queve_service import QueveError, Refused, Unavailable, capabilities
from queve_service.model_details import Model

import adapter
import sources
import vault
from running import CREDENTIAL, MODES, PERSON_KEY, SECRET, SERVICE, UPSTREAM_KEY, context, in_this_process, serving, settings

HERE = Path(__file__).resolve().parents[1]
HOLA = [{"role": "user", "content": "Hola"}]


@pytest.fixture(scope="module")
def models():
    yield from model_doubles.running("vllm", key=UPSTREAM_KEY, token_seconds=0)


@pytest.fixture(params=MODES)
def mode(request):
    return MODES[request.param]


@pytest.fixture
def platform(mode, models, tmp_path):
    with mode(tmp_path / "data", ADAPTER_OPENAI_URL=f"{models[0]}/v1") as found:
        yield found


@pytest.fixture
def conn(platform):
    return platform.connection()


def refusal(function, *args, **kwargs) -> tuple[int, str]:
    with pytest.raises(Refused) as e:
        function(*args, **kwargs)
    return e.value.status, e.value.code


# -- Who calls -----------------------------------------------------------------------------------------------------------------

def test_the_person_of_the_key_in_their_project(conn):
    ctx = context(conn, scope="projects:act")
    assert (ctx.person.subject, ctx.project.id, ctx.role, ctx.via) == ("ana", "0000000001", "owner", "key")
    assert ctx.offered and ctx.project.is_active and ctx.permissions.manage and not ctx.person.is_staff
    assert context(conn, project="0000000001").project.id == "0000000001"
    assert context(conn, project="0000000002").project_refusal["status"] == 404


def test_nobody_is_someone_for_what_a_header_says(conn, platform):
    """Only the key says who calls: not another one, nor the key of the models, nor one where the route takes none; and what
    a browser may write besides is not taken."""
    for key in ("sk-another-key-of-nobody", UPSTREAM_KEY, CREDENTIAL, SECRET):
        assert refusal(context, conn, key) == (401, "invalid_api_key")
    assert refusal(context, conn, keys=False) == (401, "invalid_token")
    nobody = context(conn, "")
    assert nobody.via == "anonymous" and nobody.person is None and nobody.project is None and not nobody.token
    assert refusal(context, conn, "", scope="projects:act") == (401, "missing_token")
    assert refusal(context, conn, scope="projects:write") == (403, "not_allowed")
    for header in ("x-queve-person", "x-forwarded-user", "cookie"):
        body = {"request": {"method": "GET", "path": "/", "headers": {header: "ana"}}, "keys": True}
        assert refusal(conn.call, "POST", "context", json=body) == (400, "invalid_request")
    answer = platform.http.post("/internal/v1/context", json={"request": {"method": "GET", "path": "/"}, "keys": True},
                                headers={**conn.process_headers(), "X-Forwarded-User": "ana", "Authorization": f"Bearer {PERSON_KEY}"})
    assert answer.json()["person"] is None


def test_the_internal_api_is_only_for_the_process_of_each_service(platform):
    for service, credential in ((SERVICE, "wrong"), (SERVICE, ""), ("other", CREDENTIAL), ("stranger", CREDENTIAL), ("", "")):
        for method, path in (("POST", "context"), ("GET", "default-models"), ("POST", "audit"), ("POST", "data-keys")):
            answer = platform.http.request(method, f"/internal/v1/{path}", json={}, headers={
                "X-Queve-Service": service, "X-Queve-Service-Token": credential})
            assert (answer.status_code, answer.json()["error"]["code"]) == (403, "forbidden")


def test_the_services_of_this_process_have_no_credential_that_opens_from_outside(tmp_path):
    """Only the transport says which one asks: what comes by an address, even without a credential, is refused."""
    environ = settings(tmp_path)
    config, client = adapter.load(environ, here={SERVICE: ()}), adapter.client_of_the_platform()
    platform = adapter.Adapter(config, adapter.source_of(environ, config, client), client)
    asked = httpx.Request("GET", "http://adapter/internal/v1/default-models", headers={"X-Queve-Service": SERVICE, "X-Queve-Service-Token": ""})
    assert platform.handle(asked).status_code == 403 and platform.handle(asked, SERVICE).status_code == 200


def test_the_models_that_reason_are_asked_not_to_in_the_materials_of_a_notebook(tmp_path):
    """Their JSON has a limit of tokens, and the reasoning spent it: it came cut, now and then."""
    environ = settings(tmp_path, ADAPTER_REASONING="big, llm")
    config, client = adapter.load(environ, here={SERVICE: ()}), adapter.client_of_the_platform()
    asked = httpx.Request("GET", "http://adapter/internal/v1/default-models", headers={"X-Queve-Service": SERVICE})
    said = adapter.Adapter(config, adapter.source_of(environ, config, client), client).handle(asked, SERVICE).json()["reasoning"]
    assert set(said) == {"big", "llm"} and said["llm"]["without"] == ["notebook-materials"]
    assert said["llm"]["disable"] == {"chat_template_kwargs": {"enable_thinking": False}}


def test_what_a_process_with_several_services_gives_in_each_project(tmp_path):
    """Each [[service]] by the models that it needs: without one in the project, it says so; what it can do without does not count, unless
    the services take it once for all the projects."""
    offers = {"media": {"speech": {"uses": ["tts"]}, "video": {"uses": ["model:video-*", "stt"], "optional_uses": ["stt"]}},
              "summary": {"summary": {"uses": ["chat", "jobs:batch"], "model_needs": {"chat": {}}}},
              "documents": {"experts": {"uses": ["embedding", "rerank"], "optional_uses": ["embedding", "rerank"]}}}
    environ = settings(tmp_path, ADAPTER_MODELS="chat=llm,tts=voice,video-480p=clips,stt=ear,embedding=vectors,rerank=order")
    config, client = adapter.load(environ, here=offers), adapter.client_of_the_platform()
    platform = adapter.Adapter(config, adapter.source_of(environ, config, client), client)

    def who(*models):
        return sources.Who("eva", "0000000001", project_name="Lenguas", models=frozenset(models))
    assert not platform.refusals("media", sources.Who("eva", "0000000001")) and not platform.refusals("media", who("voice", "clips"))
    some = who("llm", "voice")
    assert platform.refusals("media", some) == {"video": "El proyecto «Lenguas» no permite usar «clips», y este servicio lo necesita."}
    assert platform.usable_in("media", some) == some and platform.models_in(some) == {"chat": "llm", "agent": "llm", "tts": "voice"}
    assert platform.project(some)["effective"]["api"] == ["speech", "summary"] and "«vectors»" in platform.refusals("documents", some)["experts"]
    assert not platform.refusals("documents", who("llm", "vectors")) and "rerank" not in platform.models_in(who("llm", "vectors"))
    # Where the person may choose the model, another one that the project allows may do; without any, it says so.
    assert not platform.refusals("summary", who("other")) and platform.lacks_model("summary", who())
    with pytest.raises(QueveError, match="no permite usar «voice»"):
        platform.usable_in("media", who("llm"))
    platform.close()


def test_what_the_owners_let_the_consumers_use(tmp_path):
    """The rest is refused before looking at the models. What a service asks another one for a person was already allowed in it."""
    offers = {"documents": {"experts": {"uses": []}, "documents": {"uses": []}}, "media": {"speech": {"uses": ["tts"]}}}
    environ = settings(tmp_path)
    config, client = adapter.load(environ, here=offers), adapter.client_of_the_platform()
    platform = adapter.Adapter(config, adapter.source_of(environ, config, client), client)
    who = sources.Who("eva", "0000000001", project_name="Lenguas", consumer=True, offered=frozenset({"experts"}))
    assert set(platform.refusals("documents", who)) == {"documents"} and platform.usable_in("documents", who) == who
    assert "documents" not in platform.project(who)["effective"]["api"] and "experts" in platform.project(who)["effective"]["api"]
    with pytest.raises(QueveError, match="solo sus propietarios"):
        platform.usable_in("media", who)
    assert platform.asked_by_another("media", who)

    class Chosen:
        def for_consumers(self, _):
            return frozenset({"experts"})
    platform.payers = Chosen()
    by_key = replace(who, offered=None)
    with pytest.raises(QueveError, match="solo sus propietarios"):
        platform.with_a_key("media", by_key)
    assert platform.with_a_key("documents", by_key).offered == {"experts"}
    assert platform.with_a_key("media", replace(by_key, consumer=False)).offered is None
    platform.close()


def test_a_confidential_project_is_refused(mode, models, tmp_path):
    with mode(tmp_path, ADAPTER_OPENAI_URL=f"{models[0]}/v1", ADAPTER_CONFIDENTIAL="true") as platform:
        conn = platform.connection()
        assert refusal(context, conn) == (403, "confidential_project")
        assert conn.keys.for_owner("0000000001") is None


# -- The models ----------------------------------------------------------------------------------------------------------------

def test_the_models_with_the_delegated_token(conn):
    ctx = context(conn)
    assert ctx.models.chat(HOLA) == "Respuesta simulada: Hola"
    pieces = list(ctx.models.stream(HOLA))
    assert "".join(p.get("delta", "") for p in pieces) == "Respuesta simulada: Hola" and pieces[-1]["usage"]
    assert ctx.models.list() == ["llm"]
    # An API that says only their names: nothing else is known, and nothing is made up.
    assert ctx.models.details() == [Model("llm")]
    assert [(o.name, o.unknown) for o in ctx.models.options("chat")] == [("llm", ("type",))] and ctx.models.pick("chat") == "llm"


def test_only_the_delegated_token_opens_the_models_and_only_those(platform, conn):
    token = context(conn).token

    def ask(path: str, credential: str = token, method: str = "POST") -> tuple[int, str]:
        answer = platform.http.request(method, f"/api/openai/v1/{path}", json={"model": "llm", "messages": HOLA},
                               headers={"Authorization": f"Bearer {credential}"})
        return answer.status_code, (answer.json().get("error") or {}).get("code", "")
    for credential in (PERSON_KEY, UPSTREAM_KEY, CREDENTIAL, token[:-4], "qpa1.AAAA", "qpa1.á", "ñ"):
        assert platform.http.post("/api/openai/v1/chat/completions", json={}, headers=[
            (b"Authorization", b"Bearer " + credential.encode())]).status_code == 401
    assert ask("chat/completions")[0] == 200
    assert ask("files") == (501, "capability_absent")
    for path in ("batches", "organization/projects", "chat/completions/../files", "fine_tuning/jobs"):
        assert ask(path)[0] == 501, path
    assert ask("models", method="DELETE") == (501, "not_implemented")


def test_what_a_service_asks_says_it_and_its_secret_is_not_in_the_answer(tmp_path):
    seen: list = []
    with serving(behind(200, {"choices": []}, seen=seen)) as there, \
            in_this_process(tmp_path, ADAPTER_OPENAI_URL=f"{there}/v1", ADAPTER_SERVICE_TOKEN="of-a-service") as platform:
        token = context(platform.connection()).token
        answer = platform.http.post("/api/openai/v1/chat/completions", json={"model": "llm", "messages": HOLA}, headers={"Authorization": f"Bearer {token}",
                                                                                                                         "x-nano-service": "invented"})
    assert answer.status_code == 200 and "of-a-service" not in answer.text + str(answer.headers)
    assert [headers["x-nano-service"] for _, headers in seen] == ["of-a-service"]


def test_a_delegated_token_ends(models, tmp_path, monkeypatch):
    with in_this_process(tmp_path, ADAPTER_OPENAI_URL=f"{models[0]}/v1") as platform:
        _it_ends(platform.connection(), monkeypatch)


def _it_ends(conn, monkeypatch):
    token = context(conn).token
    monkeypatch.setattr(vault.time, "time", lambda now=vault.time.time: now() + vault.TOKEN_SECONDS + 1)
    from queve_service.models import Models

    assert refusal(Models(conn, token).list)[1] == "invalid_token"


def behind(status: int, body: dict | str, headers: dict | None = None, seen: list | None = None):
    """What is behind, answering always the same."""
    def answer(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append((request.url.path, dict(request.headers)))
        text = body if isinstance(body, str) else json.dumps(body)
        return httpx.Response(status, text=text, headers={"Content-Type": "application/json", **(headers or {})})
    return answer


@pytest.mark.parametrize("status, body, headers, expected", [
    # As the platform says it: the person reads why.
    (429, {"error": {"message": "Demasiadas peticiones.", "type": "rate_limit_error", "code": "rate"}}, {"Retry-After": "7"}, (429, "rate")),
    (400, {"error": {"message": "Too long.", "type": "invalid_request_error", "code": "context_length"}}, {}, (400, "context_length")),
    # The budget that ran out: with the code of the contract, and in the words of the place.
    (422, {"error": {"message": "Budget has been exceeded!", "type": "budget_exceeded", "code": "422"}}, {}, (422, "quota_exceeded")),
    # The key of the adapter, or the platform, fail: not a mistake of the person.
    (401, {"error": {"message": f"Incorrect API key provided: {UPSTREAM_KEY}"}}, {}, None),
    (500, "Traceback", {}, None),
    (302, "", {"Location": "http://127.0.0.1:9/"}, None),
])
def test_what_the_platform_refuses(mode, tmp_path, caplog, status, body, headers, expected):
    with serving(behind(status, body, headers)) as there, mode(tmp_path, ADAPTER_OPENAI_URL=f"{there}/v1") as platform:
        ctx = context(platform.connection())
        if expected:
            with pytest.raises(Refused) as e:
                ctx.models.chat(HOLA)
            assert (e.value.status, e.value.code) == expected
            assert e.value.headers.get("retry-after") == headers.get("Retry-After")
        else:
            with pytest.raises(Unavailable):
                ctx.models.chat(HOLA)
    assert UPSTREAM_KEY not in caplog.text + (platform.log.read_text() if platform.log else "")


def test_no_secret_in_an_error_and_nothing_of_the_request_goes_on(mode, tmp_path):
    seen: list = []
    with serving(behind(400, {"error": {"message": f"bad {UPSTREAM_KEY}"}}, seen=seen)) as there, \
            mode(tmp_path, ADAPTER_OPENAI_URL=f"{there}/v1") as platform:
        token = context(platform.connection()).token
        answer = platform.http.post("/api/openai/v1/chat/completions", json={}, headers={
            "Authorization": f"Bearer {token}", "X-Queve-Person": "eva", "Cookie": "session=x"})
    assert answer.status_code == 400 and UPSTREAM_KEY not in answer.text
    [(path, headers)] = seen
    assert path == "/v1/chat/completions" and headers["authorization"] == f"Bearer {UPSTREAM_KEY}"
    assert not {"cookie", "x-queve-person"} & set(headers)
    config = adapter.load(settings(tmp_path))
    assert not any(secret in repr(config) for secret in (UPSTREAM_KEY, CREDENTIAL, SECRET))


def test_a_platform_that_does_not_answer(mode, tmp_path):
    with mode(tmp_path) as platform, pytest.raises(Unavailable):
        context(platform.connection()).models.chat(HOLA)


def test_an_answer_that_is_cut_is_not_given_as_whole(mode, tmp_path):
    def pieces():
        yield b'data: {"choices": [{"delta": {"content": "Ho"}}]}\n\n'
        raise httpx.ReadError("cut")
    with serving(lambda request: httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=pieces())) as there, \
            mode(tmp_path, ADAPTER_OPENAI_URL=f"{there}/v1") as platform, pytest.raises(Unavailable):
        list(context(platform.connection()).models.stream(HOLA))


# -- What it keeps --------------------------------------------------------------------------------------------------------------

def test_the_keys_of_the_data_are_kept_and_are_of_the_projects_of_the_service(mode, tmp_path):
    with mode(tmp_path) as platform:
        conn = platform.connection()
        assert conn.keys.for_owner("0000000001") is None                # the service has not been in it
        context(conn)
        sealed = [conn.keys.seal("una nota", ("0000000001", subject)) for subject in ("", "ana")]
        other = platform.connection("other", "process-of-another-one")
        assert other.keys.for_owner("0000000001") is None and other.keys.unseal(sealed[0]) is None
        found = other.call("POST", "data-keys", json={"ids": ["1", "999", "x"]}).json()
        assert found == {"keys": [], "gone": ["999", "x"]}
    with mode(tmp_path) as platform:                                    # another start, the same keys
        conn = platform.connection()
        assert conn.keys.unseal_many(sealed) == ["una nota", "una nota"]
    key = conn.keys.for_owner("0000000001")[1]
    assert not any(key in file.read_bytes() for file in tmp_path.iterdir())
    with pytest.raises(vault.WrongSecret):
        vault.Vault(tmp_path, "another secret, of another adapter")


def test_the_audit_is_a_log_of_its_own(conn, tmp_path):
    ctx = context(conn)
    conn.audit("note.created", "note:1", context=ctx, title="Una")
    [line] = (tmp_path / "data" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    entry = json.loads(line)
    assert entry.pop("at")
    assert entry == {"service": SERVICE, "subject": "ana", "action": "note.created", "target": "note:1",
                     "project": "0000000001", "details": {"title": "Una"}, "context": {"via": "key"}}
    assert (tmp_path / "data" / "audit.jsonl").stat().st_mode & 0o077 == 0


# -- What it lacks ----------------------------------------------------------------------------------------------------------------

def test_it_says_what_it_lacks(conn):
    assert not any(conn.platform.has(name) for name in capabilities.PLATFORM)
    api = context(conn).api
    for ask in (lambda: api.get("/jobs"), api.prices, api.usage, lambda: conn.emit("a.b", "0000000001"),
                lambda: conn.confirm_deletion("0000000001"), lambda: conn.call("GET", "identities")):
        assert refusal(ask) == (501, "capability_absent")
    assert refusal(lambda: api.get("/projects/0000000001/tokens")) == (501, "not_implemented")


# -- Its settings and its code ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, value", [("ADAPTER_SECRET", "short"), ("ADAPTER_SERVICES", "summary_now=short"), ("ADAPTER_MODELS", "tts=x"),
                                         ("ADAPTER_PERSON_KEY", ""), ("ADAPTER_OPENAI_URL", ""), ("ADAPTER_SOURCE", "headers"),
                                         ("ADAPTER_PROJECT", "one")])
def test_without_a_setting_it_does_not_start_and_never_quotes_it(tmp_path, name, value):
    with pytest.raises(adapter.Misconfigured, match=name) as e:
        environ = settings(tmp_path, **{name: value})
        adapter.source_of(environ, adapter.load(environ), adapter.client_of_the_platform())
    assert not value or value in ("headers", "one") or value not in str(e.value)


def test_every_setting_is_in_the_example():
    code = "".join((HERE / name).read_text(encoding="utf-8") for name in ("adapter.py", "sources.py"))
    written = set(re.findall(r"^#? ?(ADAPTER_[A-Z_]+)=", (HERE / "env.example").read_text(encoding="utf-8"), re.M))
    assert written == set(re.findall(r'"(ADAPTER_[A-Z_]+)"', code)) - {"ADAPTER_DATA", "ADAPTER_SERVICES"}


def test_it_imports_nothing_of_queve_but_the_common_package_and_the_sdk():
    own = {path.stem for path in HERE.glob("*.py")}
    allowed = own | set(sys.stdlib_module_names) | {"httpx", "cryptography", "queve_common", "queve_service"}
    for path in HERE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert {n.split(".")[0] for n in names} <= allowed, path.name


def test_it_starts_without_django():
    """The SDK has parts that need Django, which its image does not have."""
    code = "import sys; sys.modules['django'] = None; import server"
    done = subprocess.run([sys.executable, "-c", code], cwd=HERE, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("status", [503, 403])
def test_a_model_that_is_stopped_is_said_as_such(status):
    found = httpx.Response(status, json={"error": {"message": "litellm.PermissionDeniedError: Model is blocked"}})
    with pytest.raises(Unavailable, match="no hay ninguna GPU con ese modelo"):
        adapter.Adapter.refusal(None, found, "", own=False)


WEEK = {"limit": 50.0, "limit_remaining": 0.0, "limit_reset": "2027-01-04T00:00:00Z"}


@pytest.mark.parametrize("limit, said, text", [
    ({**WEEK, "of": "project"}, "", "los créditos del proyecto, para todas sus personas. Se renueva el 4 de enero."),
    ({**WEEK, "of": "project", "own": {**WEEK, "limit_reset": "2027-02-08T00:00:00Z"}}, "person", "tu límite de gasto en este proyecto. Se renueva el 8 de febrero."),
    ({**WEEK, "limit_reset": None, "of": "key"}, "", "el límite de gasto de esta clave."),
    (None, "person", "tu límite de gasto en este proyecto. Si necesitas"),
    (WEEK, "", "límite de gasto")])
def test_whose_limit_has_run_out_and_when_it_is_renewed(monkeypatch, limit, said, text):
    """An older queve-nano does not say whose it is."""
    monkeypatch.setenv("QUEVE_LANGUAGE", "es")
    assert text in adapter.exhausted(limit, said)


def test_who_refuses_says_whose_limit_it_is():
    """As LiteLLM 1.115 says it."""
    assert [adapter.over(text) for text in (
        "ExceededBudget: End User=course:ana over budget. Spend=1.0, Budget=1e-06", "Budget has been exceeded! Team=course Current cost: 4.3e-06",
        "Budget has been exceeded! Key=key (sk-...pezA) Current cost: 4.3e-06", "Budget has been exceeded!")] == ["person", "project", "key", ""]
    # And as queve-nano does (editions/models-api/litellm/credit.py).
    assert [adapter.over(f"{text}. GET /api/queve/v1/key says when") for text in (
        "You have spent your limit in this project", "The credits of the project are spent", "The limit of this key is spent")] == ["person", "project", "key"]
