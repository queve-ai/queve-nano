"""The container when queve-nano has registered it (payers.Applications): the projects and the keys of whoever signs in come from the
API of queve-nano for its applications, here a fake of it (people.py)."""

from __future__ import annotations

import contextlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from behind import SUBJECT, model
from people import CONTAINER, OTHER, Browser, People, container, content_of
from running import serving
from sources import project_id
from test_container import PAGE_API, free_port

HUMANITIES, PERSONAL = project_id("uid-of-humanities"), project_id("uid-of-personal-eva")


@pytest.fixture(scope="module")
def running(tmp_path_factory):
    people, folder, port = People(), tmp_path_factory.mktemp("container"), free_port()
    with serving(lambda request: people(request)) as people.url, \
            container(folder, people, port, ADAPTER_APPLICATIONS_URL=f"{people.url}/applications") as url:
        yield people, folder, url


@pytest.fixture
def place(running):
    people, folder, url = running
    people.__dict__.update({**People().__dict__, "url": people.url})
    people.project("humanities", "Humanidades", SUBJECT, OTHER, limit=1000.0, limit_remaining=250.5, limit_reset="2026-12-29T00:00:00+00:00")
    people.project("personal-eva", "eva@example.org", SUBJECT, personal=True)
    people.project("of-bruno", "Solo de Bruno", OTHER)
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


def summary(eva: Browser, token: str) -> httpx.Response:
    return httpx.post(f"{eva.url}{PAGE_API}", json={"text": "Un texto."}, headers={"Authorization": f"Bearer {token}"}, timeout=30)


def keys_end_in(folder, seconds: int) -> None:
    """The time passes for the keys that the container keeps."""
    with contextlib.closing(sqlite3.connect(folder / "service.sqlite3", isolation_level=None, timeout=20)) as db:
        db.execute("UPDATE services_container_personkey SET expires = strftime('%Y-%m-%d %H:%M:%f', 'now', ?)", (f"{seconds} seconds",))


# -- The projects -----------------------------------------------------------------------------------------------------------

def test_the_projects_come_with_the_person_and_one_pays(people, eva):
    state = eva.state()
    assert not state["gives_keys"] and [p["name"] for p in state["projects"]] == ["Humanidades", "Proyecto personal"]
    assert state["projects"][0] == {
        "id": HUMANITIES, "uid": "uid-of-humanities", "address": "humanities", "name": "Humanidades", "personal": False,
        "refusal": "", "lacking": {}, "withheld": [], "manages": True,
        "limit": {"limit": 1000.0, "limit_remaining": 250.5, "limit_reset": "2026-12-29T00:00:00+00:00"}}
    assert state["projects"][1]["personal"] and state["projects"][1]["limit"] is None
    assert not people.changes                                                   # a key is asked only when it is used
    token = eva.page_token(HUMANITIES).json()["token"]
    assert summary(eva, token).json()["summary"] == "Hola, Eva"
    paid = people.asked[-1][1]
    assert people.keys[paid] == {"user_id": SUBJECT, "team_id": "humanities"}
    assert summary(eva, token).status_code == 200 and people.asked[-1][1] == paid
    assert people.changes == [("PUT", "humanities")]                            # one, for all of its requests


def test_nothing_of_the_person_is_seen(place, eva):
    people, folder, _ = place
    people.lasts = 1
    eva.sign_in()
    seen = [eva.get("/frame/state"), eva.page_token(HUMANITIES)]
    assert summary(eva, seen[1].json()["token"]).status_code == 200
    given = [*people.access, *people.refresh, *(k for k in people.keys if k.startswith("sk-given-")), "secret-of-the-client"]
    assert len(given) > 5
    text = "".join(answer.text + str(answer.headers) for answer in seen) + str(dict(eva.cookies))
    kept = content_of(folder)       # the database and the log
    assert not [s for s in given if s in text or s.encode() in kept]


def test_a_project_of_another_person(people, eva):
    refused = eva.page_token(project_id("uid-of-of-bruno"))
    assert (refused.status_code, refused.json()["error"]["code"]) == (404, "project_not_found")
    assert eva.page_token("of-bruno").status_code == 404 and not people.changes


def test_a_project_by_the_name_in_its_address(people, eva):
    """That of the own pages of a service, also for who has not opened anything else: a link that somebody gave them."""
    token = eva.page_token("humanities").json()["token"]
    assert summary(eva, token).status_code == 200


def test_who_leaves_a_project_stops_at_once(people, eva):
    token = eva.page_token(HUMANITIES).json()["token"]
    people.projects[0]["members"] = (OTHER,)
    refused = summary(eva, token)
    assert (refused.status_code, refused.json()["error"]["code"]) == (404, "project_not_found")     # and no other project pays
    assert [p["id"] for p in eva.state()["projects"]] == [PERSONAL]


