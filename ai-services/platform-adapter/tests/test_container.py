"""The container of the services, from outside: the sign-in with Keycloak, the keys with which each person pays, the tokens of the
pages and the services. Its pages, in a browser: test_container_browser.py."""

from __future__ import annotations

import contextlib
import re
import socket
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from behind import KEY, SUBJECT, TEAM
from people import CONTAINER, KEY_OF_OTHER, KEY_PERSONAL, SECRETS, Browser, People, container, content_of, environ_of, start
from running import PERSON_KEY, UPSTREAM_KEY, serving
from sources import project_id

PROJECT = project_id(TEAM)
PAGE_API = "/api/queve/v1/summary_page"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def running(tmp_path_factory):
    people, folder = People(), tmp_path_factory.mktemp("container")
    with serving(lambda request: people(request)) as people.url, container(folder, people, free_port()) as url:
        yield people, folder, url


@pytest.fixture
def place(running):
    """The container with nobody inside, and what is behind as at the start."""
    people, folder, url = running
    fresh = People()
    people.__dict__.update({**fresh.__dict__, "url": people.url})
    with contextlib.closing(sqlite3.connect(folder / "service.sqlite3", isolation_level=None, timeout=20)) as db:
        for table in ("django_session", "services_container_personkey", "services_container_signin"):
            db.execute(f"DELETE FROM {table}")
    return people, folder, url


@pytest.fixture
def people(place):
    return place[0]


@pytest.fixture
def eva(place):
    with Browser(place[2]) as browser:
        assert browser.sign_in().headers["location"] == "/"
        yield browser


@pytest.fixture
def anyone(place):
    with Browser(place[2]) as browser:
        yield browser


# -- The sign-in ----------------------------------------------------------------------------------------------------------

def test_a_person_signs_in_and_out(people, anyone):
    assert anyone.state() == {"sign_in": "keycloak", "person": None}
    back = anyone.sign_in(f"/p/{PROJECT}/")
    assert (back.status_code, back.headers["location"]) == (302, f"/p/{PROJECT}/")
    assert "httponly" in back.headers["set-cookie"].lower() and "samesite=lax" in back.headers["set-cookie"].lower()
    state = anyone.state()
    assert state["person"] == {"name": "Eva Ruiz"} and state["projects"] == [] and state["keys_url"] == "https://nano.example/portal"
    assert [s["id"] for s in state["services"]] == ["summary_now", "summary_page"]
    old = dict(anyone.cookies)
    assert anyone.get("/sign-out").status_code == 405                           # an image of another site does not sign out anybody
    leaves = anyone.post("/sign-out", data={"csrfmiddlewaretoken": anyone.csrf()})
    assert leaves.status_code == 302 and leaves.headers["location"].startswith(f"{people.url}/realms/r/protocol/openid-connect/logout?")
    assert httpx.get(leaves.headers["location"]).headers["location"] == f"{anyone.url}/"
    assert httpx.get(f"{anyone.url}/frame/state", cookies=old).json()["person"] is None       # the session ended, not only its cookie


def test_the_first_time_in_two_tabs_at_once(place):
    """Both make the same person, and the one that comes later does not fail."""
    with Browser(place[2]) as one, Browser(place[2]) as other, ThreadPoolExecutor() as both:
        found = list(both.map(lambda browser: browser.sign_in("/").status_code, (one, other)))
        assert found == [302, 302] and one.state()["person"] and other.state()["person"]


@pytest.mark.parametrize("wrong", [
    {"iss": "https://another.example/realms/r"}, {"aud": "another-client"}, {"aud": None}, {"iss": None}, {"exp": time.time() - 600},
    {"nonce": "of-another-sign-in"}, {"nonce": None}, {"sub": "../clients"}, {"iat": time.time() + 600}])
def test_a_token_of_identity_that_is_not_for_here(people, anyone, wrong):
    people.forge = wrong
    assert anyone.sign_in().headers["location"] == "/?error=sign-in"
    assert anyone.state()["person"] is None


def test_a_token_of_identity_that_keycloak_did_not_sign(people, anyone):
    people.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert anyone.sign_in().headers["location"] == "/?error=sign-in" and anyone.state()["person"] is None


