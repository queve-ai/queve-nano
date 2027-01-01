"""The connection of a process with queve (docs/design/software-architecture.md, 2.18): where it is, the credential of the
process and the service in whose name it calls. One per service in each process; its cache and its keys of the data are
those of that service.

    Connection(internal="http://portal-internal:8000", openai="http://door:8000/v1", credential=…, service="hello")

- `internal`: the address of portal-internal, which serves the internal API (/internal/v1/) and, for the processes
  inside the network of the deployment, the public API of queve (/api/queve/v1/: portal/web/roles.py), without the proxy
  nor the door;
- `openai`: that of the API compatible with OpenAI (the door, which measures and charges each request: the delegated
  token pays as its person);
- `transport`: that of httpx; the double of queve gives its own (double.py), and then nothing leaves the process;
- `events_key`: the key that signs the events that queve gives to the service (QUEVE_SERVICES_EVENTS_KEY), another one
  than the credential, which travels in a header: this one never travels.

A request that queve refuses raises Refused, with its status and its error as the API gives it (and, for a refusal of
`context`, the answer of the original request); one that it cannot answer now (no connection, 502, 503, 504),
Unavailable.
"""

from __future__ import annotations

import contextlib
import threading

import httpx

from queve_common.texts import texts_of

from .cache import Cache
from .errors import Refused, Unavailable

t = texts_of(__file__)

TOKEN = "X-Queve-Service-Token"
SERVICE = "X-Queve-Service"
DELIVERY = "X-Queve-Delivery"
INTERNAL = "/internal/v1"
QUEVE = "/api/queve/v1"
TIMEOUT = 30
# A connection kept open without use is closed by the SDK before queve closes it (gunicorn's keepalive, 2 s:
# portal/config/gunicorn.py), or a request sent on it at that moment would be lost (httpx keeps them 5 s): the hook
# of a service that asked queve something answered 500 (tests/test_idle_connections.py). docs/design/addresses.md, 10.
IDLE_SECONDS = 1.0
LIMITS = httpx.Limits(keepalive_expiry=IDLE_SECONDS)


def refused_of(response: httpx.Response) -> Refused:
    """What queve refused, as it said it (its error, its status and the headers to give back)."""
    try:
        body = response.json()
    except ValueError:
        body = {}
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        detail = body.get("detail") if isinstance(body, dict) else None
        error = {"message": str(detail or response.text[:300] or response.reason_phrase), "type": "invalid_request_error",
                 "code": str(response.status_code)}
    headers = {k: v for k, v in response.headers.items() if k.lower() in ("retry-after", "www-authenticate")}
    return Refused.from_error(response.status_code, error, headers)


# How long the models by default of queve are kept (they change when its catalog of compute does, on a deployment).
MODELS_SECONDS = 300

