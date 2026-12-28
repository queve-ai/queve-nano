"""Sign-in of the own pages with Keycloak (OpenID Connect), and the session in a cookie."""

import base64
import hashlib
import json
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx2
from cryptography.fernet import InvalidToken
from nano.crypto import cipher
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from nano_web import people
from nano_web.settings import Settings

HOME = "/portal"
CALLBACK = f"{HOME}/callback"
# After it Keycloak is asked again, which does not need the password while its own session
# lasts, and rejects whoever has been disabled.
SESSION, SESSION_SECONDS = "nano_session", 3600
SIGN_IN, SIGN_IN_SECONDS = "nano_sign_in", 600

Data = dict[str, Any]


class SignInError(Exception):
    """The answer of Keycloak is not the one expected."""


def write(response: Response, settings: Settings, name: str, data: Data, seconds: int) -> None:
    # The name is inside, so that a cookie does not work in the place of the other.
    text = json.dumps({**data, "cookie": name}).encode()
    value = cipher(settings.encryption_key).encrypt(text).decode()
    response.set_cookie(name, value, seconds, path=HOME, secure=True, httponly=True, samesite="lax")


def read(request: Request, name: str, seconds: int) -> Data | None:
    settings: Settings = request.app.state.settings
    try:
        text = cipher(settings.encryption_key).decrypt(request.cookies.get(name, ""), ttl=seconds)
    except InvalidToken:
        return None
    data: Data = json.loads(text)
    return data if data["cookie"] == name else None


def current(request: Request) -> Data | None:
    return read(request, SESSION, SESSION_SECONDS)


def start(request: Request) -> Response:
    """Send the person to Keycloak, and later back to the page that they wanted."""
    settings: Settings = request.app.state.settings
    data = {name: secrets.token_urlsafe(32) for name in ("state", "nonce", "verifier")}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(data["verifier"].encode()).digest())
    options = {
        "client_id": "nano",
        "response_type": "code",
        "scope": "openid profile email",
        "redirect_uri": settings.base_url + CALLBACK,
        "state": data["state"],
        "nonce": data["nonce"],
        "code_challenge": challenge.decode().rstrip("="),
        "code_challenge_method": "S256",
    }
    url = f"{settings.issuer}/protocol/openid-connect/auth?{urlencode(options)}"
    response = RedirectResponse(url, 303)
    write(response, settings, SIGN_IN, {**data, "page": request.url.path}, SIGN_IN_SECONDS)
    return response


def check_claims(claims: Data, issuer: str, nonce: str) -> None:
    """The signature is not checked: the token comes directly from Keycloak, not the browser.

    OpenID Connect Core 1.0, 3.1.3.7, allows it.
    """
    audience = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
    if (
        claims["iss"] != issuer
        or "nano" not in audience
        or claims["exp"] < time.time()
        or not secrets.compare_digest(claims.get("nonce", ""), nonce)
    ):
        raise SignInError("the token is not for this sign-in")


async def finish(request: Request) -> tuple[people.Person, Response]:
    """Who has signed in, and the way to the page that they wanted."""
    settings: Settings = request.app.state.settings
    started = read(request, SIGN_IN, SIGN_IN_SECONDS)
    state, code = request.query_params.get("state", ""), request.query_params.get("code")
    if not started or not code or not secrets.compare_digest(started["state"], state):
        raise SignInError("it was not started in this browser, or it took too long")
    async with httpx2.AsyncClient(timeout=30) as client:
        answer = await client.post(
            f"{settings.identity_url}/realms/nano/protocol/openid-connect/token",
            data={
                "grant_type": "authorization_code",
                "client_id": "nano",
                "client_secret": settings.identity_secret,
                "code": code,
                "code_verifier": started["verifier"],
                "redirect_uri": settings.base_url + CALLBACK,
            },
        )
    if not answer.is_success:
        raise SignInError(f"Keycloak answered {answer.status_code}")
    token = answer.json()["id_token"]
    payload = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    check_claims(claims, settings.issuer, started["nonce"])

    person = people.Person(claims["sub"], claims.get("email", "").lower(), enabled=True)
    data = {
        "id": person.id,
        "email": person.email,
        "name": claims.get("name") or person.email,
        "token": token,
    }
    response = RedirectResponse(started["page"], 303)
    response.delete_cookie(SIGN_IN, path=HOME)
    write(response, settings, SESSION, data, SESSION_SECONDS)
    return person, response


def end(request: Request) -> Response:
    """Sign out also of Keycloak. Otherwise, the next visit would sign in again by itself."""
    settings: Settings = request.app.state.settings
    data = current(request)
    options = {"client_id": "nano", "post_logout_redirect_uri": f"{settings.base_url}/"}
    if data:
        options["id_token_hint"] = data["token"]
    url = f"{settings.issuer}/protocol/openid-connect/logout?{urlencode(options)}"
    response = RedirectResponse(url, 303)
    response.delete_cookie(SESSION, path=HOME)
    return response
