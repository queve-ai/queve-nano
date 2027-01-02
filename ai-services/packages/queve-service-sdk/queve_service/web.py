"""The SDK in a service of Django (docs/service-development-guide.md, 13): the service, its connection with queve, its
routes with their context and the views of its receiver of the calls back.

    service = Service("hello")                the service, named once
    @service.route(GET=MEMBER, POST=ACT)      a route: def view(request, ctx, ref) (ctx: Context); deferred
                                              calls to it, deferred.py (deferrable, estimate, reserve)
    @service.page()                           an own page (own-pages@1; pages.py): def view(request, ref) -> Page
    service.receiver                          its calls back (hooks.py): @service.receiver.event(…), …
    service.hook_urls()                       their route, /internal/<service>/v1/hooks/ (in its internal.py)
    service.converters()                      <project:…> and <id:…> in its routes (addresses.py; in its urls.py)
    service.served_urls(view)                 the route of the models that it serves (served-models@1)
    service.emit(type, project, data)         one of its events, after the commit of the transaction
    service.confirm_deletion(project, event)  the answer to project.deleting
    service.audit(ctx, action, target, …)     an entry of the audit for what it does without the public API
    service.connection, service.api()         its connection, and the public API as its process
    service.files                             its own files (files.py)
    @service.peer_route("plugins")            its API for the other services (peers.py): def view(request, call)
    service.peer_urls()                       their routes, /internal/<service>/v1/api/ (in its internal.py)
    service.peer("agentplugins")              the API of another service: .get(path, ctx=…), .post(…)
    service.platform.has("jobs@1")            whether the platform has an optional part of the contract (capabilities.py)
    service.setting("HELLO_GREETING")         one of its settings or secrets ([[setting]] of its manifest; settings.py)

**The connection** of a service is one of three, always explicit:

- **queve** (GOVERNANCE_URL, in the services host): portal-internal and the door by the internal network, with the
  credential of its process (PROCESS_TOKEN: each process its own, which queve derives; never the secret of the
  Governance) and the key of its events (SERVICES_EVENTS_KEY);
- **against queve** (QUEVE_URL and QUEVE_API_KEY: scripts/service-dev.sh --queve; 13.8 of the guide): the public API
  and the models of a real queve with the key of API of a member, and the internal API (the context, the keys, the
  events), the double, whose person is that of the key;
- **the double** (the service alone: STANDALONE_*; its tests, the fixture queve), which answers it all in the process.

Nothing else: in the process of the Governance (the portal), without GOVERNANCE_URL, the connection is the one given
with use() (the tests of the portal), or ImproperlyConfigured. There is no third adapter that calls the Governance by
the client of Django.

**A route** asks the context of each request (context.py) with the permission of its method (GET=MEMBER…), the project
of its address (its parameter `project`, "ref" by default) and whether it takes the key of API of a member (`keys`);
any QueveError (what queve refused, Refused, as it said it; Unavailable, 503; one of the service) is its answer.
"""

from __future__ import annotations

import threading
from functools import wraps

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from queve_common.texts import texts_of

from .capabilities import manifest_of
from .connection import Connection
from .errors import QueveError
from .hooks import Receiver
from .reach import Reach

t = texts_of(__file__)

# The app of the tables of the SDK (state/: the outbox of emit, outbox.py, and the forgotten events, forgets.py): in
# every process of a service, whatever its Django.
STATE_APP = "queve_service.state"
STATE_MISSING = (f"{STATE_APP} is not in INSTALLED_APPS: the SDK keeps the events of Service.emit in its tables "
                 f"(queve_sdk) until queve takes them, and what its processes forget. Add it to INSTALLED_APPS of the "
                 f"service and run its migrations (queve, its services host and the standalone mode already have it).")


def require_state() -> None:
    """The process of a service fails as it starts, with what to do, without the app of the SDK (not with a 500 at
    its first emit): when its Service is made (in its AppConfig.ready() or after), when its connection is made, and
    in the checks of Django (manage.py check, migrate, runserver)."""
    from django.apps import apps

    if apps.apps_ready and not apps.is_installed(STATE_APP):
        raise ImproperlyConfigured(STATE_MISSING)