def test_a_project_made_again_with_the_same_name_is_not_that_one(people, eva):
    token = eva.page_token(HUMANITIES).json()["token"]
    people.projects[0]["uid"] = "another-one"
    assert summary(eva, token).status_code == eva.page_token(HUMANITIES).status_code == 404


def test_a_project_with_sensitive_data(people, eva):
    people.projects[0]["trusted_nodes"] = True
    assert "confidencial" in eva.state()["projects"][0]["refusal"]              # it is said, not hidden
    assert eva.page_token(HUMANITIES).json()["error"]["code"] == "confidential_project" and not people.changes


def test_a_consumer_only_uses_what_the_owners_have_chosen(people, eva):
    """Neither by its page nor by its address nor by the API, and from that moment. An owner uses all of it."""
    project = people.projects[0]
    token = eva.page_token(HUMANITIES).json()["token"]
    project["services"] = []
    assert summary(eva, token).status_code == 200 and eva.state()["projects"][0]["withheld"] == []       # Eva is its owner

    project["members"] = ("another", *project["members"])
    said = eva.state()["projects"][0]
    assert sorted(said["withheld"]) == ["summary_now", "summary_page"] and "solo sus propietarios" in said["lacking"]["summary_page"]
    assert eva.page_token(HUMANITIES).status_code == summary(eva, token).status_code == 403
    project["services"] = ["summary_page"]
    assert summary(eva, token).status_code == 200 and eva.state()["projects"][0]["withheld"] == ["summary_now"]


@pytest.mark.parametrize("models, status", [(None, 200), (["llm", "another"], 200), (["another"], 200), ([], 403)])
def test_a_project_that_does_not_allow_the_model(people, eva, models, status):
    token = eva.page_token(HUMANITIES).json()["token"]
    people.projects[0]["models"] = models
    people.models = [model(name) for name in models or ["llm"]]
    lacking = eva.state()["projects"][0]["lacking"]
    given = eva.page_token(HUMANITIES)
    assert given.status_code == summary(eva, token).status_code == status
    if status == 403:
        assert given.json()["error"]["message"] == lacking["summary_page"]
        assert "«Humanidades» no permite usar «llm»" in lacking["summary_page"]
    else:
        assert "summary_page" not in lacking
        # Its person may choose the model: with only another one, that one, without asking.
        assert people.spent_on[-1] == ("another" if models == ["another"] else "llm")


# -- The tokens of the person ------------------------------------------------------------------------------------------------

def test_two_requests_renew_a_token_once(people, place):
    people.lasts = 1
    with Browser(place[2]) as eva:
        eva.sign_in()
        people.lasts = 300
        with ThreadPoolExecutor(8) as pool:                                     # each token of renewal counts only once
            states = list(pool.map(lambda _: httpx.get(f"{eva.url}/frame/state", cookies=dict(eva.cookies), timeout=30).json(), range(8)))
        assert all(s["person"] and len(s["projects"]) == 2 for s in states)
        assert people.changes == [("renew", "")]


def test_a_token_that_queve_nano_does_not_take_is_renewed_once(people, eva):
    for given in people.access.values():
        given["client"] = "another"
    assert eva.state()["person"] and people.changes == [("renew", "")]


def test_a_sign_in_that_keycloak_ends(people, eva):
    token = eva.page_token(HUMANITIES).json()["token"]
    people.refresh.clear()
    assert eva.state()["person"]                                                # its token still counts
    people.access.clear()
    assert summary(eva, token).status_code == 401
    assert eva.page_token(HUMANITIES).json()["error"]["code"] == "signed_out"
    assert eva.state() == {"sign_in": "keycloak", "person": None}               # no error: the page to sign in
    eva.sign_in()
    assert eva.state()["person"]


def test_a_disabled_account(people, eva):
    token = eva.page_token(HUMANITIES).json()["token"]
    people.enabled = False
    assert summary(eva, token).status_code == 401
    assert eva.state()["person"] is None


def test_what_fails_does_not_sign_out(people, place):
    people.lasts = 1
    with Browser(place[2]) as eva:
        eva.sign_in()
        for what in ("keycloak", "applications"):
            people.down = {what}
            assert eva.get("/frame/state").status_code == 503
        people.down = set()
        assert eva.state()["person"]


def test_a_wrong_credential_of_the_container_is_not_a_fault_of_the_person(people, eva, monkeypatch):
    monkeypatch.setattr(people, "on_applications", lambda *_: httpx.Response(401, json={"error": {"type": "invalid_application", "message": ""}}))
    assert eva.get("/frame/state").status_code == 503
    monkeypatch.undo()
    assert eva.state()["person"]


# -- The keys ------------------------------------------------------------------------------------------------------------------

def test_two_requests_ask_one_key(people, eva):
    token = eva.page_token(PERSONAL).json()["token"]
    people.changes.clear()
    people.keys.clear()                                                         # and the one that is kept no longer counts
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lambda _: summary(eva, token), range(8)))
    assert [f.status_code for f in found] == [200] * 8, [f.text for f in found]
    assert people.changes == [("PUT", "personal-eva")]


