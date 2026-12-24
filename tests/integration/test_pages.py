"""The own pages, used by one person."""

import re
from collections.abc import Callable

import httpx2

from .browser import Browser
from .conftest import Stack, chat


def enter(stack: Stack, username: str) -> Browser:
    browser = Browser(stack, username)
    callback = f"{stack.base_url}/portal/callback"
    arrival = browser.open("/portal", callback)
    answer = browser.http.get(arrival)
    assert (answer.status_code, answer.headers["Location"]) == (303, "/portal")
    return browser


def test_sign_in_language_and_sign_out(stack: Stack) -> None:
    with enter(stack, "bob") as bob:
        page = bob.http.get("/portal", headers={"Accept-Language": "es"})
        assert page.status_code == 200
        assert "Proyecto personal" in page.text
        assert re.search(r"\d,\d / 5,0", page.text)
        assert page.headers["Cache-Control"] == "no-store"
        origin = {"Origin": stack.base_url}
        bob.http.post("/portal/language", data={"language": "en"}, headers=origin)
        page = bob.http.get("/portal", headers={"Accept-Language": "es"})
        assert "Personal project" in page.text

        answer = bob.http.post("/portal/sign-out", headers=origin)
        assert "/auth/realms/nano/protocol/openid-connect/logout" in answer.headers["Location"]
        # Keycloak also signs out of the provider of the organization.
        while answer.is_redirect and answer.headers["Location"] != f"{stack.base_url}/":
            answer = bob.http.get(answer.headers["Location"])
        assert answer.is_redirect, "The sign-out needs a confirmation"
        assert bob.http.get("/portal").status_code == 303
    logs = stack.compose("logs", "nano")
    assert "/portal/callback" in logs
    assert "code=" not in logs


def test_only_own_projects(
    stack: Stack,
    name: str,
    nano: Callable[..., str],
) -> None:
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
        page = alice.http.get("/portal", headers={"Accept-Language": "en"}).text
        assert f'href="/portal/projects/{name}"' in page
        assert "Owner" in page
        assert alice.http.get(f"/portal/projects/{name}").status_code == 200
        personal = re.search(r"/portal/projects/personal-[\w-]+", page)
        assert personal
        assert name not in bob.http.get("/portal").text
        for path in (f"/portal/projects/{name}", personal[0], "/portal/projects/nothing"):
            assert bob.http.get(path).status_code == 404


def personal(browser: Browser) -> str:
    """The address of their personal project."""
    found = re.search(r"/portal/projects/personal-[\w-]+", browser.http.get("/portal").text)
    assert found
    return found[0]


def test_keys(stack: Stack, admin: httpx2.Client, public: httpx2.Client) -> None:
    origin = {"Origin": stack.base_url, "Accept-Language": "en"}
    form = {"name": "<b>Laptop", "days": "30"}
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        project = personal(alice)
        page = alice.http.post(f"{project}/keys", data=form, headers=origin)
        assert page.status_code == 200
        secret = re.search(r'id="secret">(sk-[\w-]+)<', page.text)
        assert secret
        assert "<b>Laptop" not in page.text.replace("<b>&lt;b&gt;", "")
        assert chat(public, secret[1], "Hello").status_code == 200

        page = alice.http.get(project, headers=origin)
        assert secret[1] not in page.text
        # There may be others, from previous runs.
        row = page.text.partition(f"sk-...{secret[1][-4:]}")[2]
        address = re.search(rf"{project}/keys/\w+", row)
        assert address
        token = address[0].rpartition("/")[2]
        # Neither the keys nor the projects of others.
        assert bob.http.post(f"{project}/keys", data=form, headers=origin).status_code == 404
        assert bob.http.post(address[0], headers=origin).status_code == 404
        own = f"{personal(bob)}/keys/{token}"
        assert bob.http.post(own, headers=origin).status_code == 404
        # Nor the form of another site, or a key without a name or for ever.
        assert alice.http.post(address[0]).status_code == 403
        for wrong in ({"name": " "}, {"days": "9999"}):
            answer = alice.http.post(f"{project}/keys", data=form | wrong, headers=origin)
            assert answer.status_code == 422

        # The key of the chat is not theirs to revoke.
        person = project.rpartition("personal-")[2]
        info = admin.get("/user/info", params={"user_id": person}).raise_for_status().json()
        chat_key = next(key["token"] for key in info["keys"] if key["metadata"].get("chat"))
        assert chat_key not in page.text
        answer = alice.http.post(f"{project}/keys/{chat_key}", headers=origin)
        assert answer.status_code == 404
        # No temporary key is left.
        assert not any(key["metadata"].get("temporary") for key in info["keys"])

        assert chat(public, secret[1], "Hello").status_code == 200
        assert "&lt;b&gt;Laptop" in alice.http.get(address[0]).text
        assert alice.http.post(address[0], headers=origin).status_code == 303
        assert chat(public, secret[1], "Hello").status_code == 401
    assert secret[1] not in stack.compose("logs", "nano", "caddy")