def test_a_return_that_this_browser_did_not_ask(place, anyone):
    assert anyone.sign_in(state="of-another").headers["location"] == "/?error=sign-in"
    # The code of a sign-in that somebody else started, given to this browser.
    with Browser(place[2]) as other:
        address = re.search('href="(.+?)"', httpx.get(other.get("/sign-in/authenticate/").headers["location"]).text)
    assert address
    assert anyone.get(address[1].replace("&amp;", "&")).headers["location"] == "/?error=sign-in"
    assert anyone.state()["person"] is None


@pytest.mark.parametrize("back", ["https://evil.example/", "//evil.example/", "/\\evil.example", "javascript:alert(1)"])
def test_the_return_is_only_to_this_site(anyone, back):
    assert anyone.sign_in(back).headers["location"] == "/"


def test_a_disabled_account_stops_counting(people, eva):
    eva.change("POST", "/frame/keys", {"key": KEY})
    token = eva.page_token(PROJECT).json()["token"]
    for given in people.access.values():
        given["until"] = 0
    people.enabled = False
    assert httpx.post(f"{eva.url}{PAGE_API}", json={"text": "Hola"}, headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert eva.state()["projects"] == []                                        # and the session ends when Keycloak does not renew


def test_keycloak_down_is_not_a_disabled_account(people, anyone):
    eva, people.lasts = anyone, 1
    eva.sign_in()
    people.down.add("keycloak")
    assert eva.get("/frame/state").status_code == 503
    people.down.clear()
    assert eva.state()["person"]


# -- Who pays -------------------------------------------------------------------------------------------------------------

def test_a_person_gives_their_keys(place, eva):
    people, folder, _ = place
    given = eva.change("POST", "/frame/keys", {"key": f" {KEY}\n"})
    assert given.json().items() >= {"id": PROJECT, "name": "Humanidades", "personal": False, "limit": None, "refusal": ""}.items()
    personal = eva.change("POST", "/frame/keys", {"key": KEY_PERSONAL}).json()
    assert personal["personal"] and personal["name"] == "Proyecto personal"
    answer = eva.get("/frame/state")
    assert [p["name"] for p in answer.json()["projects"]] == ["Humanidades", "Proyecto personal"]
    assert not any(secret in answer.text for secret in SECRETS)                 # never shown again…
    kept = content_of(folder)
    assert not [s for s in SECRETS if s.encode() in kept]                       # …nor kept as it is, nor logged
    assert eva.change("DELETE", f"/frame/keys/{PROJECT}").status_code == 200
    assert [p["name"] for p in eva.state()["projects"]] == ["Proyecto personal"]
    assert eva.page_token(PROJECT).json()["error"]["code"] == "no_project_key"


@pytest.mark.parametrize("key, change, status, code", [
    (KEY_OF_OTHER, None, 403, "key_of_another"),
    ("sk-of-nobody", None, 401, "invalid_api_key"),
    ("not a key", None, 401, "invalid_api_key"),
    (KEY, lambda p: p.keys[KEY].update(team_id=None), 403, "person_only"),
    (KEY, lambda p: p.team["metadata"].update(trusted_nodes=True), 403, "confidential_project"),
    (KEY, lambda p: p.down.add("litellm"), 503, "unavailable"),
])
def test_a_key_that_is_not_taken(people, eva, key, change, status, code):
    if change:
        change(people)
    refused = eva.change("POST", "/frame/keys", {"key": key})
    assert (refused.status_code, refused.json()["error"]["code"]) == (status, code)
    assert not eva.state()["projects"]


def test_a_revoked_key_is_forgotten_and_said_once(people, eva):
    eva.change("POST", "/frame/keys", {"key": KEY})
    people.down.add("litellm")
    assert eva.get("/frame/state").status_code == 503                           # it is not known: nothing is forgotten
    people.down.clear()
    assert len(eva.state()["projects"]) == 1
    kept = people.keys.pop(KEY)
    state = eva.state()
    assert (state["projects"], state["gone"]) == ([], ["Humanidades"])
    people.keys[KEY] = kept
    state = eva.state()
    assert (state["projects"], state["gone"]) == ([], [])


# -- The tokens of the pages, and the services ----------------------------------------------------------------------------

def test_a_page_asks_its_service_and_the_project_pays(people, eva):
    eva.change("POST", "/frame/keys", {"key": KEY})
    assert eva.page_token(TEAM).status_code == 200                         # by the name of its address
    given = eva.page_token(PROJECT).json()
    assert given["token_type"] == "Bearer" and 0 < given["expires_in"] <= 300
    own = {"Authorization": f"Bearer {given['token']}"}
    with httpx.Client(base_url=eva.url, headers=own) as page:              # without the cookies
        assert page.post(PAGE_API, json={"text": "Un texto."}, headers={"Origin": eva.url}).json()["summary"] == "Hola, Eva"
        assert people.asked[-1] == ("/v1/chat/completions", KEY)
        # Bound to its service, and to this site.
        assert page.post("/api/queve/v1/summary_now", json={"text": "Hola"}).status_code == 401
        assert page.post(PAGE_API, json={"text": "Hola"}, headers={"Origin": "https://evil.example"}).status_code == 401
        people.keys[KEY]["spent"] = True
        spent = page.post(PAGE_API, json={"text": "Hola"})
        assert (spent.status_code, spent.json()["error"]["type"]) == (422, "budget_exceeded")
        eva.change("DELETE", f"/frame/keys/{PROJECT}")
        assert page.post(PAGE_API, json={"text": "Hola"}).status_code == 401    # without its key, at once
    # A program still uses its key, and the session opens no service by itself.
    people.keys[KEY]["spent"] = False
    assert httpx.post(f"{eva.url}/api/queve/v1/summary_now", json={"text": "Hola"}, headers={"Authorization": f"Bearer {KEY}"}).status_code == 200
    assert eva.change("POST", PAGE_API, {"text": "Hola"}).status_code == 401


@pytest.mark.parametrize("project, service, status", [(PROJECT, "another", 404), ("0000000009", "summary_page", 401), ("", "", 404)])
def test_a_token_only_for_what_is_there(eva, project, service, status):
    eva.change("POST", "/frame/keys", {"key": KEY})
    found = eva.page_token(project, service)
    assert found.status_code == status, found.text


@pytest.mark.parametrize("method, path", [
    ("POST", "/frame/keys"), ("DELETE", f"/frame/keys/{PROJECT}"), ("POST", "/api/queve/v1/me/context-token"), ("POST", "/sign-out")])
def test_a_change_needs_a_session_and_its_page(anyone, eva, method, path):
    assert eva.request(method, path, json={}).status_code == 403                # without the token of CSRF
    assert eva.request(method, path, json={}, headers={"X-CSRFToken": eva.csrf(), "Origin": "https://evil.example"}).status_code == 403
    if path != "/sign-out":
        assert anyone.change(method, path, {"key": KEY, "project": PROJECT, "service": "summary_page"}).status_code == 401


def test_a_refusal_takes_the_whole_request(anyone):
    # Refused by its headers. If it is answered before its body comes, gunicorn may take that body for the next request.
    with socket.create_connection(("127.0.0.1", httpx.URL(anyone.url).port), timeout=1) as s:
        s.sendall(f"POST {PAGE_API} HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer x\r\nContent-Length: 2\r\n\r\n".encode())
        with pytest.raises(TimeoutError):
            s.recv(1)
        s.sendall(b"{}")
        assert s.recv(65536).startswith(b"HTTP/1.1 401 ")


def test_a_person_is_in_two_browsers(place, eva):
    with Browser(place[2]) as other:
        other.sign_in()
        assert eva.state()["person"] and other.state()["person"]


def test_what_is_not_here(anyone):
    # The calls back of the services are for the platform, which is in the process.
    assert anyone.get("/internal/summary_now/v1/hooks/events").status_code == 404
    assert anyone.get("/internal/v1/context").status_code == 404
    lacking = anyone.get("/api/queve/v1/prices")
    assert (lacking.status_code, lacking.json()["error"]["code"]) == (501, "capability_absent")
    page = anyone.get("/p/whatever/")
    assert page.status_code == 200 and "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.headers["x-frame-options"] == "DENY" and anyone.get("/health").status_code == 200


# -- The source of one person, and what stops the start -------------------------------------------------------------------

def test_the_only_person_enters_with_their_key(tmp_path):
    people = People()
    with serving(people) as people.url:
        port = free_port()
        people.keys[UPSTREAM_KEY] = {}
        environ = environ_of(tmp_path, people.url, SERVICES_URL=f"http://127.0.0.1:{port}", PORT=str(port))
        with start(tmp_path, environ) as url, Browser(url) as ana:
            assert ana.state() == {"sign_in": "password", "person": None}
            assert ana.change("POST", "/sign-in/password", {"password": "sk-another"}).status_code == 403
            assert ana.state()["person"] is None
            assert ana.change("POST", "/sign-in/password", {"password": PERSON_KEY}).status_code == 200
            state = ana.state()
            project = state["projects"][0]["id"]
            assert not state["gives_keys"] and len(state["projects"]) == 1
            assert ana.change("POST", "/frame/keys", {"key": KEY}).status_code == 404
            token = ana.page_token(project).json()["token"]
            assert ana.post(PAGE_API, json={"text": "Hola"}, headers={"Authorization": f"Bearer {token}"}).json()["summary"] == "Hola, Eva"
            assert people.asked[-1][1] == UPSTREAM_KEY
            assert ana.post("/sign-out", data={"csrfmiddlewaretoken": ana.csrf()}).headers["location"] == "/"
            assert ana.state()["person"] is None


@pytest.mark.parametrize("change, says", [
    ({"SERVICES_URL": "http://services.example"}, "SERVICES_URL"), ({"SERVICES_URL": "https://nano.example/services"}, "SERVICES_URL"),
    ({"SERVICES_URL": ""}, "SERVICES_URL"), ({"ADAPTER_SECRET": ""}, "ADAPTER_SECRET"),
    ({"ADAPTER_SOURCE": "nano"}, "ADAPTER_KEYCLOAK"), ({"QUEVE_SERVICES": "not_here"}, "not_here")])
def test_a_wrong_setting_stops_the_start(tmp_path, change, says):
    environ = environ_of(tmp_path, "http://127.0.0.1:9", SERVICES_URL="https://services.example") | change
    with pytest.raises(subprocess.CalledProcessError) as e:
        start(tmp_path, environ)
    assert says in e.value.stderr.decode()


def test_the_cookies_are_only_of_https(tmp_path):
    environ = environ_of(tmp_path, "http://127.0.0.1:9", SERVICES_URL="https://services.example")
    with start(tmp_path, environ) as url:
        page = httpx.get(url, headers={"Host": "services.example"})
        assert page.headers["set-cookie"].startswith("__Host-services_csrf=") and "Secure" in page.headers["set-cookie"]
        assert httpx.get(url, headers={"Host": "evil.example"}).status_code == 400


def test_the_settings_are_those_that_are_documented():
    names = re.compile(r"\b(?:SERVICES?|ADAPTER|QUEVE)_[A-Z_]+[A-Z]\b")
    documented = set(names.findall((CONTAINER / "env.example").read_text()))
    given = set(names.findall((CONTAINER / "compose.yaml").read_text())) | set(names.findall((CONTAINER / "Dockerfile").read_text()))
    read = set(names.findall("".join((CONTAINER / f"services_container/{name}").read_text() for name in ("settings.py", "offers.py", "jobs/work.py"))))
    # Those two, the settings give them to the conf.py of the services.
    assert documented <= given and read - {"QUEVE_MODELS", "SERVICE_DISPLAY_NAME"} <= documented | given
    assert SUBJECT not in (CONTAINER / "env.example").read_text()
    # Compose takes a «$» of this file as one of its variables, but within simple quotes.
    assert not re.findall(r"^#? ?[A-Z_]+=(?!').*\$[a-z].*$", (CONTAINER / "env.example").read_text(), re.M)


def test_what_the_frame_gets_is_in_the_language_of_each_person(anyone, eva):
    """Its own texts, and those of the manifests, each one with the catalogue of its service."""
    def seen(name: str) -> tuple[str, str, str]:
        eva.cookies.set("queve_language", name)
        page = eva.get("/").text
        return (page.split('<html lang="')[1][:2], page.split("<noscript>")[1].split("<")[0],
                next(s["name"] for s in eva.state()["services"] if s["id"] == "summary_now"))
    assert seen("en") == ("en", "This page needs JavaScript.", "Summarize by API")
    assert seen("es") == ("es", "Esta página necesita JavaScript.", "Resumir por API")
    refused = anyone.get("/frame/jobs", headers={"Accept-Language": "en"})
    assert refused.status_code == 401 and refused.json()["error"]["message"].startswith("You have not signed in")


def test_the_name_of_the_place_is_in_the_language_of_who_reads(anyone):
    assert "<title>AI services</title>" in anyone.get("/", headers={"accept-language": "en"}).text
    assert "<title>Servicios IA</title>" in anyone.get("/", headers={"accept-language": "es"}).text