def _state_check(app_configs=None, **kwargs):
    from django.apps import apps
    from django.core import checks

    return [] if apps.is_installed(STATE_APP) else [checks.Error(STATE_MISSING, id="queve_service.E001")]


def _register_check() -> None:
    from django.core import checks

    checks.register(_state_check)


_register_check()

_lock = threading.Lock()
_connections: dict[str, Connection] = {}
_receivers: dict[str, Receiver] = {}
_double = {}


def use(service: str, connection: Connection | None) -> None:
    """The connection of a service from now on (None: the one by default again)."""
    with _lock:
        if connection is None:
            _connections.pop(service, None)
        else:
            _connections[service] = connection


def _governance_here() -> bool:
    from django.apps import apps

    return apps.is_installed("projects")


def can_connect(service: str) -> bool:
    """Whether this process has a connection for the service: those of the Governance have none, unless they are given
    one (use)."""
    with _lock:
        if service in _connections:
            return True
    return bool(getattr(settings, "GOVERNANCE_URL", "")) or not _governance_here()


def _make(service: str) -> Connection:
    require_state()
    manifest = manifest_of(service)
    credential = getattr(settings, "PROCESS_TOKEN", "")
    events_key = getattr(settings, "SERVICES_EVENTS_KEY", "")
    if getattr(settings, "GOVERNANCE_URL", ""):
        internal = getattr(settings, "QUEVE_INTERNAL_URL", "") or settings.GOVERNANCE_URL
        openai = getattr(settings, "QUEVE_OPENAI_URL", "") or getattr(settings, "INFERENCE_URL", "http://door:8000") + "/v1"
        # Several processes (the workers of the services host, two replicas during an update): what one forgets, the
        # others too (forgets.py).
        # And, in another machine than queve, how it gets to the repositories of files (reach.py).
        reach = Reach.from_text(getattr(settings, "OBJECTS_REACH", ""), getattr(settings, "OBJECTS_REPOSITORY_KEYS", ""),
                                ca_file=getattr(settings, "QUEVE_CA_FILE", ""))
        return Connection(internal, openai, credential, service, manifest=manifest, events_key=events_key,
                          shared=True, reach=reach)
    if _governance_here():
        raise ImproperlyConfigured(
            f"{service}: the process of the Governance has no connection of the SDK of its own (GOVERNANCE_URL is for "
            f"the services host); its tests give one with queve_service.web.use()")
    from .double import INTERNAL, OPENAI

    double = double_of(service)
    queve = getattr(settings, "QUEVE_URL", "")
    if queve:
        key = getattr(settings, "QUEVE_API_KEY", "")
        if not key:
            raise ImproperlyConfigured("QUEVE_URL needs QUEVE_API_KEY: the key of API of a member in that queve")
        return Connection(INTERNAL, OPENAI, double.credential, service, manifest=manifest, transport=double.transport,
                          events_key=double.events_key, queve=queve, key=key)
    return Connection(INTERNAL, OPENAI, double.credential, service, manifest=manifest, transport=double.transport,
                      events_key=double.events_key, platform_key=double.platform_key)


def local(request):
    """A request of httpx answered by the Django of this process (django.test.Client: without the network, and inside
    the transaction of a test), as portal-internal would answer it: for the tests of the portal, which give it
    explicitly (httpx.MockTransport(local)), never a connection by default."""
    import httpx
    from django.test import Client

    headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}
    answer = Client().generic(request.method, request.url.raw_path.decode(), data=request.read(),
                              content_type=request.headers.get("content-type", ""), headers=headers,
                              SERVER_NAME="portal-internal")
    content = b"".join(answer.streaming_content) if answer.streaming else answer.content
    return httpx.Response(answer.status_code, headers=dict(answer.items()), content=content)


def double_of(service: str):
    """The double of queve of a service alone (made the first time; the same while the process lives)."""
    from .double import Double

    with _lock:
        if service not in _double:
            _double[service] = Double(service, manifest=manifest_of(service),
                                      project=getattr(settings, "STANDALONE_PROJECT", "0000000001"),
                                      person=getattr(settings, "STANDALONE_PERSON", "standalone"),
                                      token=getattr(settings, "STANDALONE_TOKEN", "standalone"),
                                      key=getattr(settings, "STANDALONE_KEY", "sk-standalone"),
                                      credential=getattr(settings, "SERVICES_TOKEN", "") or "double-process",
                                      events_key=getattr(settings, "SERVICES_EVENTS_KEY", "") or "double-events")
        return _double[service]


