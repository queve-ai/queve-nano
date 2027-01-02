import json
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
from nano.crypto import cipher
from nano_web import keys, pages, roles, session
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.testclient import TestClient

BASE = "https://ai.example.org"
SETTINGS = SimpleNamespace(
    base_url=BASE, issuer=f"{BASE}/auth/realms/nano", encryption_key="k", chat_secret="",
    services={},
)  # fmt: skip


@pytest.fixture
def client():
    app = Starlette(routes=pages.ROUTES)
    app.state.settings = SETTINGS
    return TestClient(app, base_url=BASE, follow_redirects=False)


def team(name, spend=0.0, **other):
    return {
        "team_id": name, "team_alias": name.title(), "metadata": {},
        "created_at": "2026-12-01T00:00:00Z",
        "spend": spend, "max_budget": 10.0, "budget_reset_at": "2026-12-28T00:00:00Z",
    } | other  # fmt: skip


def test_projects():
    keys = [
        {"team_id": "personal-ann", "metadata": {"chat": True}},
        {"team_id": "personal-ann", "metadata": None},
    ]
    info = {"teams": [], "keys": keys}
    personal = pages.describe(team("personal-ann", 25), info, None)
    assert (personal.personal, personal.keys, personal.percent, personal.left) == (True, 1, 100, 0)
    mine = roles.Mine(roles.Role.OWNER, can_have_keys=True, people=1)
    lab = pages.describe(team("lab", 7.99), info, mine)
    assert (lab.owner, lab.people, lab.percent, lab.near) == (True, 1, 79, False)


def test_without_session_it_goes_to_the_sign_in(client):
    answer = client.get("/portal/projects/lab")
    assert answer.status_code == 303
    assert answer.headers["Location"].startswith(SETTINGS.issuer)
    cookie = answer.headers["Set-Cookie"]
    assert all(word in cookie for word in ("HttpOnly", "Secure", "SameSite=lax"))


def test_a_cookie_of_the_sign_in_is_not_a_session(client):
    client.get("/portal")
    client.cookies.set("nano_session", client.cookies["nano_sign_in"], path="/portal")
    assert client.get("/portal").status_code == 303


def test_an_old_session_does_not_work(client):
    text = json.dumps({"cookie": "nano_session", "id": "ann"}).encode()
    old = cipher("k").encrypt_at_time(text, int(time.time()) - 3700).decode()
    client.cookies.set("nano_session", old, path="/portal")
    assert client.get("/portal").status_code == 303


def test_a_sign_in_of_another_browser_is_rejected(client):
    client.get("/portal")
    answer = client.get("/portal/callback?code=x&state=y", headers={"Accept-Language": "es"})
    assert answer.status_code == 400
    assert '<html lang="es">' in answer.text


@pytest.mark.parametrize(
    "change", [{"iss": "https://other"}, {"aud": "chat"}, {"exp": 1}, {"nonce": "other"}]
)
def test_claims(change):
    claims = {"iss": "i", "aud": "nano", "exp": time.time() + 60, "nonce": "n"}
    session.check_claims(claims, "i", "n")
    with pytest.raises(session.SignInError):
        session.check_claims(claims | change, "i", "n")


def test_the_forms_only_work_from_the_pages(client):
    for path in ("/portal/sign-out", "/portal/language"):
        for headers in ({}, {"Origin": "https://other.example"}):
            assert client.post(path, headers=headers).status_code == 403


def test_the_language_does_not_lead_to_another_site(client):
    for page in ("//other.example", "https://other.example", "/portal.other"):
        form = {"language": "es", "page": page}
        answer = client.post("/portal/language", data=form, headers={"Origin": BASE})
        assert answer.headers["Location"] == "/portal"
        assert "nano_language=es" in answer.headers["Set-Cookie"]


def test_the_static_files_are_served(client):
    for name in ("site.css", "page.js", "icons.svg", "fonts/OFL.txt"):
        assert client.get(f"/portal/static/{name}").status_code == 200


def test_each_project_leads_to_its_ai_services(client):
    """To everybody in it, also who cannot have keys. Without them installed, there is no link."""
    mine = roles.Mine(roles.Role.CONSUMER, can_have_keys=False, people=3)
    project = pages.describe(team("lab"), {"keys": []}, mine)
    other = pages.describe(team("lab", created_at="2027-01-01T00:00:00Z"), {"keys": []}, mine)
    assert project.uid != other.uid  # it is not the one that was deleted

    def page(project=project, **more):
        client.app.state.settings = SimpleNamespace(**vars(SETTINGS) | more)
        scope = {"type": "http", "app": client.app, "path": "/", "query_string": b"", "headers": []}
        values = {"person": {"name": "Bob", "email": "bob@example.org"}, "project": project}
        return pages.render(
            Request(scope), "project.html", secret=None, keys=[], periods=[], **values
        ).body.decode()

    address = "https://services.example.org"
    assert f'href="{address}/p/{project.uid}/?enter&amp;lang=en"' in page(
        services={"services": address}
    )
    assert "AI services" not in page()
    # The one that was created with an application has none.
    its = pages.describe(team("tutor"), {"keys": []}, replace(mine, application="tutor"))
    assert "AI services" not in page(its, services={"services": address})


def test_nobody_sees_the_keys_that_the_platform_uses_for_them():
    """The ones of the chat and of its services. The ones of other applications are seen."""

    def key(name, **metadata):
        return {
            "token": name, "key_name": name, "key_alias": name, "team_id": "lab",
            "metadata": metadata, "spend": 0, "expires": None, "blocked": False,
        }  # fmt: skip

    info = {"keys": [key("mine"), key("chat", chat=True), key("services", application="services"),
                     key("notes", application="notes")]}  # fmt: skip
    found = keys.read(info, "lab", {"services": "https://services.example.org"})
    assert [item.name for item in found] == ["mine", "notes"]