def test_a_key_is_asked_again_before_it_ends(place, eva):
    people, folder, _ = place
    token = eva.page_token(HUMANITIES).json()["token"]
    keys_end_in(folder, 50 * 60)
    people.down.add("applications")
    assert summary(eva, token).status_code == 503                               # the projects are asked there too
    people.down.clear()
    before = set(people.keys)
    assert summary(eva, token).status_code == 200
    assert people.asked[-1][1] not in before and people.changes == [("PUT", "humanities")] * 2


@pytest.mark.parametrize("left, status", [(50 * 60, 200), (5 * 60, 503)])
def test_a_key_that_cannot_be_asked_again_now(place, eva, monkeypatch, left, status):
    people, folder, _ = place
    token = eva.page_token(HUMANITIES).json()["token"]
    keys_end_in(folder, left)
    answer = people.on_applications
    monkeypatch.setattr(people, "on_applications", lambda request, rest: answer(request, rest) if not rest else httpx.Response(503))
    assert summary(eva, token).status_code == status


def test_a_model_that_also_refuses_another_key_is_said(people, eva, monkeypatch):
    token = eva.page_token(HUMANITIES).json()["token"]
    asked, behind = [], type(people).__call__

    def refuses(request):
        asked.append(request.headers["Authorization"])
        return httpx.Response(401, json={"error": {"message": f"{asked[-1]} may not"}})

    monkeypatch.setattr(type(people), "__call__", lambda self, request: refuses(request)
                        if request.url.path.startswith("/v1/") else behind(self, request))
    people.changes.clear()
    refused = summary(eva, token)
    assert refused.status_code == 400 and "sk-given-" not in refused.text
    assert len(set(asked)) == len(asked) == 2 and people.changes == [("PUT", "humanities")]      # once, and no more


def test_the_last_sign_out_takes_the_keys_back(people, place, eva):
    token = eva.page_token(HUMANITIES).json()["token"]
    with Browser(place[2]) as elsewhere:
        elsewhere.sign_in()
        elsewhere.post("/sign-out", data={"csrfmiddlewaretoken": elsewhere.csrf()})
        assert summary(eva, token).status_code == 200                           # she is still here
    assert eva.state()["person"]
    eva.post("/sign-out", data={"csrfmiddlewaretoken": eva.csrf()})
    assert people.changes[-1] == ("DELETE", "humanities") and not [k for k in people.keys if k.startswith("sk-given-")]
    assert summary(eva, token).status_code == 401


# -- The programs, and the projects that are gone --------------------------------------------------------------------------------

def test_a_program_with_its_own_key(people, eva):
    people.keys["sk-of-her-program"] = {"user_id": SUBJECT, "team_id": "humanities"}
    people.keys["sk-of-a-machine"] = {"user_id": None, "team_id": "humanities"}
    api = f"{eva.url}/api/queve/v1/summary_now"
    for key in ("sk-of-her-program", "sk-of-a-machine"):
        assert httpx.post(api, json={"text": "Hola"}, headers={"Authorization": f"Bearer {key}"}).status_code == 200
        assert people.asked[-1][1] == key
        del people.keys[key]
        assert httpx.post(api, json={"text": "Hola"}, headers={"Authorization": f"Bearer {key}"}).status_code == 401
    assert not people.changes                                                   # another key never takes the place of theirs
    # A token of the person is not a key, and a key does not open a page.
    for given in people.access:
        assert httpx.post(api, json={"text": "Hola"}, headers={"Authorization": f"Bearer {given}"}).status_code == 401


@pytest.mark.parametrize("path, body", [("/api/queve/v1/me/context-token", {"project": HUMANITIES, "service": "summary_page"}),
                                        ("/frame/keys", {"key": "sk-of-her-program"})])
def test_a_change_needs_its_page(eva, path, body):
    assert eva.post(path, json=body).status_code == 403
    assert eva.post(path, json=body, headers={"X-CSRFToken": eva.csrf(), "Origin": "https://evil.example"}).status_code == 403


def test_the_projects_that_are_gone(people, monkeypatch):
    django = pytest.importorskip("django.conf")
    monkeypatch.syspath_prepend(str(CONTAINER))
    given = {"APPLICATIONS_URL": f"{people.url}/applications", "OIDC_RP_CLIENT_ID": "adapter", "OIDC_RP_CLIENT_SECRET": "secret-of-the-client"}
    if not django.settings.configured:
        django.settings.configure()
    for name, value in given.items():
        monkeypatch.setattr(django.settings, name, value, raising=False)
    from services_container.payers import Applications

    people.gone = {"uid-of-one-that-was"}
    with httpx.Client() as client:
        payer = Applications(client, "s" * 40)
        assert payer.deleted([*(f"uid-{n}" for n in range(1500)), "uid-of-one-that-was"]) == ["uid-of-one-that-was"]