class Connection:
    def __init__(self, internal: str, openai: str, credential: str, service: str, *, transport=None,
                 timeout: float = TIMEOUT, manifest: dict | None = None, events_key: str = "", queve: str = "",
                 key: str = "", platform_key: str | None = None, shared: bool = False, reach=None):

        self.internal = internal.rstrip("/")
        self.openai = openai.rstrip("/")
        self.credential = credential
        self.service = service
        self.timeout = timeout
        self.manifest = manifest or {}
        self.events_key = events_key
        # Which repositories of files it gets to by itself (reach.Reach); None: every file comes by queve.
        self.reach = reach
        # The mode «against queve» (docs/service-development-guide.md, 13.8): the public API and the models of a real
        # queve (`queve`, its address), with the key of API of a member (`key`) instead of the delegated token.
        self.queve, self.key = queve.rstrip("/"), key
        # The key of the service in the gateway: the models of the platform, for what is not of any person (a hook, a
        # periodic task), never charged to a project: <SERVICE>_GATEWAY_KEY, or derived from the secret of the keys of
        # the services (gateway_keys.py), which every installed service has.
        from .gateway_keys import key_of

        self.platform_key = key_of(service) if platform_key is None else platform_key
        # A platform that gives the services none («»: platform-adapter/, where the project of the task pays it) lacks nothing.
        self.lacks_platform_key = platform_key is None and not self.platform_key
        # The model by default of each use, as the last context said it (Context.models).
        self._models: tuple[float, dict] | None = None   # GET /internal/v1/default-models, and when
        # What the other processes of the service forgot (forgets.py), read before each use of the cache: `shared`,
        # with the database of the service (web.py, in queve); without it, only what this process gets.
        from .forgets import Shared

        self.shared = Shared(service) if shared else None
        self.cache = Cache(refresh=self.catch_up if shared else None)
        self._transport = transport
        self._client: httpx.Client | None = None
        self._real: httpx.Client | None = None
        self._lock = threading.Lock()
        # How many requests it made, by what (internal, queve, openai, files): what a test or a measure counts.
        self.counts = {"internal": 0, "queve": 0, "openai": 0, "files": 0}
        from .datakeys import Keys

        self.keys = Keys(self)
        # The store of objects of its own files (files.py): None, that of the process (the fixture queve gives a
        # folder of its own).
        self.objects = None
        self._files = None

    @property
    def files(self):
        """Its own files (files.py): a bucket of the service, sealed with the keys of the data."""
        from .files import Files

        with self._lock:
            if self._files is None:
                self._files = Files(self)
            return self._files

    @property
    def http(self) -> httpx.Client:
        with self._lock:
            if self._client is None:
                self._client = httpx.Client(transport=self._transport, timeout=self.timeout, limits=LIMITS,
                                             follow_redirects=False)
            return self._client

    @property
    def real(self) -> httpx.Client:
        """The client of the real queve of the mode «against queve» (the network, whatever the transport of the rest)."""
        with self._lock:
            if self._real is None:
                self._real = httpx.Client(timeout=self.timeout, limits=LIMITS, follow_redirects=False)
            return self._real

    def process_headers(self) -> dict:
        return {TOKEN: self.credential, SERVICE: self.service}

    def send(self, kind: str, method: str, url: str, *, headers: dict | None = None, **kwargs) -> httpx.Response:
        """A request, counted; Unavailable if queve does not take it or cannot answer now."""
        self.counts[kind] += 1
        client = self.http
        if self.queve and kind in ("queve", "openai", "files"):
            url, headers = self._against(kind, method, url, headers or {})
            client = self.real
        try:
            response = client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as e:
            raise Unavailable(t("queve does not answer now ({0} {1}: {2}).", method, url, type(e).__name__)) from e
        if response.status_code in (502, 503, 504):
            raise Unavailable(t("queve does not answer now ({0} {1}: {2}).", method, url, response.status_code))
        return response

    @contextlib.contextmanager
    def stream(self, kind: str, method: str, url: str, *, headers: dict | None = None, **kwargs):
        """A request whose answer is read as it comes (the chat in a stream), counted as send: its response, open in
        the block, not read; Unavailable as send, also if the connection breaks while it is read."""
        self.counts[kind] += 1
        client = self.http
        if self.queve and kind in ("queve", "openai", "files"):
            url, headers = self._against(kind, method, url, headers or {})
            client = self.real
        try:
            with client.stream(method, url, headers=headers, **kwargs) as response:
                if response.status_code in (502, 503, 504):
                    raise Unavailable(t("queve does not answer now ({0} {1}: {2}).", method, url, response.status_code))
                yield response
        except httpx.HTTPError as e:
            raise Unavailable(t("queve does not answer now ({0} {1}: {2}).", method, url, type(e).__name__)) from e

    def _against(self, kind: str, method: str, url: str, headers: dict) -> tuple[str, dict]:
        """A request of the public API or of the models, to the real queve with the key of the member: what goes on
        behalf of the person goes as they would with their key; what goes as the process is not of this mode."""
        base = {"queve": self.internal, "openai": self.openai, "files": f"{self.internal}/api/openai/v1"}[kind]
        path = url[len(base):] if url.startswith(base) else url
        prefix = QUEVE if kind == "queve" else "/api/openai/v1"
        if kind == "queve" and path.startswith(QUEVE):
            path = path[len(QUEVE):]
        if TOKEN in headers:
            raise Refused(403, t("In the mode «against queve» there is no credential of the process: {0} {1} goes in the name of the "
                                 "process (its people, its members, its jobs) and queve does not give it outside its network. Try it "
                                 "with the double (without QUEVE_URL) or with the service installed.", method, path),
                          "process_not_against", type="permission_error")
        headers = {k: v for k, v in headers.items() if k not in (TOKEN, SERVICE)}
        headers["Authorization"] = f"Bearer {self.key}"
        return f"{self.queve}{prefix}{path}", headers

    def call(self, method: str, path: str, *, json=None, params=None) -> httpx.Response:
        """A call to the internal API (/internal/v1/<path>), with the credential of the process: its answer, or
        Refused with its error."""
        response = self.send("internal", method, f"{self.internal}{INTERNAL}/{path.lstrip('/')}",
                             headers=self.process_headers(), json=json, params=params)
        if response.status_code >= 400:
            raise refused_of(response)
        return response

    def close(self) -> None:
        with self._lock:
            for client in (self._client, self._real):
                if client is not None:
                    client.close()
            self._client = self._real = None

    # -- The pieces --------------------------------------------------------------------------------------------

    def context(self, **request):
        """The context of a request (context.py, resolve)."""
        from .context import resolve

        return resolve(self, **request)

    def api(self, token: str = ""):
        """The public API on behalf of the person of a delegated token, or of the process without one (client.py)."""
        from .client import Api

        return Api(self, token)

    @property
    def identities(self):
        """The federated identities of the service (identities.py; capability federated-identity@1)."""
        from .identities import Identities

        return Identities(self)

    def forget(self, event: str = "", *, project: str = "", subject: str = "") -> None:
        """What an event of a project or a person changes, forgotten here and, with `shared`, in every process of the
        service (forgets.py): the contexts, the answers of the public API and the keys of the data (on project.deleting
        and project.deleted, those of the project)."""
        self._forget_here(event, project, subject)
        if self.shared is not None:
            self.shared.write(event, project, subject)

    def catch_up(self) -> None:
        """What the other processes of the service forgot since the last time, forgotten here too (forgets.py)."""
        if self.shared is not None:
            self.shared.catch_up(self._forget_here)

    def _forget_here(self, event: str = "", project: str = "", subject: str = "") -> None:
        self.cache.forget(event, project=project, person=subject)
        if event in ("project.deleting", "project.deleted") and project:
            self.keys.forget(project=project)
        elif event == "member.removed" and project and subject:
            self.keys.forget(project=project, subject=subject)
        elif event == "person.deleted" and subject:
            self.keys.forget(subject=subject)

    # -- What a service tells queve ------------------------------------------------------------------------------

    def _default_models(self) -> dict:
        """What GET /internal/v1/default-models says, kept MODELS_SECONDS."""
        import time

        found = self._models
        if found is None or time.monotonic() - found[0] > MODELS_SECONDS:
            found = self._models = (time.monotonic(), dict(self.call("GET", "default-models").json()))
        return found[1]

    def model_defaults(self) -> dict[str, str]:
        """The model by default of each use in this queve (GET /internal/v1/default-models), kept MODELS_SECONDS."""
        return dict(self._default_models()["models"])

    def model_reasoning(self) -> dict[str, dict]:
        """Of each model that reasons, how it is asked not to (`disable`) and for which types of request (`without`):
        the catalog of compute of this queve, by GET /internal/v1/default-models (docs/design/notebooks.md, 8.4)."""
        return dict(self._default_models().get("reasoning") or {})

    @property
    def platform(self):
        """The optional parts of the contract that this platform has (capabilities.Platform; GET
        /internal/v1/default-models, kept MODELS_SECONDS). One that does not say is a queve of the contract 1.0: all."""
        from .capabilities import PLATFORM, Platform

        return Platform({"capabilities": self._default_models().get("capabilities", list(PLATFORM))})

    @property
    def outbox(self):
        """The events of Service.emit that queve did not take yet: sent again (outbox.py)."""
        if getattr(self, "_outbox", None) is None:
            from .outbox import Outbox

            self._outbox = Outbox(self)
        return self._outbox

    def emit(self, type: str, project: str | None, data: dict | None = None, *, id: str = "") -> str:
        """One of the events of its manifest ([[event]]), now (POST /internal/v1/events); its id. Inside a transaction
        of Django, Service.emit sends it after the commit."""
        import uuid

        event = id or str(uuid.uuid4())
        self.call("POST", "events", json={"id": event, "type": type, "project": project, "data": dict(data or {})})
        return event

    def confirm_deletion(self, project: str, event: str = "", *, check: bool = False) -> bool:
        """The answer to project.deleting: everything of the service of the project is gone (POST /internal/v1/
        deletion); whether the project is deleted for good."""
        body = {"project": project, **({"event": event} if event else {}), **({"check": True} if check else {})}
        return bool(self.call("POST", "deletion", json=body).json().get("deleted"))

    def audit(self, action: str, target: str, *, context=None, subject: str | None = None, project: str = "",
              **details) -> None:
        """An entry of the audit for what the service does without the public API (POST /internal/v1/audit): with
        `context` (a Context), its person, its project and how it came."""
        if context is not None:
            subject = subject if subject is not None else (context.person.subject if context.person else None)
            project = project or (context.project.id if context.project else "")
        body = {"subject": subject, "action": action, "target": target, "details": details,
                "context": dict(getattr(context, "audit", None) or {})}
        if project:
            body["project"] = project
        self.call("POST", "audit", json=body)