def connection(service: str) -> Connection:
    with _lock:
        found = _connections.get(service)
    if found is None:
        found = _make(service)
        with _lock:
            found = _connections.setdefault(service, found)
    return found


# -- The routes ---------------------------------------------------------------------------------------------------

def headers_of(request) -> dict:
    """What the context takes of a request: never its cookies (the proxy takes them out; here too)."""
    return {name: request.headers[name] for name in ("Authorization", "Origin", "X-Forwarded-For")
            if name in request.headers}


def without_session(request) -> None:
    """The session of the web never reaches a service (docs/service-development-guide.md, 13.1), whoever serves its
    route: the proxy takes the cookies out of its [[route]] (scripts/proxy-config.py), and here, of any route of the
    SDK (one that the portal serves, without [[route]]), before the view reads them. Its person comes from its
    token, its key or its link; a session that the middleware of the process had loaded, gone too (empty, never
    saved), and with it its user."""
    request.META.pop("HTTP_COOKIE", None)
    request.COOKIES = {}
    if hasattr(request, "session"):
        request.session = _NoSession()
    if hasattr(request, "user"):
        from django.apps import apps

        if apps.is_installed("django.contrib.auth"):
            from django.contrib.auth.models import AnonymousUser

            request.user = AnonymousUser()
        else:                           # a process without the accounts of Django (the services host): nobody
            request.user = None


class _NoSession(dict):
    """A session that is never saved nor sent back (the middleware of the sessions looks at `accessed`, `modified` and
    `is_empty`): what a view writes in it stays in the request."""
    accessed = modified = False
    session_key = None

    def is_empty(self) -> bool:
        return True

    def __setitem__(self, key, value):
        dict.__setitem__(self, key, value)

    def get_expire_at_browser_close(self) -> bool:
        return True

    def flush(self) -> None:
        self.clear()

    def cycle_key(self) -> None:
        pass


def route(service: str, *, project: str = "ref", keys: bool = False, delegate: bool | str = "auto",
          person: bool = False, deferrable: bool = True, estimate=None, reserve=None, max_upload_mb: int | None = None,
          **scopes):
    """A route of the service with the context of each request (the module docstring), how large a request to it may be
    (limits.py), and what it does with a deferred call (deferred.py): the question of the reservation, deferrable=False and
    the idempotency of its execution."""
    from . import deferred, limits

    if reserve is not None and not isinstance(reserve, (deferred.Fixed, deferred.History)):
        raise TypeError("reserve: a Fixed or a History (queve_service.deferred)")
    if estimate is not None and not callable(estimate):
        raise TypeError("estimate: a function (request, ctx, *args, **kwargs) -> Estimate | Size | Fixed | History")

    def wrap(view):
        @csrf_exempt
        @wraps(view)
        def inner(request, *args, **kwargs):
            without_session(request)
            if scopes and request.method not in scopes and not (request.method == "HEAD" and "GET" in scopes):
                response = QueveError(405, t("This route takes {0}.", ', '.join(scopes)), "method_not_allowed").response()
                response["Allow"] = ", ".join(scopes)
                return response
            try:
                limits.check(request, connection(service).manifest, max_upload_mb)
                ctx = connection(service).context(
                    method=request.method, path=request.path, query=request.META.get("QUERY_STRING", ""),
                    headers=headers_of(request), project=str(kwargs.get(project, "")) if project else "",
                    scope=scopes.get("GET" if request.method == "HEAD" else request.method), keys=keys,
                    access=request.GET.get("access") if request.method in ("GET", "HEAD") else None,
                    delegate=("lazy" if request.method in ("GET", "HEAD") else True) if delegate == "auto"
                    else delegate)
                if person:
                    ctx.person_only()
                request.queve = ctx
                if request.headers.get(deferred.ESTIMATE) == "1" and request.method == "POST":
                    return JsonResponse(deferred.estimate_answer(
                        request, ctx, args, kwargs, estimate=estimate, reserve=reserve, deferrable=deferrable,
                        manifest=lambda: connection(service).manifest))
                if ctx.deferred and not deferrable:
                    raise deferred.not_deferrable()
                key = request.headers.get(deferred.IDEMPOTENCY, "")
                if ctx.deferred and key:
                    return deferred.once(service, ctx.job, key, lambda: _answer(view, request, ctx, args, kwargs))
                return view(request, ctx, *args, **kwargs)
            except QueveError as e:
                return e.response()
        inner.api_methods = set(scopes) or {"GET", "POST", "PUT", "PATCH", "DELETE"}
        inner.deferrable = deferrable
        return inner
    return wrap


