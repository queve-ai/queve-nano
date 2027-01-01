"""What the frame of the pages asks (frontend/src/container/), with the session of the person and its CSRF token, and the page where
it runs, the same for everybody. A service sees neither: its page calls it with a token of context."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from functools import wraps
from urllib.parse import urlencode, urlsplit

import httpx
from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.urls import resolve
from django.utils.html import escape
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from mozilla_django_oidc.views import OIDCLogoutView

from queve_common.texts import language, texts_of
from queve_service import features
from queve_service.capabilities import manifest_of, said
from queve_service.errors import QueveError, Unavailable

import adapter as adapters

from . import availability, offers, platform, signin, texts

t = texts_of(__file__)

log = logging.getLogger("queve.services")

PAGE = """<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="icon" href="/branding/icon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/site/site.css">
  <link rel="stylesheet" href="/static/portal.css">
  <script src="/site/theme.js"></script>
  <script type="module" src="/static/container/container.js"></script>
</head>
<body>
<div id="queve-services" data-csrf="{csrf}" data-title="{title}"><noscript>{noscript}</noscript></div>
</body>
</html>
"""


def asked(method: str):
    """A question of the frame, answered in JSON, or with the file that it gives: its method, and its errors as those of the API."""
    def wrap(view):
        @never_cache
        @wraps(view)
        def inner(request, *args, **kwargs):
            try:
                if request.method != method:
                    raise QueveError(405, t("This route takes {0}.", method), "method_not_allowed")
                found = view(request, *args, **kwargs)
                return JsonResponse(found) if isinstance(found, dict) else found
            except QueveError as e:
                return e.response()
            except httpx.HTTPError as e:
                log.warning("what is behind does not answer: %s", type(e).__name__)
                return Unavailable().response()
        return inner
    return wrap


def _field(request, name: str) -> str:
    try:
        found = json.loads(request.body)[name]
    except (ValueError, KeyError, TypeError):
        found = None
    if not isinstance(found, str):
        raise QueveError(400, t("«{0}» is missing.", name), "invalid_request")
    return found.strip()


@never_cache
@require_GET
def page(request, rest: str = ""):
    response = HttpResponse(PAGE.format(lang=language(), title=escape(texts.title()), csrf=get_token(request), noscript=escape(texts.NEEDS_JAVASCRIPT)))
    # The form to leave goes on to Keycloak, which a browser takes as part of it.
    leaves = " {0.scheme}://{0.netloc}".format(urlsplit(settings.OIDC_ISSUER)) if settings.KEYCLOAK else ""
    response["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; "
                                           f"base-uri 'none'; frame-ancestors 'none'; form-action 'self'{leaves}")
    return response


def _own(service: str) -> str:
    """The address of the page that a service serves itself with its name («Documentos»), "" if it has none: the frame answers there."""
    return "" if resolve(f"/p/0000000001/{service}/").func is page else f"/p/:project/{service}/"


def _services() -> list[dict]:
    """What the services of this container offer, as their manifests say, with their pages as the shell of queve takes them. An application may
    give several: a page is of the one that it names (`service`), or of that whose name its address starts with, or else of the first one."""
    found = []
    for app in settings.HOSTED_SERVICES:
        manifest, offered = manifest_of(app), platform.offered(app)
        first = manifest["service"][0]["id"]
        names = [declared["id"] for declared in manifest["service"]]
        shown = [{"service": app, "offered": spec.get("service") or next((name for name in names if spec["path"].split("/")[0] == name), first),
                  "path": "/p/:project/" + re.sub(r"\{(\w+)\}", r":\1", spec["path"]), "title": said(app, spec["title"]), "element": spec["element"],
                  "script": f"/static/{spec['script']}", "styles": [], "attributes": spec.get("attributes", {}), "frame": spec.get("frame", "")}
                 for spec in manifest.get("page", []) if spec.get("script") and spec.get("scope", "project") == "project"
                 and ("feature" not in spec or features.enabled(spec["feature"]))]
        states = platform.availability()
        found += [{"id": name, "name": said(app, service["name"]), **_state(states.service(service)), "note": said(app, service.get("note", "")),
                   "waits": texts.WAITS if offers.waits(os.environ, adapters.needed_uses(service)) else "",
                   "pages": [p for p in shown if p["offered"] == name], "own": _own(name) if service.get("web") else ""}
                  for name, service in offered.items()]
        found += [{"id": name, "name": said(app, service["name"]), "note": said(app, service.get("note", "")), "waits": "", "pages": [], "own": "",
                   "state": availability.MISSING, "notice": texts.NOT_INSTALLED, "worse": []} for name, service in platform.missing(app).items()]
    return found


def _state(how: availability.State) -> dict:
    return {"state": how.state, "notice": how.notice, "worse": list(how.worse)}


def _project(who) -> dict:
    """A project of the person: what is left of its limit, and why it (`refusal`), or one of the services in it, cannot be used."""
    refusal = ""
    try:
        adapters.usable(who)
    except QueveError as e:
        refusal = e.message
    lacking = {name: why for app in settings.HOSTED_SERVICES for name, why in platform.adapter().refusals(app, who).items()}
    return {"id": who.project, "uid": who.uid, "address": who.address, "name": who.project_name or who.project, "personal": who.personal,
            "manages": who.owner and not who.personal, "limit": who.limit, "refusal": refusal, "lacking": lacking,
            # Not shown: its owners have not let its consumers use them.
            "withheld": [name for name in lacking if adapters.Adapter.withheld(name, who)]}


@asked("GET")
def state(request):
    """All that the frame shows: who has signed in, the projects that may pay and the services."""
    found = {"sign_in": "keycloak" if settings.KEYCLOAK else "password", "person": None}
    if not request.user.is_authenticated:
        return found
    who_pays = platform.who_pays()
    try:
        user = signin.person(request)
        with signin.ending(request):
            projects, gone = who_pays.projects(user.username)
    except QueveError as e:
        if e.code != "signed_out":
            raise
        return found
    return {**found, "person": {"name": user.get_full_name() or user.username}, "projects": [_project(who) for who in projects],
            "gone": gone, "gives_keys": who_pays.gives_keys, "keys_url": settings.SERVICES_KEYS_URL,
            "platform": {"projects": settings.SERVICES_PLATFORM_URL, "project": settings.SERVICES_PLATFORM_PROJECT_URL}, "services": _services(),
            "capabilities": platform.adapter().capabilities()}


@asked("POST")
def add_key(request):
    user = signin.person(request)
    return _project(platform.who_pays().add(user.username, _field(request, "key")))


@asked("DELETE")
def remove_key(request, project: str):
    platform.who_pays().remove(signin.person(request).username, project)
    return {}


@asked("POST")
def context_token(request):
    user = signin.person(request)
    with signin.ending(request):
        token, until = platform.adapter().page_token(user.username, _field(request, "project"), _field(request, "service"))
    return {"token": token, "token_type": "Bearer", "expires_in": round(until - time.time())}


@asked("POST")
def password(request):
    """The sign-in of the only person of the source fixed: their key is the password, so that nobody enters just for reaching
    the port."""
    try:
        who = platform.adapter().source.who(_field(request, "password"))
    except QueveError:
        raise QueveError(403, texts.WRONG_PASSWORD, "wrong_password") from None
    user, made = User.objects.get_or_create(username=who.subject)
    user.first_name = who.name[:150]
    if made:
        user.set_unusable_password()            # as in signin.Keycloak
    user.save()
    login(request, user)
    return {}


@require_GET
def to_sign_in(request):
    """With Keycloak, its sign-in, which comes back to the page; the password, in the first page."""
    where = "/sign-in/authenticate/?" + urlencode({"next": request.GET.get("next", "/")}) if settings.KEYCLOAK else "/"
    return HttpResponseRedirect(where)


@require_POST
def sign_out(request):
    if request.user.is_authenticated:
        platform.who_pays().leave(request.session, request.user.username)
    return OIDCLogoutView.as_view()(request)


@csrf_exempt
def lacking(request, rest: str):
    """What no service answers of the API of the platform (its jobs, its prices…): the adapter says that it lacks it. Nothing of
    the request but its address."""
    found = platform.adapter().handle(httpx.Request(request.method, f"http://adapter{request.path}"))
    return HttpResponse(found.read(), status=found.status_code, content_type=found.headers.get("Content-Type", ""))
