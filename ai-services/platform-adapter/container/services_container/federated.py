"""The application of a service that has its own sign-in and its own pages (federated-identity@1): LibreChat, for the chat
(docs/design/platform-adapter.md, 6). What queve does in its Governance (portal/identity/) and in its door, for this container:

    /oauth/<service>/…              the provider of OpenID Connect of the application, whose users are the identities of identities.py:
                                    one for each person in each project
    /applications/<service>/gate    the proxy asks it before each request of a person to the application (chat_setup.py)
    /v1/<path>                      the models for the application, which says with each request for which of its users

Nothing of the application is believed about who pays: it names an identity that this container gave, and its person must be able to
pay with that project now, with a sign-in that has not ended."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import time
from functools import cache
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core import signing
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseBase, HttpResponseRedirect, JsonResponse, StreamingHttpResponse
from django.utils.html import escape
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from queve_common.texts import language, texts_of
from queve_service.capabilities import manifest_of
from queve_service.errors import QueveError, Unavailable

import adapter as adapters
import sources

from . import platform, signin, texts, tokens

t = texts_of(__file__)

SECONDS = 60                    # of a code; ACCESS, of what the application asks with it, and of the token of identity
ACCESS = 300
PROJECT = f"({sources.ID_PATTERN})"
MARKS = "federated"             # in the session: the projects in which it has entered each application
KNOWN = 5                       # seconds in which a project of a person is not asked again for the next request of the same page


# -- The applications of the services of this container ------------------------------------------------------------------------------

@cache
def clients() -> dict[str, dict]:
    """{service: its [federated_identity]}."""
    return {app: manifest["federated_identity"] for app in settings.HOSTED_SERVICES if (manifest := manifest_of(app)).get("federated_identity")}


def _secret(service: str, name: str) -> str:
    """CHAT_OIDC_SECRET, of its client; CHAT_GATEWAY_KEY, with which it asks the models."""
    return os.environ.get(f"{service.upper()}_{name}", "").strip()


def _same(given: str, wanted: str) -> bool:
    return bool(given and wanted) and hmac.compare_digest(given.encode(), wanted.encode())


def of_an_application(view):
    def inner(request, service: str, *args, **kwargs):
        if service not in clients():
            return HttpResponse(status=404)
        return view(request, service, *args, **kwargs)
    return inner


def _returns(service: str, with_project: bool) -> list[str]:
    return [path for path in clients()[service]["redirect_paths"] if ("{project}" in path) is with_project]


def _project_of(service: str, address: str) -> str:
    """The project of an address to which the application comes back: the only ones to which a code goes. "" of any other."""
    if address.startswith(settings.SERVICES_URL + "/"):
        for path in _returns(service, True):
            before, after = map(re.escape, path.split("{project}"))
            if found := re.fullmatch(before + PROJECT + after, address.removeprefix(settings.SERVICES_URL)):
                return found[1]
    return ""


# -- The provider -------------------------------------------------------------------------------------------------------------------------

@cache
def _key() -> ec.EllipticCurvePrivateKey:
    """Always the same with the same secret, so there is nothing to keep."""
    curve = ec.SECP256R1()
    number = int.from_bytes(hmac.new(settings.SECRET_KEY.encode(), b"federated-identity", hashlib.sha512).digest())
    return ec.derive_private_key(number % (curve.group_order - 1) + 1, curve)


@cache
def _public() -> dict:
    found = {name: value for name, value in jwt.algorithms.ECAlgorithm.to_jwk(_key().public_key(), as_dict=True).items() if name in ("kty", "crv", "x", "y")}
    return {**found, "alg": "ES256", "use": "sig", "kid": hashlib.sha256(found["x"].encode()).hexdigest()[:16]}


@require_GET
@of_an_application
def discovery(request, service: str):
    # The browser goes to the public address; the application, which cannot reach it always, to that of its network.
    issuer, inside = f"{settings.SERVICES_URL}/oauth/{service}", f"{settings.APPLICATIONS_INSIDE}/oauth/{service}"
    return JsonResponse({
        "issuer": issuer, "authorization_endpoint": f"{issuer}/authorize", "token_endpoint": f"{inside}/token",
        "userinfo_endpoint": f"{inside}/userinfo", "jwks_uri": f"{inside}/jwks", "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"], "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["ES256"], "scopes_supported": ["openid", "profile", "email"],
        "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic"], "code_challenge_methods_supported": ["S256"],
        "claims_supported": ["sub", "email", "email_verified", "name", "preferred_username"]})


@require_GET
@of_an_application
def jwks(request, service: str):
    return JsonResponse({"keys": [_public()]})


@never_cache
@require_GET
@xframe_options_sameorigin
@of_an_application
def authorize(request, service: str):
    asked = request.GET
    back = asked.get("redirect_uri", "")
    project = _project_of(service, back)
    if asked.get("client_id") != service or not project:
        return HttpResponseBadRequest(t("The client or the return address is not valid."))

    def goes_back(**said) -> HttpResponse:
        if asked.get("state"):
            said["state"] = asked["state"]
        return HttpResponseRedirect(f"{back}?{urlencode(said)}")

    if asked.get("response_type") != "code" or asked.get("code_challenge_method") != "S256" or not asked.get("code_challenge"):
        return goes_back(error="invalid_request")
    try:
        who = _who(request, service, project)
    except QueveError as e:
        return _to_the_page(service, project) if e.status == 401 else _says(e.message, e.status)
    except httpx.HTTPError:
        return _says(Unavailable().message, 503)
    platform.adapter().note(service, who)
    identity = platform.identities().of(service, who)
    response = goes_back(code=signing.dumps({"service": service, "identity": identity.identity, "challenge": asked["code_challenge"],
                                             "nonce": asked.get("nonce", ""), "back": back}, salt="federated.code"))
    _mark(request, service, project)
    # What the application kept in this browser may be of who signed in before: it goes with the mark that lets this person in.
    for name in ("refreshToken", "token_provider"):
        response.set_cookie(name, "", max_age=0, path=f"/p/{project}/{service}/app/", secure=settings.SECURE, httponly=True, samesite="Strict")
    return response


def _credential(request, service: str) -> str:
    """The secret that a client gives, by either of the two ways."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return request.POST.get("client_secret", "") if request.POST.get("client_id") == service else ""
    try:
        client, _, secret = base64.b64decode(header[6:]).decode().partition(":")
    except ValueError:
        return ""
    return secret if client == service else ""


