import base64
import html
import json
import re
import uuid
from collections.abc import Callable, Iterator
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from .conftest import Stack

CALLBACK = "http://component.example.org/callback"
REALM = "/auth/admin/realms/nano"
LOGIN_FORM = re.compile(r'<form[^>]*action="([^"]+)"')


@pytest.fixture(scope="module")
def keycloak(stack: Stack) -> Iterator[httpx2.Client]:
    """The administration API of Keycloak."""
    with httpx2.Client(base_url=stack.url("keycloak", 8080), timeout=30) as client:
        token = client.post(
            "/auth/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": "admin",
                "password": stack.secrets["KEYCLOAK_ADMIN_PASSWORD"],
            },
        ).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        yield client


@pytest.fixture
def component(keycloak: httpx2.Client) -> Callable[[], str]:
    """Register components that use the single sign-on."""

    def register() -> str:
        client_id = f"component-{uuid.uuid4()}"
        client = {"clientId": client_id, "publicClient": True, "redirectUris": [CALLBACK]}
        keycloak.post(f"{REALM}/clients", json=client).raise_for_status()
        return client_id

    return register


class Browser:
    def __init__(self, stack: Stack) -> None:
        self.stack = stack
        # As browsers do, accept secure cookies from the loopback interface without TLS.
        cookies = CookieJar(DefaultCookiePolicy(secure_protocols=("http", "https")))
        self.http = httpx2.Client(base_url=stack.url("caddy", 80), cookies=cookies, timeout=30)
        self.passwords_typed = 0

    def open(self, client_id: str, username: str) -> dict[str, Any]:
        """Open a component, sign in if asked to, and return the claims of the token."""
        response = self.http.get(
            "/auth/realms/nano/protocol/openid-connect/auth",
            params={
                "client_id": client_id,
                "redirect_uri": CALLBACK,
                "response_type": "code",
                "scope": "openid",
            },
        )
        for _ in range(10):
            location = response.headers.get("location", "")
            if location.startswith(CALLBACK):
                return self.token(client_id, parse_qs(urlsplit(location).query)["code"][0])
            if response.is_redirect:
                response = self.http.get(location)
                continue
            form = LOGIN_FORM.search(response.text)
            assert form, "Not a sign-in form"
            action = html.unescape(form[1])
            assert "/realms/organization/" in action, "Not the form of the external provider"
            self.passwords_typed += 1
            password = self.stack.secrets["DEV_USER_PASSWORD"]
            response = self.http.post(action, data={"username": username, "password": password})
        pytest.fail("Too many redirections")

    def token(self, client_id: str, code: str) -> dict[str, Any]:
        response = self.http.post(
            "/auth/realms/nano/protocol/openid-connect/token",
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "redirect_uri": CALLBACK,
                "code": code,
            },
        )
        payload = response.json()["access_token"].split(".")[1]
        claims: dict[str, Any] = json.loads(base64.urlsafe_b64decode(payload + "=="))
        return claims


def test_one_sign_in_for_every_component(stack: Stack, component: Callable[[], str]) -> None:
    browser = Browser(stack)
    first = browser.open(component(), "alice")
    assert first["email"] == "alice@example.org"
    assert browser.passwords_typed == 1
    second = browser.open(component(), "alice")
    assert second["sub"] == first["sub"]
    assert browser.passwords_typed == 1


def test_roles(stack: Stack, keycloak: httpx2.Client, component: Callable[[], str]) -> None:
    client_id = component()
    claims = Browser(stack).open(client_id, "bob")
    assert not {"admin", "viewer"} & set(claims["realm_access"]["roles"])

    role = keycloak.get(f"{REALM}/roles/admin").json()
    assert keycloak.get(f"{REALM}/roles/viewer").status_code == 200
    path = f"{REALM}/users/{claims['sub']}/role-mappings/realm"
    keycloak.post(path, json=[role]).raise_for_status()
    try:
        assert "admin" in Browser(stack).open(client_id, "bob")["realm_access"]["roles"]
    finally:
        keycloak.request("DELETE", path, json=[role]).raise_for_status()


@pytest.mark.parametrize(
    "path",
    [
        "/auth/",
        "/auth/admin/",
        "/auth/admin/master/console/",
        "/auth/admin/realms",
        "/auth/realms/master",
        "/auth/realms/master/protocol/openid-connect/token",
        "/auth/realms/%6Daster",
        "/auth/realms/nano/../master",
        "/auth//admin/realms",
        "/auth/health",
        "/auth/metrics",
    ],
)
def test_administration_is_not_public(public: httpx2.Client, path: str) -> None:
    assert public.get(path).status_code == 404
