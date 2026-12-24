"""The own pages, used by one person."""

import re
from collections.abc import Callable

from .browser import Browser
from .conftest import Stack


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
