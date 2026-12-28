import base64
import json
import re
import uuid
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from .browser import Browser
from .conftest import Stack

CALLBACK = "http://component.example.org/callback"
REALM = "/auth/admin/realms/nano"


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


def claims(browser: Browser, client_id: str) -> dict[str, Any]:
    """Open a component and return the claims of the token that it receives."""
    request = {
        "client_id": client_id,
        "redirect_uri": CALLBACK,
        "response_type": "code",
        "scope": "openid",
    }
    protocol = "/auth/realms/nano/protocol/openid-connect"
    arrival = browser.open(f"{protocol}/auth", CALLBACK, request)
    data = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "redirect_uri": CALLBACK,
        "code": parse_qs(urlsplit(arrival).query)["code"][0],
    }
    token = browser.http.post(f"{protocol}/token", data=data).json()["access_token"]
    payload: dict[str, Any] = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    return payload


def test_one_sign_in_for_every_component(stack: Stack, component: Callable[[], str]) -> None:
    browser = Browser(stack, "alice")
    first = claims(browser, component())
    assert first["email"] == "alice@example.org"
    assert browser.passwords_typed == 1
    second = claims(browser, component())
    assert second["sub"] == first["sub"]
    assert browser.passwords_typed == 1


def test_roles(stack: Stack, keycloak: httpx2.Client, component: Callable[[], str]) -> None:
    client_id = component()
    token = claims(Browser(stack, "bob"), client_id)
    assert not {"admin", "viewer"} & set(token["realm_access"]["roles"])

    role = keycloak.get(f"{REALM}/roles/admin").json()
    assert keycloak.get(f"{REALM}/roles/viewer").status_code == 200
    path = f"{REALM}/users/{token['sub']}/role-mappings/realm"
    keycloak.post(path, json=[role]).raise_for_status()
    try:
        assert "admin" in claims(Browser(stack, "bob"), client_id)["realm_access"]["roles"]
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


def test_the_administrators_sign_in_where_the_console_is(stack: Stack) -> None:
    """The public address does not have their realm: with it, the console stays blank."""
    page = httpx2.get(f"{stack.url('keycloak', 8080)}/auth/admin/master/console/").text
    (address,) = re.findall(r'"authServerUrl": "([^"]+)"', page)
    assert address.startswith("http://127.0.0.1:")
    assert not address.startswith(stack.base_url)
