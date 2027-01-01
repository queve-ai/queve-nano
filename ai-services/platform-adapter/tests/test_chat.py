"""The chat of queve in the container: the identities of its application (identities.py), its provider of OpenID Connect, the gate before
it and the models that it asks (container/services_container/federated.py), with LibreChat played by the tests; what LibreChat and its
proxy are configured with (chat_setup.py); and the API of a service for the others (peers.py)."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
import yaml
from queve_service.errors import QueveError

import adapter
import identities
from behind import SUBJECT
from people import OTHER, ROOT, Browser, People, container, environ_of
from running import SECRET, SERVICE, here, serving, settings
from sources import project_id
from test_container import free_port
from test_reads import BRUNO, EVA, Two

APP = "/oauth/openid/callback"
SECRETS = {name: name.lower().replace("_", "-") * 2 for name in (
    "CHAT_CREDS_KEY", "CHAT_CREDS_IV", "CHAT_JWT_SECRET", "CHAT_JWT_REFRESH_SECRET", "CHAT_OIDC_SECRET", "CHAT_OIDC_SESSION_SECRET",
    "CHAT_GATEWAY_KEY", "CHAT_DB_PASSWORD", "MONGODB_ROOT_PASSWORD")}
# Its database and LibreChat do not answer: nothing here needs them.
SETTINGS = {**SECRETS, "CHAT_MONGO_URI": "mongodb://127.0.0.1:9/LibreChat?serverSelectionTimeoutMS=200", "CHAT_INTERNAL_URL": "http://127.0.0.1:9",
            "FEATURE_WEB_SEARCH": "false", "CONNECTOR_DOMAINS": "tools.example", "SERVICES_PERIOD": "3600"}
ONE, TWO = project_id("uid-of-humanities"), project_id("uid-of-history")
VERIFIER = "a-verifier-of-librechat-that-is-long-enough-for-pkce"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


# -- The identities, as a service asks them -----------------------------------------------------------------------------------------

class Peers:
    """In the place of those of the container, whose services are not in this process."""

    capabilities = ("peers@1",)

    def answer(self, request, here):
        return httpx.Response(200, json={"path": request.url.path}) if here and adapter.PEER.match(request.url.path) else None


@pytest.fixture
def platform(tmp_path):
    environ = settings(tmp_path)
    config, client = adapter.load(environ, here={SERVICE: {SERVICE: {"uses": ["chat", "service:other"]}}, "other": {"other": {"uses": ["chat"]}}}), httpx.Client()
    made = adapter.Adapter(config, adapter.source_of(environ, config, client), client, Two(), origin="https://services.example")
    made.extensions += [identities.Identities(made), Peers()]
    yield made
    made.close()


def test_a_service_reads_the_projects_of_those_that_ask_it(platform):
    """The skills of a project reach its chat before anybody has opened their page."""
    platform.note(SERVICE, EVA)
    assert list(here(platform).connection("other").api().projects([EVA.project])) == [EVA.project]


def test_a_person_is_another_one_in_each_project_and_service(platform):
    mine, others = here(platform).connection().identities, here(platform).connection("other").identities
    eva = mine.identity(EVA.project, EVA.subject)
    assert (eva.project, eva.subject, eva.left_at) == (EVA.project, EVA.subject, None)
    assert eva.claims["name"] == "Humanidades · Eva Ruiz" and EVA.email not in json.dumps(eva.claims) and EVA.subject not in json.dumps(eva.claims)
    bruno = mine.identity(BRUNO.project, BRUNO.subject)
    assert len({eva.identity, bruno.identity, others.identity(EVA.project, EVA.subject).identity}) == 3
    assert mine.list(project=EVA.project, subject=EVA.subject) == [eva] and len(mine.list(project=EVA.project)) == 2
    assert mine.of_projects([EVA.project, "0000000009"]) == {EVA.project: mine.list(project=EVA.project), "0000000009": []}
    mine.delete(eva)
    mine.delete(eva)
    assert mine.identity(EVA.project, EVA.subject).identity != eva.identity


def test_who_may_not_use_the_project_gets_none_and_who_left_is_said(platform):
    mine = here(platform).connection().identities
    assert mine.identity("0000000009", EVA.subject) is None
    bruno = mine.identity(BRUNO.project, BRUNO.subject)
    platform.note(SERVICE, BRUNO)
    now = datetime.now(UTC)
    assert mine.list(left_before=now + timedelta(days=1)) == []
    platform.directory.left(BRUNO.subject, [])
    gone, = mine.list(left_before=now + timedelta(days=1))
    assert gone.identity == bruno.identity and gone.left_at >= now
    assert mine.list(left_before=now - timedelta(days=30)) == []


def test_the_identities_are_only_for_the_services(platform):
    assert here(platform).http.get("/internal/v1/identities", params={"subject": EVA.subject}).status_code == 403


# -- The API of a service for the others -----------------------------------------------------------------------------------------------

def test_the_api_between_services_is_only_of_this_process(platform):
    path = "/internal/other/v1/api/things"
    assert here(platform).connection().send("internal", "GET", f"http://adapter{path}").json() == {"path": path}
    assert here(platform).http.get(path).status_code == 501


def test_the_token_of_a_person_counts_between_services_and_nowhere_else(platform):
    token, _ = platform.vault.token({"service": SERVICE, "project": EVA.project, "subject": EVA.subject, "key": "", "page": True})
    asked = {"headers": {"authorization": f"Bearer {token}"}, "method": "GET", "keys": True}
    assert here(platform).connection("other").context(path="/internal/other/v1/api/things", **asked).person.subject == EVA.subject
    with pytest.raises(QueveError) as e:
        here(platform).connection("other").context(path="/api/queve/v1/other", **asked)
    assert e.value.status == 401


# -- The container ------------------------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def running(tmp_path_factory):
    people, folder = People(), tmp_path_factory.mktemp("chat")
    with serving(lambda request: people(request)) as people.url, container(
            folder, people, free_port(), QUEVE_SERVICES="agentplugins,chat", ADAPTER_APPLICATIONS_URL=f"{people.url}/applications", **SETTINGS) as url:
        yield people, folder, url


@pytest.fixture
def people(running):
    people = running[0]
    people.__dict__.update({**People().__dict__, "url": people.url})
    people.project("humanities", "Humanidades", SUBJECT, OTHER)
    people.project("history", "Historia", SUBJECT)
    return people


@contextlib.contextmanager
def signed_in(running, subject=SUBJECT, name="Eva"):
    people, _, url = running
    people.forge = {"sub": subject, "given_name": name}
    with Browser(url) as browser:
        assert browser.sign_in().headers["location"] == "/"
        yield browser


@pytest.fixture
def eva(people, running):
    with signed_in(running) as browser:
        yield browser


def gate(browser, project=ONE, path="/api/convos", **headers) -> httpx.Response:
    return browser.get("/applications/chat/gate", headers={"X-Application-Uri": f"/p/{project}/chat/app{path}", **headers})


def authorize(browser, project=ONE, **changes) -> httpx.Response:
    return browser.get("/oauth/chat/authorize", params={
        "client_id": "chat", "redirect_uri": f"{browser.url}/p/{project}/chat/app{APP}", "response_type": "code", "scope": "openid",
        "code_challenge": CHALLENGE, "code_challenge_method": "S256", "state": "s", "nonce": "n", **changes})


def code_of(response) -> str:
    return parse_qs(urlsplit(response.headers["location"]).query)["code"][0]


def exchange(url, code, **changes) -> httpx.Response:
    return httpx.post(f"{url}/oauth/chat/token", data={
        "grant_type": "authorization_code", "client_id": "chat", "client_secret": SECRETS["CHAT_OIDC_SECRET"], "code": code,
        "code_verifier": VERIFIER, "redirect_uri": f"{url}/chat{APP}", **changes})


def enter(browser, project=ONE) -> dict:
    """The sign-in of LibreChat: what it knows of its user."""
    found = exchange(browser.url, code_of(authorize(browser, project))).json()
    keys = httpx.get(f"{browser.url}/oauth/chat/jwks").json()["keys"]
    said = jwt.decode(found["id_token"], jwt.PyJWK(keys[0]).key, ["ES256"], audience="chat", issuer=f"{browser.url}/oauth/chat")
    assert said["nonce"] == "n"
    assert httpx.get(f"{browser.url}/oauth/chat/userinfo", headers={"Authorization": f"Bearer {found['access_token']}"}).json()["sub"] == said["sub"]
    return said


def test_what_the_container_offers(eva):
    services = {s["id"]: s for s in eva.state()["services"]}
    assert list(services) == ["skills", "connectors", "chat"]
    assert [p["frame"] for p in services["chat"]["pages"]] == ["bar", "bar"] and services["skills"]["pages"][0]["service"] == "agentplugins"


def test_the_application_gets_one_user_for_each_project(eva):
    one, two = enter(eva), enter(eva, TWO)
    assert one["sub"] != two["sub"] and (one["name"], two["name"]) == ("Humanidades · Eva Ruiz", "Historia · Eva Ruiz")
    assert enter(eva)["sub"] == one["sub"]


@pytest.mark.parametrize("changes", [
    {"client_id": "another"}, {"redirect_uri": "https://elsewhere.example/p/0000000001/chat/app/oauth/openid/callback"},
    {"redirect_uri": f"/p/{ONE}/chat/app/elsewhere"}])
def test_a_code_goes_only_to_the_application(eva, changes):
    changes = {name: eva.url + value if value.startswith("/") else value for name, value in changes.items()}
    assert authorize(eva, **changes).status_code == 400


def test_a_code_is_only_for_who_asked_it(eva):
    code = code_of(authorize(eva))
    for changes in ({"code_verifier": "x" * 50}, {"redirect_uri": "https://elsewhere.example/"}, {"code": code[:-1] + "x"}):
        assert exchange(eva.url, **{"code": code, **changes}).json() == {"error": "invalid_grant"}
    assert exchange(eva.url, code, client_secret="x").status_code == 401
    assert "error=invalid_request" in authorize(eva, code_challenge_method="plain").headers["location"]


def test_nobody_enters_a_project_that_is_not_theirs(running, people):
    with signed_in(running, OTHER, "Bruno") as bruno:
        assert enter(bruno)["name"].startswith("Humanidades")
        assert authorize(bruno, TWO).status_code == 404 and gate(bruno, TWO).status_code == 404


def test_without_a_sign_in_the_whole_tab_goes_to_the_page(running, people):
    with Browser(running[2]) as nobody:
        found = authorize(nobody)
        assert found.status_code == 401 and 'target="_top"' in found.text and f"/p/{ONE}/chat/" in found.text
        assert gate(nobody).json()["error"]["code"] == "signed_out"
        page = gate(nobody, **{"Sec-Fetch-Dest": "iframe"})
        assert page.status_code == 401 and "window.top" in page.text and "frame-ancestors 'self'" in page.headers["content-security-policy"]


# -- The gate ------------------------------------------------------------------------------------------------------------------------------

def test_the_gate_opens_after_entering_with_this_sign_in(eva, running):
    assert gate(eva).status_code == 401 and gate(eva, path="/oauth/openid").status_code == 204
    assert gate(eva, path="/c/new", **{"Sec-Fetch-Dest": "document"}).headers["location"] == f"/p/{ONE}/chat/app/oauth/openid"
    entered = authorize(eva)
    # What LibreChat left in this browser, maybe of somebody else.
    assert any(c.startswith("refreshToken=") and f"Path=/p/{ONE}/chat/app/" in c and "Max-Age=0" in c for c in entered.headers.get_list("set-cookie"))
    assert gate(eva).status_code == 204 and gate(eva, TWO).status_code == 401
    assert eva.get("/applications/chat/gate", headers={"X-Application-Uri": f"/p/{ONE}/other/app/x"}).status_code == 404
    eva.post("/sign-out", data={"csrfmiddlewaretoken": eva.csrf()})
    assert gate(eva).status_code == 401
    assert eva.sign_in().headers["location"] == "/" and gate(eva).status_code == 401


def test_who_leaves_the_project_or_is_disabled_is_out(running, people):
    with signed_in(running, OTHER, "Bruno") as bruno:
        identity = enter(bruno)["sub"]
        assert gate(bruno).status_code == 204 and ask(running[2], identity).status_code == 200
        people.projects[0]["members"] = (SUBJECT,)
        assert ask(running[2], identity).status_code == 404
        # The page asks many things at once: what was known serves for some seconds.
        for _ in range(80):
            if (found := gate(bruno)).status_code != 204:
                break
            time.sleep(0.1)
        assert found.status_code == 404
    with signed_in(running) as eva:
        identity = enter(eva)["sub"]
        people.enabled = False
        assert ask(running[2], identity).status_code == 401


# -- The models ------------------------------------------------------------------------------------------------------------------------------

def ask(url, identity, method="POST", path="chat/completions", key=SECRETS["CHAT_GATEWAY_KEY"], **more) -> httpx.Response:
    return httpx.request(method, f"{url}/v1/{path}", headers={"Authorization": f"Bearer {key}", "X-Queve-Identity": identity, **more.pop("headers", {})},
                         **({"json": {"model": "llm", "messages": [], **more}} if method == "POST" else {}))


def test_each_one_pays_in_the_project_of_the_chat(eva, people, running):
    one, two = enter(eva)["sub"], enter(eva, TWO)["sub"]
    for identity, project in ((one, "humanities"), (two, "history")):
        assert ask(running[2], identity).json()["choices"][0]["message"]["content"] == "Hola, Eva"
        assert people.keys[people.asked[-1][1]] == {"user_id": SUBJECT, "team_id": project}
    assert ask(running[2], one, stream=True).text.endswith("data: [DONE]\n\n")


def test_nobody_pays_for_somebody_who_is_not_named(eva, people, running):
    identity = enter(eva)["sub"]
    asked = len(people.asked)
    assert ask(running[2], "").status_code == 403 and ask(running[2], "x" * 32).status_code == 403
    assert ask(running[2], identity, key="x").status_code == 404
    # What comes through the proxy.
    assert ask(running[2], identity, headers={"X-Forwarded-For": "10.0.0.1"}).status_code == 404
    assert len(people.asked) == asked


def test_a_key_that_stopped_counting_is_another_one(eva, people, running):
    identity = enter(eva)["sub"]
    assert ask(running[2], identity).status_code == 200
    del people.keys[people.asked[-1][1]]
    assert ask(running[2], identity).status_code == 200


def test_what_the_models_refuse_is_said_to_the_person(eva, people, running):
    """The limit of spending that ran out: not a failure of this place."""
    identity = enter(eva)["sub"]
    people.refuses = [(422, {"message": "Budget has been exceeded!", "type": "budget_exceeded"})]
    said = ask(running[2], identity, stream=True)
    assert said.status_code == 422 and said.json()["error"]["code"] == "quota_exceeded", said.text
    assert "límite de gasto" in said.json()["error"]["message"]


def test_an_image_to_a_model_that_sees_none_is_refused_in_the_words_of_a_person(eva, people, running):
    """vLLM says it in English and with the name of its exception, and LibreChat shows it as it comes."""
    identity = enter(eva)["sub"]
    people.refuses = [(400, {"message": "litellm.BadRequestError: Hosted_vllmException - At most 0 image(s) may be provided in one prompt."})]
    said = ask(running[2], identity, stream=True)
    assert said.status_code == 400 and said.json()["error"]["code"] == "model_without_images", said.text
    assert said.json()["error"]["message"].startswith("Este modelo no ve imágenes")


# -- What it is configured with ------------------------------------------------------------------------------------------------------------

def setup(folder, *args, **more) -> subprocess.CompletedProcess:
    files = folder / "chat"
    files.mkdir(exist_ok=True)
    for name in ("config/chat/librechat.yaml", "scripts/chat_template.py"):
        shutil.copy(ROOT / name, files)
    environ = {**environ_of(folder, "http://behind"), "CHAT_FILES": str(files), "SERVICES_URL": "https://services.example", "QUEVE_SERVICES": "chat,agentplugins", **SETTINGS, **more}
    return subprocess.run([sys.executable, "-c", f"import sys, services_container.chat_setup as c; sys.argv = {['', *args]!r}; "
                           "c.main()"], env=environ, cwd=folder, capture_output=True, text=True, check=False)


def test_librechat_is_configured_with_what_there_is(tmp_path):
    made = setup(tmp_path, "write", str(tmp_path), ADAPTER_MODELS="chat=llm,embedding=e")
    assert made.returncode == 0, made.stderr
    found = yaml.safe_load((tmp_path / "librechat.yaml").read_text())
    endpoint, = found["endpoints"]["custom"]
    assert endpoint["models"] == {"default": ["llm"], "fetch": True} and endpoint["headers"] == {"X-Queve-Identity": "{{LIBRECHAT_USER_OPENIDID}}"}
    assert [spec["name"] for spec in found["modelSpecs"]["list"]] == ["chat"] and found["interface"]["fileSearch"] is False
    assert found["endpoints"]["agents"]["capabilities"] == ["context", "artifacts", "tools", "skills"]
    assert "stt" not in found["speech"] and "tools.example" in json.dumps(found["mcpSettings"])
    said = found["interface"]["customWelcome"] + found["interface"]["termsOfService"]["modalContent"]
    assert "universidad" not in said and "90 días" in said and "voz" in said
    reasoning = setup(tmp_path, "write", str(tmp_path), ADAPTER_MODELS="chat=llm,reasoning=big", QUEVE_SERVICES="chat")
    assert reasoning.returncode == 0, reasoning.stderr
    found = yaml.safe_load((tmp_path / "librechat.yaml").read_text())
    assert [spec["preset"]["model"] for spec in found["modelSpecs"]["list"]] == ["llm", "big"] and "mcpSettings" not in found


@pytest.mark.parametrize(("language", "welcome", "labels"), [
    ("en", "Chat of {{user.name}}.", ["General conversation.", "Chat with the reasoning model"]),
    ("es", "Chat de {{user.name}}.", ["Conversación general.", "Chat con el modelo de razonamiento"])])
def test_librechat_speaks_the_language_of_the_installation(tmp_path, language, welcome, labels):
    made = setup(tmp_path, "write", str(tmp_path), ADAPTER_MODELS="chat=llm,reasoning=big", QUEVE_SERVICES="chat", QUEVE_LANGUAGE=language)
    assert made.returncode == 0, made.stderr
    found = yaml.safe_load((tmp_path / "librechat.yaml").read_text())
    chat, reasoning = found["modelSpecs"]["list"]
    assert found["interface"]["customWelcome"].startswith(welcome) and [chat["description"], reasoning["label"]] == labels
    assert found["endpoints"]["custom"][0]["titlePrompt"].startswith("Escribe un título")


def test_the_question_of_queve_before_a_renewal_is_not_asked_here(tmp_path):
    """The portal of queve is not here, and the gate asks the same before every request."""
    question = "\t@chat_renews path /api/auth/refresh\n\tforward_auth @chat_renews {portal_upstream} {\n\t\turi /oauth/chat/session\n\t}\n"
    route = "handle @chat_app {\n%s\treverse_proxy chat:3080 {\n\t\tflush_interval -1\n\t}\n}\n"
    code = f"import services_container.chat_setup as c; print(c.without_portal({route % question!r}), end='')"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=tmp_path, env=environ_of(tmp_path, "http://behind"), check=False)
    assert done.stdout == route % "\t@chat_renews path /api/auth/refresh\n", done.stderr
    code = "import services_container.chat_setup as c; c.without_portal('reverse_proxy {portal_upstream} {\\n}\\n')"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=tmp_path, env=environ_of(tmp_path, "http://behind"), check=False).returncode == 1


def test_nobody_reaches_librechat_without_the_gate(tmp_path):
    assert setup(tmp_path, "write", str(tmp_path)).returncode == 0
    routes = (tmp_path / "Caddyfile").read_text()
    app = routes.index("handle @chat_app {")
    assert routes.index("import gate", app) < routes.index("reverse_proxy chat:3080", app)
    assert "{services_upstream}" not in routes and "header_up Host services.example" in routes
    certificate = (tmp_path / "cert.pem").read_text()
    assert setup(tmp_path, "write", str(tmp_path)).returncode == 0 and (tmp_path / "cert.pem").read_text() == certificate


def test_where_there_is_another_chat_each_one_has_its_name(tmp_path):
    """With two in the same network, the proxy would take people now to one and now to the other."""
    assert setup(tmp_path, "write", str(tmp_path), CHAT_HOST="librechat").returncode == 0
    routes = (tmp_path / "Caddyfile").read_text()
    assert "reverse_proxy librechat:3080" in routes and "chat:3080" not in routes.replace("librechat:3080", "")


@pytest.mark.parametrize(("more", "why"), [({"SERVICES_URL": "http://127.0.0.1:8091"}, "https"), ({"CHAT_OIDC_SECRET": ""}, "CHAT_OIDC_SECRET"),
                                           ({"QUEVE_SERVICES": "summary_now"}, "QUEVE_SERVICES")])
def test_it_does_not_start_with_something_missing(tmp_path, more, why):
    made = setup(tmp_path, "write", str(tmp_path), **more)
    assert made.returncode and why in made.stderr


def test_a_database_that_is_already_there_brings_its_own_user(tmp_path):
    """The FerretDB of a queve-nano: its address has who enters, and there is no MongoDB to make."""
    made = setup(tmp_path, "write", str(tmp_path), CHAT_MONGO_URI="mongodb://chat:secret@ferretdb:27017/ProjectChat", CHAT_DB_PASSWORD="",
                 MONGODB_ROOT_PASSWORD="")
    assert made.returncode == 0 and (tmp_path / "librechat.yaml").exists()
    made = setup(tmp_path, "write", str(tmp_path), CHAT_DB_PASSWORD="")
    assert made.returncode and "CHAT_DB_PASSWORD" in made.stderr


def test_the_secrets_are_made_for_its_settings(tmp_path):
    lines = setup(tmp_path, "secrets").stdout.split()
    assert [line.split("=")[0] for line in lines] == list(SECRETS) and len(set(lines)) == len(lines)
    assert all(re.fullmatch(r"\w+=[0-9a-f]{32,64}", line) for line in lines)


def test_the_owner_makes_the_skills_and_the_chat_asks_them_in_its_process(running, eva, people):
    """What the chat reads of agentplugins (peers.py), with the views of both, in the database of the container."""
    enter(eva)
    made = eva.page_token(ONE, "agentplugins").json()["token"]
    skill = {"name": "summaries", "title": "Resúmenes", "description": "Resume un texto.", "instructions": "Resume en tres frases."}
    found = httpx.post(f"{running[2]}/api/queve/v1/projects/{ONE}/skills", json=skill, headers={"Authorization": f"Bearer {made}", "Origin": running[2]})
    assert found.status_code == 201, found.text
    with signed_in(running, OTHER, "Bruno") as bruno:
        theirs = {"headers": {"Authorization": f"Bearer {bruno.page_token(ONE, 'agentplugins').json()['token']}", "Origin": running[2]}}
        address = f"{running[2]}/api/queve/v1/projects/{ONE}/skills"
        assert httpx.post(address, json={**skill, "name": "other"}, **theirs).status_code == 403
        assert [s["name"] for s in httpx.get(address, **theirs).json()["skills"]] == ["summaries"]
    environ = environ_of(running[1], people.url, SERVICES_URL=running[2], ADAPTER_SOURCE="nano", **{
        **SETTINGS, "QUEVE_SERVICES": "agentplugins,chat", "ADAPTER_SECRET": SECRET, "ADAPTER_APPLICATIONS_URL": f"{people.url}/applications",
        "ADAPTER_KEYCLOAK_URL": people.url, "ADAPTER_KEYCLOAK_REALM": "r", "ADAPTER_KEYCLOAK_CLIENT": "adapter",
        "ADAPTER_KEYCLOAK_SECRET": "secret-of-the-client"})
    said = subprocess.run([sys.executable, "-c", "import django; django.setup(); from chat import plugins; "
                           f"print([s.name for s in plugins.of('{ONE}', '{SUBJECT}').own], plugins.of('{TWO}').own)"],
                          env=environ, cwd=running[1], capture_output=True, text=True, check=False)
    assert said.stdout.strip() == "['summaries'] []", said.stderr
