"""People who sign in with a provider that is not Keycloak: Dex, that shares nothing with it."""

import html
import json
import re
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx2
import pytest

from .conftest import PROJECT, Keycloak, Stack
from .test_release import run

DEX = (
    "ghcr.io/dexidp/dex:v2.46.1"
    "@sha256:65b72ca0f4b0bf6d4ada84ec21da8851782563404ac7b8f926923d27ceced9ab"
)
NAME = "nano-other-provider-test"
EMAIL, PASSWORD = "dana@example.org", "a-password-of-dana"
HASH = "$2b$10$2oxK0X2zZi7zBfDVHfcDauL3oSs6mp9MKU0OFNAFwqe7pCXjY1uBG"
ISSUER = "http://dex:5556/dex"
FORM = re.compile(r'<form[^>]*action="([^"]+)"')
PROVIDER = "identity-provider/instances/organization"


def discover(address: str) -> dict[str, str]:
    deadline = time.monotonic() + 30
    while True:
        try:
            found: dict[str, str] = httpx2.get(address).raise_for_status().json()
        except httpx2.HTTPError:
            assert time.monotonic() < deadline, run("docker", "logs", NAME)
            time.sleep(0.5)
        else:
            return found


@pytest.fixture
def dex(stack: Stack, keycloak: Keycloak, tmp_path: Path) -> Iterator[str]:
    """The platform signs in with Dex, with what `nano init` reads from its discovery document."""
    before = keycloak.admin.get(PROVIDER).raise_for_status().json()
    # Keycloak does not show it, and asks for it again when the addresses change.
    before["config"]["clientSecret"] = stack.secrets["IDP_CLIENT_SECRET"]
    config = {
        "issuer": ISSUER,
        "storage": {"type": "memory"},
        "web": {"http": "0.0.0.0:5556"},
        "oauth2": {"skipApprovalScreen": True},
        "enablePasswordDB": True,
        "staticPasswords": [
            {"email": EMAIL, "hash": HASH, "username": "Dana Example", "userID": "dana-1"}
        ],
        "staticClients": [
            {
                "id": "queve-nano",
                "secret": "a-secret-of-dex",
                "name": "queve-nano",
                "redirectURIs": [f"{stack.base_url}/auth/realms/nano/broker/organization/endpoint"],
            }
        ],
    }
    (tmp_path / "dex.json").write_text(json.dumps(config), encoding="utf-8")
    try:
        run("docker", "run", "--detach", "--name", NAME, "--network", f"{PROJECT}_default",
            "--network-alias", "dex", "--publish", "127.0.0.1::5556",
            "--volume", f"{tmp_path}/dex.json:/dex.json:ro", DEX,
            "dex", "serve", "/dex.json")  # fmt: skip
        local = "http://" + run("docker", "port", NAME, "5556").strip()
        found = discover(f"{local}/dex/.well-known/openid-configuration")
        addresses = {
            "issuer": found["issuer"],
            # The browser reaches it by another name than the containers.
            "authorizationUrl": found["authorization_endpoint"].replace("http://dex:5556", local),
            "tokenUrl": found["token_endpoint"],
            "jwksUrl": found["jwks_uri"],
            "logoutUrl": found.get("end_session_endpoint", ""),
            "clientSecret": "a-secret-of-dex",
        }
        changed = {**before, "config": {**before["config"], **addresses}}
        keycloak.admin.put(PROVIDER, json=changed).raise_for_status()
        yield local
    finally:
        run("docker", "rm", "--force", NAME)
        Keycloak(stack).admin.put(PROVIDER, json=before).raise_for_status()


def test_sign_in_with_another_provider(stack: Stack, keycloak: Keycloak, dex: str) -> None:
    pages: list[str] = []
    with stack.client() as browser:
        address, answer = "/portal", browser.get("/portal")
        for _ in range(20):
            address = str(answer.url)
            if answer.is_redirect:
                answer = browser.get(urljoin(address, answer.headers["Location"]))
            elif address != f"{stack.base_url}/portal" and (form := FORM.search(answer.text)):
                assert address.startswith(dex), f"A page of the platform asks something: {address}"
                pages.append(address)
                action = urljoin(address, html.unescape(form[1]))
                answer = browser.post(action, data={"login": EMAIL, "password": PASSWORD})
            else:
                break
        assert address == f"{stack.base_url}/portal", answer.text[:2000]
        assert "Dana Example" in answer.text
        assert "personal-" in answer.text
        assert len(pages) == 1
    found: list[dict[str, Any]] = keycloak.admin.get("users", params={"email": EMAIL}).json()
    assert [person["email"] for person in found] == [EMAIL]