def _wrong(error: str, status: int = 400) -> HttpResponse:
    return JsonResponse({"error": error}, status=status)


def _read(value: str, salt: str, seconds: int, service: str) -> dict:
    try:
        found = signing.loads(value, salt=salt, max_age=seconds)
    except signing.BadSignature:
        return {}
    return found if found["service"] == service else {}


@csrf_exempt
@never_cache
@require_POST
@of_an_application
def token(request, service: str):
    if not _same(_credential(request, service), _secret(service, "OIDC_SECRET")):
        return _wrong("invalid_client", 401)
    if request.POST.get("grant_type") != "authorization_code":
        return _wrong("unsupported_grant_type")
    code = _read(request.POST.get("code", ""), "federated.code", SECONDS, service)
    # LibreChat says the address of return that it knows, without the project, which the proxy put in it.
    known = [code.get("back"), *(settings.SERVICES_URL + path for path in _returns(service, False))]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(request.POST.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
    identity = platform.identities().find(service, code["identity"]) if code else None
    if identity is None or request.POST.get("redirect_uri") not in known or not _same(challenge, code["challenge"]):
        return _wrong("invalid_grant")
    now = int(time.time())
    claims = {"iss": f"{settings.SERVICES_URL}/oauth/{service}", "aud": service, "iat": now, "exp": now + ACCESS, **identity.claims(),
              **({"nonce": code["nonce"]} if code["nonce"] else {})}
    return JsonResponse({"token_type": "Bearer", "expires_in": ACCESS,
                         "access_token": signing.dumps({"service": service, "identity": identity.identity}, salt="federated.access"),
                         "id_token": jwt.encode(claims, _key(), "ES256", headers={"kid": _public()["kid"]})})


@csrf_exempt
@never_cache
@of_an_application
def userinfo(request, service: str):
    said = _read(adapters.bearer(request.headers.get("Authorization", "")), "federated.access", ACCESS, service)
    identity = platform.identities().find(service, said["identity"]) if said else None
    return JsonResponse(identity.claims()) if identity else _wrong("invalid_token", 401)


# -- Who is in the application ---------------------------------------------------------------------------------------------------------------

_known: dict[tuple[str, str, str], tuple[float, sources.Who]] = {}
_locks = tokens.Locks()


def _who(request, service: str, project: str) -> sources.Who:
    """The person of the session in a project, who may use the service in it now. A page of the application asks many things at once,
    and one question to the platform does for all of them."""
    user = signin.person(request)
    about = (user.username, service, project)
    with _locks.of(*about):
        until, who = _known.get(about, (0.0, None))
        if who is None or until < time.monotonic():
            _known.pop(about, None)
            with signin.ending(request):
                who = platform.adapter().usable_in(service, platform.who_pays().who(user.username, project))
            for old in [key for key, (ends, _) in list(_known.items()) if ends < time.monotonic()]:
                _known.pop(old, None)
            _known[about] = (time.monotonic() + KNOWN, who)
    return who


def _mark(request, service: str, project: str) -> None:
    marks = request.session.get(MARKS, {})
    request.session[MARKS] = {**marks, service: sorted({*marks.get(service, []), project})}


@never_cache
@xframe_options_sameorigin
@of_an_application
def gate(request, service: str):
    """204: the request goes on to the application. The session of the application is not enough: it lasts after the person leaves the
    project or signs out, and it stays in the browser for who comes next. So the person is looked at here, and must have entered the
    application, in that project, with this very sign-in."""
    path = urlsplit(request.headers.get("X-Application-Uri", "")).path
    found = re.match(f"/p/{PROJECT}/{re.escape(service)}/app(/.*)$", path)
    if found is None:
        return HttpResponse(status=404)
    project, inside = found[1], found[2]
    page = request.headers.get("Sec-Fetch-Dest") in ("document", "iframe")
    try:
        _who(request, service, project)
    except QueveError as e:
        if page:
            return _to_the_page(service, project) if e.status == 401 else _says(e.message, e.status)
        return e.response()
    except httpx.HTTPError:
        return Unavailable().response()
    if inside.startswith("/oauth/") or project in request.session.get(MARKS, {}).get(service, []):
        return HttpResponse(status=204)
    if page:
        return HttpResponseRedirect(f"/p/{project}/{service}/app/oauth/openid")
    return tokens.signed_out().response()


OUT = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><title>{title}</title><link rel="stylesheet" href="/site/site.css">
<link rel="stylesheet" href="/static/portal.css"></head>
<body><main class="portal wrap"><p>{text}</p><p><a href="{url}" target="_top">{link}</a></p></main>{script}</body></html>"""


def _page(text: str, url: str, link: str, status: int, script: str = "") -> HttpResponse:
    response = HttpResponse(OUT.format(lang=language(), title=escape(settings.SERVICES_TITLE), text=escape(text), url=escape(url), link=escape(link),
                                       script=f"<script>{script}</script>" if script else ""), status=status)
    allowed = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    response["Content-Security-Policy"] = f"default-src 'self'; script-src 'sha256-{allowed}'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
    return response


def _to_the_page(service: str, project: str) -> HttpResponse:
    """The whole tab to the page of the service, which asks the person to sign in: Keycloak does not let itself be framed."""
    url = f"/p/{project}/{service}/"
    return _page(texts.SIGNED_OUT_INSIDE, url, texts.SIGN_IN_AGAIN, 401, f'window.top.location.href = "{url}";')


def _says(text: str, status: int) -> HttpResponse:
    return _page(text, "/", texts.TO_THE_PROJECTS, status)


# -- The models, for the application ------------------------------------------------------------------------------------------------------

@csrf_exempt
@never_cache
def models(request, rest: str):
    """The models with the key of the person for whom the application asks. Only from its network: what comes from outside goes through
    the proxy, which says so."""
    try:
        given = adapters.bearer(request.headers.get("Authorization", ""))
        service = next((name for name in clients() if _same(given, _secret(name, "GATEWAY_KEY"))), "")
        if not service or "X-Forwarded-For" in request.headers:
            raise QueveError(404, t("That route does not exist."), "not_found")
        return _paid(request, service, rest)
    except QueveError as e:
        return e.response()
    except httpx.HTTPError:
        return Unavailable().response()


def _paid(request, service: str, rest: str) -> HttpResponseBase:
    identity = platform.identities().find(service, request.headers.get("X-Queve-Identity", ""))
    if identity is None:
        # Nobody pays for somebody else: neither does the application for one that it does not name.
        raise QueveError(403, texts.NOBODY_PAYS, "identity_missing", type="permission_error")
    there = platform.adapter()
    who = there.usable_in(service, platform.who_pays().who(identity.subject, identity.project))
    credential, _ = there.vault.token({"service": service, "project": who.project, "subject": who.subject, "key": who.key, "page": True})
    lists = (request.method, rest) == ("GET", "models")
    headers = {"Authorization": f"Bearer {credential}", **{name: request.headers[name] for name in ("Content-Type", "Accept") if name in request.headers}}
    found = there.handle(httpx.Request(request.method, f"http://adapter{adapters.OPENAI}{rest}{'?for_service=true' if lists else ''}", headers=headers,
                                       content=request.body), service)
    if lists and found.status_code == 200:
        # Those that write, if the platform says what each one is.
        said = httpx.Response(200, content=b"".join(found.iter_bytes())).json()["data"]
        return JsonResponse({"object": "list", "data": [m for m in said if m.get("family", "llm") == "llm"]})
    response = StreamingHttpResponse(_pieces(found), status=found.status_code, content_type=found.headers.get("Content-Type", "application/json"))
    if "Retry-After" in found.headers:
        response["Retry-After"] = found.headers["Retry-After"]
    return response


def _pieces(found: httpx.Response):
    try:
        yield from found.iter_bytes()       # also what the adapter has already read: a refusal
    finally:
        found.close()