def _answer(view, request, ctx, args, kwargs):
    """The answer of the view, with an error of the SDK as its answer (kept as any other)."""
    try:
        return view(request, ctx, *args, **kwargs)
    except QueveError as e:
        return e.response()


# -- The calls back -----------------------------------------------------------------------------------------------

def receiver(service: str) -> Receiver:
    with _lock:
        found = _receivers.get(service)
        if found is None:
            found = _receivers[service] = Receiver(service)
    return found


def hook_urls(service: str) -> list:
    """The route of its calls back (/internal/<service>/v1/hooks/…), for the urlpatterns of its internal.py."""
    from django.urls import path

    @csrf_exempt
    def hook(request, rest: str):
        found = receiver(service)
        found.connection = connection(service)
        status, answer = found.handle(request.method, "/" + rest, dict(request.headers), request.body)
        return JsonResponse(answer, status=status, json_dumps_params={"ensure_ascii": False})

    return [path(f"internal/{service}/v1/hooks/<path:rest>", hook, name=f"{service}_hooks")]


# -- The service ----------------------------------------------------------------------------------------------------

class Service:
    """A service of the SDK, named once: its routes, its calls back and what it tells queve."""

    def __init__(self, name: str):
        require_state()
        self.name = name

    @property
    def connection(self) -> Connection:
        return connection(self.name)

    def manifest(self) -> dict:
        """Its manifest, as it is written (read once)."""
        if getattr(self, "_manifest", None) is None:
            self._manifest = manifest_of(self.name)
        return self._manifest

    def setting(self, name: str) -> str:
        """One of its settings or secrets ([[setting]] of its manifest): that of the environment, or its default."""
        from . import settings

        return settings.value(self.manifest(), name)

    @property
    def receiver(self) -> Receiver:
        return receiver(self.name)

    def route(self, *, project: str = "ref", keys: bool = False, delegate: bool | str = "auto", person: bool = False,
              deferrable: bool = True, estimate=None, reserve=None, max_upload_mb: int | None = None, **scopes):
        """A route of the service with the context of each request (route): `person=True`, only on behalf of a person
        (403 person_only otherwise); `delegate`, its delegated token: "auto" (by default), when ctx.api or ctx.models
        are first used in a GET (which mostly reads the data of the service) and with the context in the other
        methods (which mostly act on behalf of the person); "lazy", True or False, always so.

        A deferred call to it (deferred.py): `deferrable=False` refuses it (409 not_deferrable), when it is
        ordered if [deferred] of the manifest says estimate = true, and otherwise when it runs;
        `estimate`, a function (request, ctx, *args, **kwargs) that gives its Estimate or its Size, or `reserve`, a
        Fixed or a History, say what queve reserves for it (without either, [deferred] of the manifest). Its
        execution gives the kept answer of its Idempotency-Key, without running the view again.

        `max_upload_mb`: the files that a request to it may bring, when it is less than max_body_mb of the [[route]] of the
        manifest; a larger request is refused before the view reads it (413 too_large; limits.py)."""
        return route(self.name, project=project, keys=keys, delegate=delegate, person=person, deferrable=deferrable,
                     estimate=estimate, reserve=reserve, max_upload_mb=max_upload_mb, **scopes)

    def page(self, *, project: str = "ref"):
        """An own page (capability own-pages@1; pages.py): the same for everybody, without the session; the view
        returns a pages.Page with the component that its script mounts, which asks the API for the rest with the token
        of context of the person."""
        from .pages import page

        return page(self.name, self.manifest, project=project)

    def hook_urls(self) -> list:
        return hook_urls(self.name)

    def converters(self) -> None:
        """<project:…> and <id:…> for its routes (addresses.py): call it in its urls.py, before its patterns."""
        from . import addresses

        addresses.register(self.name)

    def served_urls(self, view) -> list:
        """The route of the requests of the models that it serves (capability served-models@1, its [[served_models]]
        without `route`): /internal/<service>/v1/openai/chat/completions, for the urlpatterns of its internal.py. The
        door of queve sends each one straight there, once it has decided, with a token of context of who asks for this
        service, so the view gets its context as any route: view(request, ctx), its person, its project and its
        delegated token to ask the models on their behalf. What the door measures of the answer goes to the ledger at
        no cost: what is charged is what the service asks the models on behalf of the person."""
        from django.urls import path

        wrapped = self.route(project="", POST="projects:member")(view)
        return [path(f"internal/{self.name}/v1/openai/chat/completions", wrapped, name=f"{self.name}_served")]

    def peer_route(self, path: str, *, methods=("GET",), callers=None):
        """A route of its API for the other services, at /internal/<service>/v1/api/<path> (peers.py)."""
        from .peers import peer_route

        return peer_route(self.name, path, methods=methods, callers=callers)

    def peer_urls(self) -> list:
        """The routes of its API for the other services (peer_route), for the urlpatterns of its internal.py."""
        from .peers import peer_urls

        return peer_urls(self.name)

    def peer(self, name: str):
        """The API of another service (peers.py): as its process, or with ctx= on behalf of its person. The manifest
        says that it uses it: `service:<name>` in `uses` of its [[service]]."""
        from .peers import Peer

        return Peer(self.connection, name)

    def api(self):
        """The public API as the process (its credential: the projects and the people of the service)."""
        return self.connection.api()

    @property
    def models(self):
        """The models of the platform, for what is not of any person (a hook, a periodic task): the key of the service
        in the gateway, its models by default those of queve."""
        return self.api().models

    def models_for(self, ctx):
        """The models for what the service does of its own for whoever calls (the search of a question), which nobody
        chose to ask: with the key of the platform (`models`), as in queve; on a platform that gives the service none,
        on behalf of the person of the request, who pays it as what they ask themselves."""
        return self.models if self.connection.platform_key or ctx is None else ctx.models

    @property
    def platform(self):
        """What the platform has of the optional parts of the contract: .has("jobs@1"), .require("jobs@1")
        (capabilities.py)."""
        return self.connection.platform

    @property
    def identities(self):
        """Its federated identities, one per project and person (identities.py; capability federated-identity@1)."""
        return self.connection.identities

    @property
    def files(self):
        """Its own files, in a bucket of its own, sealed with the keys of the data (files.py)."""
        return self.connection.files

    @property
    def outbox(self):
        """The events that queve did not take yet (outbox.py)."""
        return self.connection.outbox

    def emit(self, type: str, project: str | None, data: dict | None = None) -> str:
        """One of the events of its manifest: written in the table of its outbox in the transaction of Django in
        progress (that of the change) and sent when it commits (now, outside of one), in the background (outbox.soon:
        the request does not wait for queve): what did not happen is never
        told, and what happened is never lost. Its id, the same in each attempt. If queve does not take it then, it
        waits in the table and goes again (outbox.py): never an error for the person, whose change is done."""
        import uuid

        from django.db import transaction

        from .outbox import Pending

        outbox = self.outbox
        event = Pending(str(uuid.uuid4()), type, project, dict(data or {}))
        outbox.save(event)
        transaction.on_commit(outbox.soon, using=outbox.db)
        return event.id

    def forget_person(self, subject: str) -> int:
        """What is left of a person whose account was deleted (the event person.deleted), in every column of a person of its
        models that admits nobody: without a person (ids.py). What is only of that person, the service deletes before."""
        from .ids import forget_person

        return forget_person(self.name, subject)

    def confirm_deletion(self, project: str, event: str = "") -> bool:
        """The answer to project.deleting, after its rows and its files are gone; whether the project is deleted."""
        return self.connection.confirm_deletion(project, event)

    def audit(self, ctx, action: str, target: str, **details) -> None:
        """An entry of the audit for what the service does on behalf of who calls without the public API (what changes
        in its own data), with the context of the request."""
        self.connection.audit(action, target, context=ctx, **details)
