"""The API between services in the SDK (docs/service-development-guide.md, 13.6; docs/design/software-architecture.md,
2.18): what a service offers to the others, under /internal/<service>/v1/api/ (the proxy never lets /internal/
through), and how another one asks it, on behalf of the person of its context or of its process. A service never
imports another one: it asks its API (and hears of its changes by its events).

Offering it, in the service that has it (its internal.py lists service.peer_urls()):

    @service.peer_route("plugins", callers=("chat",))           GET, by default; methods=("POST",)…
    def plugins(request, call):                                  call: PeerCall (who calls; their context, if any)
        return {...}                                             its JSON (a dict or a list), or a QueveError

Asking it, in the service that uses it (`uses = ["service:agentplugins"]` in its [[service]] of the manifest):

    agentplugins = service.peer("agentplugins")
    agentplugins.get("plugins", params={"project": ids})         as its process
    agentplugins.get("plugins", ctx=ctx)                         on behalf of the person of ctx: their delegated token

**How it travels:** in this process if the other service runs here (the services host runs them all: its view,
called without the network), or else to portal-internal (`internal` of the connection), which serves the API of the
services that the portal runs; with the double (its tests, alone or installed), to the double, which answers what
the test programs (`queve.peer(...)`), even if the other service is installed in the same process. Always
with the credential of the process (X-Queve-Service-Token, which the other one checks) and the name of the service that
calls (X-Queve-Service); with `ctx`, also `Authorization: Bearer <delegated token>`, which the other one turns into the
context of that person (queve: POST /internal/v1/context), as for a request of the person. **Each process has its
own credential** (step 7 of the plan): a route takes the credential of its own process (a service of the same process,
or queve, which knows them all) and, in the process of the Governance (SERVICES_PEER_CHECK of its settings), that of
another process only for a service that it runs (projects/process.py, peer_caller): who calls is who it says, within
the trust of a process.

What the other one refuses (4xx) is Refused, with its status and its error; if it does not answer or fails, Unavailable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import wraps
from typing import TYPE_CHECKING
from urllib.parse import urlencode

from queve_common.texts import texts_of

from .connection import SERVICE, TOKEN, refused_of
from .errors import QueveError, Refused, Unavailable

if TYPE_CHECKING:
    from django.http import HttpRequest

    from .context import Context

t = texts_of(__file__)

PREFIX = "/internal/{service}/v1/api/"
USE = "service:"


def address(service: str, path: str) -> str:
    return PREFIX.format(service=service) + path.lstrip("/")


@dataclass
class PeerCall:
    """A call of another service to a route of this one's API: who calls (`caller`, the name of its service), whether it
    calls on behalf of a person (`on_behalf`: it sent their delegated token) and, then, their context (context())."""

    caller: str
    on_behalf: bool
    _request: HttpRequest | None = field(repr=False, default=None)
    _service: str = field(repr=False, default="")
    _ctx: Context | None = field(repr=False, default=None)

    def context(self, project: str = "", *, delegate: bool | str = "lazy"):
        """The context of the person on whose behalf the other service calls (the delegated token it sent), in
        `project`: as for a request of the person (Context), asked to queve once per call. Refused (403 person_only)
        if it calls as its process."""
        if not self.on_behalf:
            raise QueveError(403, t("This route is on behalf of a person, and the service calls as its process."),
                             "person_only", type="permission_error")
        if self._ctx is None:
            from . import web

            r = self._request
            self._ctx = web.connection(self._service).context(
                method=r.method, path=r.path, query=r.META.get("QUERY_STRING", ""),
                headers={"Authorization": r.headers["Authorization"]}, project=project, delegate=delegate)
        return self._ctx


def peer_route(service: str, path: str, *, methods=("GET",), callers=None):
    """A route of the API of `service` for the other services, at /internal/<service>/v1/api/<path> (a path of Django,
    with its parameters): only with the credential of the process and the name of who calls, one of `callers` if it
    says them (else any service). The view gets the request, a PeerCall and the parameters of its path, and returns its
    JSON (a dict or a list) or a response of Django; a QueveError is its answer."""
    from django.views.decorators.csrf import csrf_exempt

    def wrap(view):
        @csrf_exempt
        @wraps(view)
        def inner(request, *args, **kwargs):
            from django.http import HttpResponse, JsonResponse

            from . import web

            try:
                given, caller = request.headers.get(TOKEN, ""), request.headers.get(SERVICE, "")
                if not _from(service, request, given, caller):
                    raise QueveError(403, t("The credential of the process is missing."), "forbidden", type="permission_error")
                if not caller or (callers is not None and caller not in callers):
                    raise QueveError(403, t("The service «{0}» cannot ask this of «{1}».", caller or '?', service),
                                     "caller_not_allowed", type="permission_error")
                if request.method not in methods and not (request.method == "HEAD" and "GET" in methods):
                    response = QueveError(405, t("This route takes {0}.", ', '.join(methods)),
                                          "method_not_allowed").response()
                    response["Allow"] = ", ".join(methods)
                    return response
                web.without_session(request)
                call = PeerCall(caller, "Authorization" in request.headers, request, service)
                found = view(request, call, *args, **kwargs)
            except QueveError as e:
                return e.response()
            if isinstance(found, HttpResponse):
                return found
            return JsonResponse(found, safe=False, json_dumps_params={"ensure_ascii": False})
        inner.peer_methods = set(methods)
        _routes.setdefault(service, []).append((path, inner))
        return inner
    return wrap


_routes: dict[str, list] = {}


def _from(service: str, request, given: str, caller: str) -> bool:
    """Whether a call to the API of `service` carries a credential that counts for `caller`: that of this process, or,
    where queve says who may (SERVICES_PEER_CHECK: the process of the Governance, which knows every process), that of
    the process of the service that calls. None counts in what came through the proxy, which no service asked (queve looks at
    it too)."""
    import hmac

    from django.conf import settings
    from django.utils.module_loading import import_string

    from . import web

    if "X-Forwarded-For" in request.headers:
        return False
    own = web.connection(service).credential
    if own and given and hmac.compare_digest(own.encode(), given.encode()):
        return True
    check = getattr(settings, "SERVICES_PEER_CHECK", "")
    return bool(check and given and caller) and bool(import_string(check)(given, caller))


def peer_urls(service: str) -> list:
    """The routes of the API of `service` for the others (peer_route), for the urlpatterns of its internal.py."""
    from django.urls import path as django_path

    return [django_path(address(service, route).lstrip("/"), view, name=f"{service}_api_{n}")
            for n, (route, view) in enumerate(_routes.get(service, []))]


class Peer:
    """The API of another service (`name`) for the service of `connection`."""

    def __init__(self, connection, name: str):
        self.connection = connection
        self.name = name

    def declared(self) -> bool:
        uses = {u for s in self.connection.manifest.get("service", []) for u in s.get("uses", [])}
        return f"{USE}{self.name}" in uses

    def request(self, method: str, path: str, *, ctx=None, json=None, params=None):
        """`method` `path` (under /internal/<name>/v1/api/) of the API of the other service: its JSON. As the process,
        or with `ctx` on behalf of its person."""
        if not self.declared():
            raise ValueError(f"{self.connection.service} asks the API of {self.name}, but its manifest does not say that "
                             f"it uses it: add '{USE}{self.name}' to `uses` of its [[service]]")
        headers = self.connection.process_headers()
        if ctx is not None:
            token = ctx.delegated()
            if not token:
                raise QueveError(403, t("There is no person on whose behalf to call another service."), "person_only",
                                 type="permission_error")
            headers["Authorization"] = f"Bearer {token}"
        url = address(self.name, path)
        response = _here(method, url, headers, json, params, self.name) if in_process(self.connection) else None
        if response is None:
            response = self.connection.send("internal", method, self.connection.internal + url, headers=headers,
                                            json=json, params=params)
        if response.status_code >= 500:
            raise Unavailable(t("{0} does not answer now ({1} {2}: {3}).", self.name, method, url, response.status_code))
        if response.status_code >= 400:
            raise refused_of(response)
        return response.json() if response.content else None

    def get(self, path: str, *, ctx=None, params=None):
        return self.request("GET", path, ctx=ctx, params=params)

    def post(self, path: str, body=None, *, ctx=None, params=None):
        return self.request("POST", path, ctx=ctx, json=body if body is not None else {}, params=params)


def in_process(connection) -> bool:
    """Whether a call may go to a service of this process: not with the double (a transport of its own), where the
    other services are what the test programs (queve.peer), installed or not: the tests of a service never run the
    code of another."""
    return getattr(connection, "_transport", None) is None


def installed_here(name: str) -> bool:
    """Whether the service `name` runs in this process (its app is installed in its Django)."""
    from django.apps import apps

    return apps.ready and apps.is_installed(name)


def _here(method: str, url: str, headers: dict, body, params, name: str):
    """The answer of the other service if it runs in this process (its view, without the network), as an httpx
    response; None if it does not run here."""
    import httpx

    try:
        from django.test import RequestFactory
        from django.urls import Resolver404, resolve
    except ImportError:                     # without Django: never here
        return None
    if not installed_here(name):
        return None
    try:
        match = resolve(url)
    except Resolver404:
        return None
    query = ("?" + urlencode(params, doseq=True)) if params else ""
    meta = {f"HTTP_{k.upper().replace('-', '_')}": v for k, v in headers.items()}
    request = RequestFactory().generic(method, url + query, data=b"" if body is None else json.dumps(body).encode(),
                                       content_type="application/json", **meta)
    answer = match.func(request, *match.args, **match.kwargs)
    return httpx.Response(answer.status_code, headers={k: v for k, v in answer.items()}, content=answer.content)


__all__ = ["PeerCall", "Peer", "Refused", "Unavailable", "peer_route", "peer_urls"]
