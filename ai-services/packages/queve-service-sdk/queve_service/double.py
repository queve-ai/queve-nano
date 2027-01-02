"""The double of queve for the SDK (docs/service-development-guide.md, 13.5): a queve in the process that answers the
internal API (config/api/queve-internal-v1.yaml) and what a service asks of the public API (/api/queve/v1 and
/api/openai/v1), to run a service alone and in its tests. `transport` is that of httpx: the connection of the service
sends there what it would send to queve, and nothing leaves the process.

    double = Double(service="hello", manifest=…)       a project, its owner, their token of context and their key
    Connection(double.INTERNAL, double.OPENAI, double.credential, "hello", transport=double.transport)

**More people and projects** (the world of a test): `open_project(id, …)` adds a project (its name, its state, the
services that it offers and those whose members create), `join(person, project, role)` makes a person a member of one
and gives their token of context there (`token_of`; their key, `key_of`), and `staff(person)` makes them of the
administration. Each token is of its person in its project, as in queve; everything below answers for the person and
the project of who calls. By default, the project, the person, the token and the key of the constructor. What changes in
the world, queve says to the services by events: `emit(type, project, data)` delivers one to the service, signed as queve
signs it, and `leave` marks the federated identities of who leaves, as queve does.

What it answers:

- **context:** the token of context of the person (`token`, via "context"), their key (`key`, via "key"), a link that it
  signed (`/me/links`, via "link") or nobody; another Bearer is refused (401), a cookie is not taken (400), and a
  project other than its own is not found (`project_refusal`). The delegated token is `delegated-<person>-<project>`.
  With anonymous-access@1, nobody on its project sees it as a visitor (`visitor`, its footprint), and their delegated
  token is that of its public use, `public-<project>`. The token of the execution of a deferred call (`execution(job)`)
  says its job, and is its own delegated token;
  A permission that the person does not have (`scopes`: those of an owner) is refused (403);
- **data-keys:** a key for each owner (made the first time), and those destroyed in `gone` (destroy());
- **events, deletion, audit and identities:** written down (`events`, `deletions`, `audits`); an event that the manifest
  does not declare is refused (422);
- **the public API:** the project, its members (the person, its owner), the people, the prices (the models of the
  catalog and the [[price]] of the manifest), the usage, the links, the notices (`notices`) and the jobs: those of a
  type of the service ([[job_type]]) are kept, held or queued, with their parts and files (complete() ends their parts
  with their outputs), under the cap of each job and the quota of the person as queve (`quota`, the credits left this
  week; None, without limit: a 429 job_cost_cap or a 422 quota_exceeded when one is ordered or started, very low priority if
  it may wait; grow() adds what a hook adds while it runs, and fails it so; fail() fails one with a code); those of the public types and the models (/api/openai/v1), by the doubles of the
  models (model_double.Double: `models`), with the same programmed answers and refusals and only what `uses` allows.
- **the files of queve** (`upload`): their bytes, for the internal API (files/{file}/content, with Range) and for the
  inputs of a job by their reference ({"file_id": …}, only of the person of the job in its project; {"local": "runner://…"}, one of
  those that the test puts in `local_files`, whose bytes the job never has); `order(type,
  fields, files)` passes a POST /api/queve/v1/jobs on to the hook `create` of the service as queve does, its files
  uploaded and given by their reference;
- **the API of the other services** (peers.py): what the test programs (peer(service, method, path, answer)), with the
  credential of the process and on behalf of the person of the delegated token; each call in `peer_calls`;
- **the capabilities of the platform:** all, as queve; `lack("jobs@1")` takes one away, and what needs it answers 501
  capability_absent, as a platform without it (capabilities.py);
- **the features:** those that the test turns on or off (feature(name, on)), which the fixture queve answers;
- **a deferred call to a route of the service** (docs/design/custom-services.md, 2.15): `defer(client, path, body,
  job=…)` sends it as queve runs it (the token of the execution, Idempotency-Key and Queve-Deferred), and
  `estimate(client, path, body)` asks what to reserve for it, as queve does when it is ordered (Queve-Estimate: 1).

**As strict as queve** (SECURITY, STATUS): each route of the public API takes the same credentials as in queve (the
`security` of queve-v1.yaml: the key of the member, the token of context, also the delegated one, and the credential of
the process) and answers the same codes (201 where the contract says 201); without a credential that it takes, 401
(also a key in the routes of the process of the API of management, KEY_NOT_A_TOKEN), with one of a person where only
the process goes, 403, and a key to /me/links, 403 (signed links are for a token of context). portal/tests/test_service_sdk_contract.py compares the tables with the
contract, and the layer "contract" the refusals with a deployed queve (tests/e2e/contract/test_queve_double.py).

Every request is in `requests` ((method, path)), and every answer of the internal API and of the public routes that it
answers itself holds with the contract: portal/tests/test_service_sdk_contract.py checks them against the OpenAPI documents,
and the layer "contract" against a deployed queve.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import re
import time
from datetime import UTC, date, datetime, timedelta
from email.parser import BytesParser
from email.policy import HTTP

import httpx
from queve_common import forms
from queve_common.spool import Spool
from queve_common.texts import texts_of

from . import capabilities
from . import model_double as doubles
from .capabilities import said

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


BASE = doubles.BASE
INTERNAL = BASE
OPENAI = BASE + "/api/openai/v1"
QUEVE = "/api/queve/v1"
INTERNAL_API = "/internal/v1"
CREDENTIAL = "double-process"
# What a part of the CPU reserves in queve while its kind has no history: the seconds of a part of «cpu» of the catalog
# of compute (portal/jobs/queue/costs.py, cpu_reserved).
CPU_PART_SECONDS = 30
# The cap of a job whose [[job_type]] does not say it (max_cost), and what queve answers over it or over the quota
# (jobs/queue/costs.py, jobs/queue/quota.py).
DEFAULT_MAX_COST = 50.0
CAP_MESSAGE = later("The job would go over its limit of {cap} credits: it stops here, with what it has done. If it needs more, ask whoever "
                    "manages the service to raise its limit.")
QUOTA_MESSAGE = later("This job would cost {cost} credits and does not fit in what is left of your quota this week.")
# Who may call each route of the public API that the double answers (the `security` of queve-v1.yaml, without the
# session and the tokens of management, which a service never has): "key", the key of API of the member; "context", the
# token of context (also the delegated one); "process", the credential of the process; "key+process" and
# "context+process", both at once (a service orders a job of its type for a person).
SECURITY = {
    ("GET", "/projects/{project}"): {"context", "process"},
    ("GET", "/projects/{project}/members"): {"process"},
    ("GET", "/projects/{project}/members/{member}"): {"process"},
    ("GET", "/projects/{project}/job-links"): {"context", "process"},
    ("GET", "/me/projects"): {"key", "context"},
    ("GET", "/projects"): {"process"},
    ("GET", "/people"): {"process"},
    ("GET", "/prices"): {"key", "context", "process"},
    ("GET", "/me/usage"): {"key", "context"},
    ("POST", "/me/links"): {"context"},
    ("POST", "/people/{subject}/notices"): {"process"},
    ("GET", "/jobs"): {"key", "context", "process"},
    ("POST", "/jobs"): {"key", "context", "key+process", "context+process", "process"},
    ("GET", "/jobs/{job_id}"): {"key", "context", "process"},
    ("GET", "/jobs/{job_id}/parts"): {"process"},
    ("GET", "/jobs/{job_id}/files"): {"process"},
    ("GET", "/jobs/{job_id}/files/{name}"): {"process"},
    ("PUT", "/jobs/{job_id}/files/{name}"): {"process"},
    ("POST", "/jobs/{job_id}/start"): {"process"},
    ("POST", "/jobs/{job_id}/discard"): {"process"},
    ("POST", "/jobs/{job_id}/cancel"): {"key", "context", "process"},
    ("GET", "/jobs/{job_id}/result"): {"key", "context", "process"},
    # Refused always: the double has no store to give, and a project has no direct access unless the administration gives it.
    ("GET", "/files/{file_id}/location"): {"key", "context"},
}
# What each one answers when it goes well (the 2xx of queve-v1.yaml); 200 if it is not here.
STATUS = {("POST", "/me/links"): 201, ("POST", "/people/{subject}/notices"): 201, ("POST", "/jobs"): 201,
          ("PUT", "/jobs/{job_id}/files/{name}"): 204, ("POST", "/jobs/{job_id}/discard"): 204}


def _pattern(path: str) -> re.Pattern:
    """A path of the contract as a pattern: a parameter is one segment, but {name} (a file of a job) is the rest."""
    found = re.escape(path).replace(re.escape("{name}"), ".+")
    return re.compile("^" + re.sub(r"\\\{[a-z_]+\\\}", "[^/]+", found) + "$")


_ROUTES = [(method, _pattern(path), (method, path)) for method, path in SECURITY]


# The routes of the process of the API of management of queve (projects/api), which does not take a key of a member as
# a token at all: a key there is 401, as without a credential (in the others, 403). The layer "contract" compares them.
KEY_NOT_A_TOKEN = {("GET", "/people"), ("GET", "/projects/{project}/members")}


def route_of(method: str, path: str) -> tuple[str, str] | None:
    """The entry of SECURITY of a request (its path without /api/queve/v1), or None."""
    return next((name for m, pattern, name in _ROUTES if m == method and pattern.match(path)), None)


# The scopes of the context, as queve gives them (web/internal_services.py, _scopes; projects/tokens.py): who manages
# the project, CONTEXT_SCOPES (what a member does comes with «projects:write»); an active member, MEMBER_SCOPES; a key
# of API, always those of a member, whoever its person is; a signed link, those of a member, never of who manages.
OWNER_SCOPES = ("projects:read", "projects:write", "projects:member")
MEMBER_SCOPES = ("projects:member", "projects:act")
# The services of queve whose members may be allowed to create (member_creation of their [[service]]: the experts and
# the notebooks of the documents, the skills of agentplugins), besides those of the manifest of the double.
CREATABLE = ("experts", "notebooks", "skills")


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


# The `type` of the codes of queve that LiteLLM 1.114.1 also has (projects/apikeys.py, TYPES).
TYPES = {"quota_exceeded": "budget_exceeded"}


def _error(status: int, message: str, code: str, kind: str = "invalid_request_error") -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "type": TYPES.get(code, kind), "param": None,
                                                  "code": code}})


def _ranged(request: httpx.Request, data: bytes, headers: dict | None = None) -> httpx.Response:
    """The bytes of something, whole or a range (Range), as queve gives them (portal/jobs/files/storage.py, ranged)."""
    headers = {**(headers or {}), "Accept-Ranges": "bytes"}
    asked = re.match(r"^bytes=(\d*)-(\d*)$", request.headers.get("Range", "").strip())
    if not asked or not (asked.group(1) or asked.group(2)):
        return httpx.Response(200, content=data, headers=headers)
    first, last = asked.group(1), asked.group(2)
    start, end = ((int(first), min(int(last), len(data) - 1) if last else len(data) - 1) if first
                  else (max(len(data) - int(last), 0), len(data) - 1))
    if start >= len(data) or start > end:
        response = _error(416, t("The file has {0} bytes: that range is outside it.", len(data)), "invalid_range")
        response.headers["Content-Range"] = f"bytes */{len(data)}"
        return response
    return httpx.Response(206, content=data[start:end + 1],
                          headers={**headers, "Content-Range": f"bytes {start}-{end}/{len(data)}"})


# The concept of the prices of a model (prices_json) of each quantity of `units` by concept.
CONCEPTS = {"input_tokens": "input", "output_tokens": "output"}
# The concepts of the price of the models of each family, as queve lists them (portal/prices/catalog.py: the prices of
# the models are of the core, not of a manifest): (concept, field, per, unit). The reranker is free.
FAMILY_CONCEPTS = {
    "llm": [("input", "input_cost_per_token", 1000, later("1,000 input tokens")),
            ("output", "output_cost_per_token", 1000, later("1,000 output tokens"))],
    "embedding": [("input", "input_cost_per_token", 1_000_000, later("1,000,000 tokens"))],
    "rerank": [],
    "stt": [("audio", "input_cost_per_second", 60, later("minute of audio"))],
    "tts": [("text", "input_cost_per_character", 1000, later("1,000 characters"))],
    "image": [("image", "output_cost_per_image", 1, later("image"))],
}
# The field of the price of each quantity of a rule of cost (prices/pricing.py, interactive_cost).
FIELDS = {"input_tokens": "input_cost_per_token", "output_tokens": "output_cost_per_token",
          "seconds": "input_cost_per_second", "characters": "input_cost_per_character",
          "images": "output_cost_per_image", "pages": "input_cost_per_page"}


class Double:
    def __init__(self, service: str = "service", *, manifest: dict | None = None, project: str = "0000000001",
                 project_name: str = later("Standalone project"), person: str = "standalone", person_name: str = later("Standalone person"),
                 token: str = "standalone", key: str = "sk-standalone", role: str = "owner",
                 credential: str = CREDENTIAL, models: dict | None = None, events_key: str = "double-events"):
        self.service = service
        self.manifest = manifest or {}
        self.credential = credential
        self.events_key = events_key
        self.project, self.project_name = project, t(project_name)
        self.person, self.person_name = person, t(person_name)
        self.token, self.key = token, key
        # The world of the test: its projects, the members of each one (role and state) and who each token and each
        # key are (their person and their project); by default, those of the constructor.
        self.projects: dict[str, dict] = {}
        self.members: dict[tuple[str, str], dict] = {}
        self.tokens: dict[str, tuple[str, str]] = {token: (person, project)}
        self.api_keys: dict[str, tuple[str, str]] = {key: (person, project)}
        # The tokens of the execution of deferred calls (execution): their job.
        self.executions: dict[str, str] = {}
        self._jobs_deferred = 0
        self.open_project(project, self.project_name)
        self.members[(project, person)] = {"role": role, "status": "active", "id": 1}
        # The footprint of nobody (anonymous-access@1), in the context of who calls without a token.
        # (as queve's: a keyed hash of their address, 64 hexadecimal characters).
        self.visitor = hashlib.sha256(b"visitor-1").hexdigest()
        # The key of the service in the gateway (the models of the platform: Connection.platform_key), and the Bearer
        # of each request to the models, in order.
        self.platform_key = f"platform-{service}"
        self.model_auth: list[str] = []
        uses = [u for s in self.manifest.get("service", []) for u in s.get("uses", [])]
        self.models = doubles.Double(uses, models)
        self.requests: list[tuple[str, str]] = []
        self.events: list[dict] = []
        self.deletions: list[dict] = []
        self.audits: list[dict] = []
        self.notices: list[tuple[str, str]] = []
        # The federated identities (identities.py), by (project, subject): a test may set the `left_at` of one (an ISO
        # instant) for who left the project; and who may not use the service now (`not_allowed`, their subjects).
        self.identities: dict[tuple[str, str], dict] = {}
        self.not_allowed: set[str] = set()
        self.jobs: dict[str, dict] = {}
        # The model by default of each use, as the catalog of compute of queve (its context and GET models).
        self.uses: dict[str, str] = dict(doubles.MODELS)
        # How each model that reasons is asked not to, and for which types of request (GET default-models).
        self.reasoning: dict[str, dict] = copy.deepcopy(doubles.REASONING)
        self.now: set[str] = set()                    # the jobs asked «now»: they reserve at the interactive price
        # The interactive price of each model by concept (prices_json): the LLMs at 0.10 the 1.000 tokens, the rest
        # free until a test gives them one (queve.model_prices["stt"]["audio"] = 60).
        self.model_prices: dict[str, dict[str, float]] = {
            model: {c: 0.10 if family == "llm" else 0.0 for c, *_ in FAMILY_CONCEPTS[family]}
            for model, family in self.model_families().items()}
        # What the reservation of each job holds beyond what its parts measure: its `estimate` (jobs/queue/costs.py).
        self.margins: dict[str, float] = {}
        # The credits left to the person this week (None: without limit), which the jobs of the service reserve as in
        # queve (jobs/queue/quota.py, jobs/queue/costs.py).
        self.quota: float | None = None
        # Why the person cannot ask anything at once now (the refusal of GET /me/usage: their limit of 5 hours…).
        self.refusal = ""
        self.parts: dict[str, list[dict]] = {}
        self.files: dict[str, dict[str, bytes]] = {}
        # The files of queve (`file-…`, upload()): their bytes and whose they are, which the service reads by the
        # internal API (files/{file}/content) and gives to a job by their reference (inputs with {"file_id": …}).
        self.uploads: dict[str, dict] = {}
        # The references of local files that exist for the person (files.LocalFile): their bytes are nowhere in queve.
        self.local_files: set[str] = set()
        # What run() keeps of each job besides its JSON: its state (the metadata of queve), its results by format and
        # the division that it waits for (split of POST /jobs).
        self.states: dict[str, dict] = {}
        self.results: dict[str, dict] = {}
        self.splits: dict[str, dict] = {}
        # The API of the other services (peers.py): the answers programmed with peer(), and each call made.
        self.peers: dict[tuple[str, str, str], object] = {}
        self.peer_calls: list[dict] = []
        # The features that the test turns on or off (feature): the fixture queve answers them (features.py).
        self.features: dict[str, bool] = {}
        self.capabilities = set(capabilities.PLATFORM)
        self._keys: dict[tuple[str, str], tuple[int, bytes]] = {}
        self._destroyed: set[int] = set()
        # Each signed link: its path and who signed it (person, project).
        self._links: dict[str, tuple[str, tuple[str, str], int | None]] = {}
        self._events = 0                                  # the events emitted (emit), to number them
        self.people = {person: {"subject": person, "name": self.person_name, "email": f"{person}@example.org",
                                "is_staff": False, "is_active": True}}

    # -- What a test says -----------------------------------------------------------------------------------------

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    @property
    def role(self) -> str:
        """The role of the person of the constructor in its project."""
        return self.members[(self.project, self.person)]["role"]

    @role.setter
    def role(self, value: str) -> None:
        self.members[(self.project, self.person)]["role"] = value

    def open_project(self, project: str, name: str = later("Project"), *, status: str = "active", personal: bool = False,
                     services=None, api=None, models=None, members_create=(), storage_mb: int | None = None,
                     address: str | None = None) -> str:
        """A project of the world of the test (or the same one, changed): its state ("active", "closed", "deleting",
        "deleted"), the services that it offers (those of the catalog of queve; None: all those of the manifest) and,
        of them, by API (None: those of the manifest with `api`), the models of its chat (None: that of the double),
        those whose members create (its `members_create`), its room in MB and its name in the address. Returns its
        identifier."""
        self.projects[project] = {"name": t(name), "status": status, "personal": personal,
                                  "services": None if services is None else list(services),
                                  "api": None if api is None else list(api),
                                  "models": [doubles.MODELS["chat"]] if models is None else list(models),
                                  "members_create": list(members_create), "storage_mb": storage_mb,
                                  "address": address}
        self._changed()
        return project

    def _changed(self) -> None:
        """The world changed: what the connection of the fixture keeps of queve (its cache of the context and the public
        API) is forgotten, as if it had expired, so the next request reads the world of now."""
        connection = getattr(self, "connection", None)
        if connection is not None:
            connection.cache.clear()

    def join(self, person: str, project: str | None = None, role: str = "member", *, status: str = "active",
             name: str | None = None, email: str | None = None) -> str:
        """The person, a member of the project (by default, that of the constructor) with that role ("owner" or
        "member") and state ("active", "suspended", "pending"); again, changed. Returns their token of context there
        (their key: key_of)."""
        project = project or self.project
        if project not in self.projects:
            self.open_project(project)
        self.people.setdefault(person, {"subject": person, "name": name or person,
                                        "email": email or f"{person}@example.org", "is_staff": False,
                                        "is_active": True})
        before = self.members.get((project, person), {})
        self.members[(project, person)] = {"role": role, "status": status,
                                           "id": before.get("id", len(self.members) + 1)}
        if (project, person) in self.identities:          # back: their identity is theirs again, as in queve
            self.identities[(project, person)]["left_at"] = None
        self._changed()
        return self.token_of(person, project)

    def leave(self, person: str, project: str | None = None, *, at: datetime | None = None) -> None:
        """The person is no longer a member of the project: their token and their key there no longer count, and their
        federated identity there says when they left (`at`, now by default), as queve marks it."""
        project = project or self.project
        self.members.pop((project, person), None)
        if (project, person) in self.identities:
            self.identities[(project, person)]["left_at"] = _iso(at or datetime.now(UTC))
        self._changed()

    def emit(self, type: str, project: str | None = None, data: dict | None = None, *, receiver=None,
             id: str | None = None) -> tuple[int, dict]:
        """An event of queve delivered to the service (its [[consumer]]), as queve sends it (events/webhooks.py): its
        JSON signed with the key of the events, with the credential of the process and its delivery. `project`, that
        of the constructor by default ("" for none: null in the envelope). Its status and its answer."""
        from queve_common import webhooks
        from queve_common.internal import TOKEN

        from . import web

        self._events += 1
        uid = id or f"evt_qdouble{self._events:06d}"
        # As queve: `project` of the envelope, the identifier (null for an event that is not of a project), which the
        # data of an event of a project repeat in `slug`.
        project = (self.project if project is None else project) or None
        data = {"slug": project, **(data or {})} if project else dict(data or {})
        raw = json.dumps({"id": uid, "type": type, "project": project,
                          "data": data, "created_at": _iso(datetime.now(UTC))},
                         ensure_ascii=False, sort_keys=True).encode()
        headers = {"Content-Type": "application/json", webhooks.SIGNATURE: webhooks.sign(self.events_key, raw),
                   webhooks.EVENT: type, webhooks.DELIVERY: uid, TOKEN: self.credential}
        if receiver is None:
            receiver = web.receiver(self.service)
            # It answers with the connection of the double, as web.hook_urls gives it in each call (as run()).
            if getattr(self, "connection", None) is not None:
                receiver.connection = self.connection
        return receiver.handle("POST", "/events", headers, raw)

    def staff(self, person: str, on: bool = True, *, name: str | None = None) -> None:
        """The person, of the administration (is_staff): they see and manage every project that is not deleted."""
        self.people.setdefault(person, {"subject": person, "name": name or person, "email": f"{person}@example.org",
                                        "is_staff": False, "is_active": True})
        self.people[person]["is_staff"] = bool(on)
        self._changed()

    def token_of(self, person: str, project: str | None = None) -> str:
        """The token of context of the person in the project (that of the constructor, for its person and project)."""
        found = (person, project or self.project)
        token = next((t for t, who in self.tokens.items() if who == found), f"token-{found[0]}-{found[1]}")
        self.tokens[token] = found
        return token

    def admin_token(self, person: str) -> str:
        """The token of context of a person of the administration without a project (that of the pages of the
        administration of queve, which list what is of every project)."""
        self.staff(person)
        self.tokens[f"admin-{person}"] = (person, "")
        return f"admin-{person}"

    def key_of(self, person: str, project: str | None = None) -> str:
        """The key of API of the person in the project."""
        found = (person, project or self.project)
        key = next((k for k, who in self.api_keys.items() if who == found), f"sk-{found[0]}-{found[1]}")
        self.api_keys[key] = found
        return key

    def execution(self, job: str, person: str | None = None, project: str | None = None) -> str:
        """The token of the execution of a deferred call of the job (docs/design/custom-services.md, 2.15), of the person
        in the project (those of the constructor): a token of context whose context says the job (ctx.deferred), and
        which is its own delegated token, as in queve."""
        found = (person or self.person, project or self.project)
        token = f"execution-{job}"
        self.tokens[token] = found
        self.executions[token] = job
        return token

    def defer(self, client, path: str, body=None, *, job: str | None = None, person: str | None = None,
              project: str | None = None, content_type: str = "application/json", headers: dict | None = None):
        """A deferred call to a route of the service (POST `path`, with the client of Django of the test), as queve runs
        it when there is room (the part call.service): the request as it came, with the token of the execution of
        `job` (a new one by default), Idempotency-Key and Queve-Deferred with the job. Its answer; the same `job`
        again is what a retry of queve sends."""
        if job is None:
            self._jobs_deferred += 1
            job = f"job-deferred-{self._jobs_deferred}"
        token = self.execution(job, person, project)
        data = json.dumps(body if body is not None else {}) if content_type == "application/json" \
            and not isinstance(body, (str, bytes)) else body
        extra = {f"HTTP_{k.upper().replace('-', '_')}": v for k, v in (headers or {}).items()}
        return client.post(path, data, content_type=content_type, HTTP_AUTHORIZATION=f"Bearer {token}",
                           HTTP_IDEMPOTENCY_KEY=job, HTTP_QUEVE_DEFERRED=job, **extra)

    def estimate(self, client, path: str, body=None, *, token: str | None = None,
                 content_type: str = "application/json") -> dict | None:
        """The question of the reservation of a deferred call to a route of the service (POST `path`, with the client
        of Django of the test), as queve asks it when it is ordered: the same request, with the credential of who
        orders it (the token of the constructor) and Queve-Estimate: 1. What queve reads of it ({"credits"},
        {"size", "unit"} or {"reserve", …}; with "deferrable": false, it refuses the order), or None if it does not answer with one (queve then reserves by the
        manifest). queve asks only a service whose [deferred] says `estimate = true`: without it, the test fails."""
        spec = self.manifest.get("deferred") if isinstance(self.manifest.get("deferred"), dict) else {}
        if spec.get("estimate") is not True:
            raise doubles.Unexpected("queve does not ask the routes of this service what to reserve: say it with "
                                     "`estimate = true` in [deferred] of its manifest")
        data = json.dumps(body if body is not None else {}) if content_type == "application/json" \
            and not isinstance(body, (str, bytes)) else body
        answer = client.post(path, data, content_type=content_type,
                             HTTP_AUTHORIZATION=f"Bearer {token or self.token}", HTTP_QUEVE_ESTIMATE="1")
        try:
            found = answer.json() if answer.status_code == 200 else None
        except ValueError:
            return None
        return found if isinstance(found, dict) else None

    def destroy(self, project: str) -> None:
        """The keys of the data of a project destroyed, as when it is deleted."""
        self._destroyed |= {key_id for (p, _), (key_id, _) in self._keys.items() if p == project}

    def feature(self, name: str, on: bool = True) -> None:
        """A feature of the deployment on or off in this test (FEATURE_<NAME> in queve), alone or installed."""
        self.features[name] = bool(on)

    def lack(self, *names: str) -> None:
        """A platform without those capabilities (capabilities.PLATFORM)."""
        self.capabilities -= set(names)

    def peer(self, service: str, method: str, path: str, answer, status: int = 200) -> None:
        """What the API of another service (`service`: its app) answers to `method` `path` (under /internal/<service>/
        v1/api/, without its query): a JSON, or a function of the call ({"method", "path", "params", "body", "caller",
        "person"}) that returns it or (status, JSON). A call that is not programmed fails the test."""
        self.peers[(service, method.upper(), path.strip("/"))] = (answer, status)

    def complete(self, job_id: str, outputs: list[bytes | str] | None = None) -> dict:
        """The parts of a job of the service ended, each with its output (in order), as the workers would."""
        for part, output in zip(self.parts.get(job_id, []), outputs or [], strict=False):
            data = output.encode() if isinstance(output, str) else output
            # Its output, also a file of the job (parts/<seq>.out, as queve names it), which a hook reads.
            name = f"parts/{part['seq']}.out"
            self.files[job_id][name] = data
            part.update(status="completed", output=name)
        for part in self.parts.get(job_id, []):
            part["status"] = "completed"
        job = self.jobs[job_id]
        job["progress"] = {"parts_total": len(self.parts[job_id]), "parts_done": len(self.parts[job_id]),
                           "percent": 100}
        job["status"] = "merging"
        return job

    def upload(self, data: bytes | str, name: str = "", content_type: str = "application/octet-stream", *,
               field: str = "file", project: str | None = None, person: str | None = None) -> dict:
        """A file uploaded to queve by a person (by default, that of the constructor) in a project, as POST
        /api/queve/v1/jobs keeps it for a type of the service (portal/jobs/files/files.py): its reference, as the hook
        `create` gets it in `files` (FileReference of queve-hooks-v1.yaml)."""
        data = data.encode() if isinstance(data, str) else bytes(data)
        file_id = f"file-qdouble{len(self.uploads) + 1:012d}"
        self.uploads[file_id] = {"data": data, "project": project or self.project, "person": person or self.person, "name": name}
        return {"field": field, "id": file_id, "name": name, "size": len(data), "content_type": content_type,
                "sha256": hashlib.sha256(data).hexdigest()}

    def order(self, type_: str, fields: dict | None = None, files: dict | None = None, *, estimate_only: bool = False,
              receiver=None, token: str | None = None) -> dict:
        """POST /api/queve/v1/jobs with a type of the service, as queve passes it on: the hook `create` with the context
        of the person of `token` (by default, that of the constructor) and its files, each uploaded first (upload) and
        given by its reference. `files`: by their field, (name, type, bytes), or a list of those for several in the
        same field. What the hook answers (`job`, `parts` or `split`, or `refused`)."""
        if receiver is None:
            from . import web

            receiver = web.receiver(self.service)
            if getattr(self, "connection", None) is not None:
                receiver.connection = self.connection
        token = token or self.token
        person, project = self.tokens[token]
        context = json.loads(self._context({"request": {"method": "POST", "path": "/api/queve/v1/jobs",
                                                         "headers": {"authorization": f"Bearer {token}"}},
                                             "delegate": True}).content)
        given = []
        for field, found in (files or {}).items():
            for name, kind, data in (found if isinstance(found, list) else [found]):
                given.append(self.upload(data, name, kind, field=field, project=project, person=person))
        meta = {"type": type_, "context": context, "fields": dict(fields or {}), "estimate_only": estimate_only,
                **({"files": given} if given else {})}
        headers = {"X-Queve-Service-Token": self.credential, "X-Queve-Delivery": f"create/{len(self.requests)}/"
                   f"{len(self.uploads)}/{time.monotonic_ns()}"}
        status, answer = receiver.handle("POST", f"/jobs/{type_}/create", headers, json.dumps(meta).encode())
        if status != 200:
            raise RuntimeError(f"{self.service}: the hook create of {type_} answered {status}: {answer}")
        return answer

    def run(self, job_id: str, outputs=None, *, receiver=None, failed: dict | None = None,
            timed_out: bool = False) -> dict:
        """A job of a type of the service carried to its end as queve's Distribution does (queve_common.jobs and
        portal/jobs/services/service_types.py), calling the hooks of its type in the receiver of the service: its division (the part
        `split` of POST /jobs, then on_split), each part ended with its output and on_part_done (also the parts that
        those add, reserved as queve: grow()), then finish, which gives the part that joins them (it runs, then
        on_merge with its output) or nothing, and else on_merge without a part (not for the pattern "hooks"). What
        each hook answers changes the job as in queve (its params, its state, its results), and a hook that rejects
        the division or fails the merge fails the job. Returns the job (completed, or failed with its error).

        `outputs`: the output of each part as it runs (bytes or text), a list in order (the division and the merge
        part too) or a function of the part; `failed`: the parts that fail, by their seq, with their error (no
        on_part_done, as in queve); `timed_out`: what its hooks see in `timed_out`. `receiver`: that of the service
        (by default, web.receiver of the service of the double, which answers with its connection)."""
        if receiver is None:
            from . import web

            receiver = web.receiver(self.service)
            # It answers with the connection of the double (its credential), as web.hook_urls gives it in each call.
            if getattr(self, "connection", None) is not None:
                receiver.connection = self.connection
        job = self.jobs[job_id]
        kind = job["type"]
        pattern = next((t.get("pattern", "hooks") for t in self.manifest.get("job_type", []) if t.get("name") == kind),
                       "hooks")
        given = list(outputs) if outputs is not None and not callable(outputs) else []
        failed = dict(failed or {})
        self.states.setdefault(job_id, {})
        self.results.setdefault(job_id, {})

        def output_of(part: dict) -> bytes:
            value = outputs(part) if callable(outputs) else (given.pop(0) if given else b"")
            return value.encode() if isinstance(value, str) else (value or b"")

        def end(part: dict) -> bool:
            """A part ended as a worker would end it: its output, a file of the job; or failed (False)."""
            if part["seq"] in failed:
                part.update(status="failed", error=str(failed[part["seq"]]), output="")
                return False
            data = output_of(part)
            name = f"parts/{part['seq']}.out"
            self.files[job_id][name] = data
            part.update(status="completed", output=name)
            done = sum(1 for p in self.parts[job_id] if p["status"] in ("completed", "failed"))
            job["progress"] = {"parts_total": len(self.parts[job_id]), "parts_done": done,
                               "percent": int(100 * done / max(len(self.parts[job_id]), 1))}
            return True

        def hook(name: str, part: dict | None = None) -> dict | None:
            """A hook of the type, as queve calls it: None if the type does not have it; the job changed with its
            answer; RuntimeError if the service failed, _Refused if it refused."""
            call = {"job": {"id": job_id, "type": kind, "project": job["project"], "subject": job["subject"],
                            "status": job["status"], "params": job["params"], "state": self.states[job_id],
                            "results": self.results[job_id], "timed_out": timed_out},
                    **({"part": dict(part)} if part is not None else {})}
            headers = {"X-Queve-Service-Token": self.credential,
                       "X-Queve-Delivery": f"{job_id}/{name}/{part['id'] if part is not None else ''}"}
            status, answer = receiver.handle("POST", f"/jobs/{kind}/{name}", headers, json.dumps(call).encode())
            if status == 404 and (answer.get("error") or {}).get("code") == "not_found":
                return None
            if status != 200:
                raise RuntimeError(f"{self.service}: the hook {name} of {kind} answered {status}: "
                                   f"{(answer.get('error') or {}).get('message', '')}")
            if "refused" in answer:
                raise _Refused(str((answer["refused"].get("error") or {}).get("message") or "Rechazado."))
            if "params" in answer:
                job["params"] = dict(answer["params"])
            if "state" in answer:
                self.states[job_id] = dict(answer["state"])
            if "results" in answer:
                self.results[job_id] = dict(answer["results"])
            return answer

        def add(parts) -> bool:
            """The parts that a hook added, reserved as queve; False if the job failed by its cap or the quota."""
            if parts:
                self.grow(job_id, parts)
            return job["status"] != "failed"

        job["status"] = "running"
        if job_id in self.splits:
            spec = self.splits.pop(job_id)
            self._add_parts(job_id, [spec], {})
            split = self.parts[job_id][-1]
            ended = end(split)
            try:
                answer = hook("on_split", split) if ended else None
            except _Refused as e:
                return self.fail(job_id, str(e))
            if ended and answer is None:
                raise AssertionError(f"the type {kind} splits, and its service has no on_split")
            if not add((answer or {}).get("parts")):
                return job
        while (queued := [p for p in self.parts[job_id] if p["status"] == "queued"]):
            part = queued[0]
            if end(part) and not add((hook("on_part_done", part) or {}).get("parts")):
                return job
        job["status"] = "merging"
        try:
            answer = hook("finish")
            if answer is None:
                if pattern != "hooks":
                    hook("on_merge")
            elif answer.get("parts"):
                self._add_parts(job_id, answer["parts"][:1], {})
                merge = self.parts[job_id][-1]
                if end(merge):
                    hook("on_merge", merge)
        except (_Refused, RuntimeError) as e:
            return self.fail(job_id, t("The result could not be put together ({0}).", e))
        return self.finish(job_id, sorted(self.results[job_id]) or None)

    # -- The requests ---------------------------------------------------------------------------------------------

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append((request.method, path))
        if (needed := capabilities.needed_by(path)) and needed not in self.capabilities:
            error = capabilities.absent(needed)
            return httpx.Response(error.status, json=error.as_json())
        if path.startswith("/api/openai/"):
            given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            self.model_auth.append(given)
            if not given:           # as the door: a request to the models is always of someone
                response = _error(401, t("The token is missing, or it is not valid here."), "missing_token")
                response.headers["WWW-Authenticate"] = "Bearer"
                return response
            if path.startswith("/api/openai/v1/files"):
                return self._openai_files(request, path[len("/api/openai/v1/files"):].strip("/"), given)
            return self.models.handle(request)
        if path.startswith(INTERNAL_API + "/"):
            if request.headers.get("X-Queve-Service-Token") != self.credential:
                return _error(403, t("The credential of the process is missing."), "forbidden", "permission_error")
            if request.headers.get("X-Queve-Service") != self.service:
                return _error(403, t("The process does not host that service."), "service_not_hosted", "permission_error")
            return self._internal(request, path[len(INTERNAL_API) + 1:])
        if path.startswith(QUEVE + "/"):
            return self._public(request, path[len(QUEVE):])
        if path.startswith("/internal/") and "/v1/api/" in path:
            return self._peer(request, path)
        return _error(404, t("The double does not know {0}.", path), "not_found")

    def _peer(self, request: httpx.Request, path: str) -> httpx.Response:
        """A call to the API of another service (peers.py), as that service would take it: with the credential of the
        process and the name of who calls, and only to one that the manifest says that it uses."""
        service, _, rest = path[len("/internal/"):].partition("/v1/api/")
        if request.headers.get("X-Queve-Service-Token") != self.credential:
            return _error(403, t("The credential of the process is missing."), "forbidden", "permission_error")
        uses = {u for s in self.manifest.get("service", []) for u in s.get("uses", [])}
        if f"service:{service}" not in uses:
            raise doubles.Unexpected(f"the service asked the API of {service}, but its manifest does not say that it "
                                     f"uses it: add 'service:{service}' to `uses` of its [[service]]")
        auth = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        prefix = "delegated-"
        person = auth[len(prefix):].rsplit("-", 1)[0] if auth.startswith(prefix) else \
            self.tokens[auth][0] if auth in self.executions else ("" if not auth else None)
        if person is None:
            return _error(401, t("The delegated token is not valid or has expired."), "invalid_token", "authentication_error")
        call = {"service": service, "method": request.method, "path": rest.strip("/"),
                "params": {k: request.url.params.get_list(k) for k in request.url.params},
                "body": json.loads(request.content) if request.content else None,
                "caller": request.headers.get("X-Queve-Service", ""), "person": person}
        self.peer_calls.append(call)
        programmed = self.peers.get((service, request.method, call["path"]))
        if programmed is None:
            raise doubles.Unexpected(f"the double has no answer for {request.method} {path} of {service}: give it "
                                     f"with queve.peer({service!r}, {request.method!r}, {call['path']!r}, …)")
        answer, status = programmed
        if callable(answer):
            answer = answer(call)
            if isinstance(answer, tuple):
                status, answer = answer
        return httpx.Response(status, json=answer)

    # -- The internal API --------------------------------------------------------------------------------------

    def _internal(self, request: httpx.Request, op: str) -> httpx.Response:
        body = json.loads(request.content or b"{}") if request.method != "GET" else {}
        if op == "context" and request.method == "POST":
            return self._context(body)
        if op == "default-models" and request.method == "GET":
            return httpx.Response(200, json={"models": dict(self.uses), "reasoning": copy.deepcopy(self.reasoning),
                                             "capabilities": sorted(self.capabilities)},
                                  headers={"Cache-Control": "private, max-age=300"})
        if op == "data-keys" and request.method == "POST":
            return self._data_keys(body)
        if op == "events" and request.method == "POST":
            declared = {e.get("name") for e in self.manifest.get("event", [])}
            if body.get("type") not in declared:
                return _error(422, t("«{0}» is not an event that the manifest declares.", body.get('type')), "unknown_event")
            if all(e["id"] != body["id"] for e in self.events):
                self.events.append(body)
            return httpx.Response(202, json={"id": body["id"]})
        if op == "deletion" and request.method == "POST":
            if body.get("project") not in self.projects:
                return _error(404, t("That project does not exist."), "not_found")
            if not body.get("check"):
                self.deletions.append(body)
            return httpx.Response(200, json={"deleted": bool(self.deletions)})
        if op == "audit" and request.method == "POST":
            self.audits.append(body)
            return httpx.Response(204)
        if op.startswith("identities"):
            return self._identities(request, op, body)
        if op.startswith("files/") and op.endswith("/content") and request.method == "GET":
            return self._file_content(request, op[len("files/"):-len("/content")])
        if op.startswith("files/") and op.endswith("/location") and request.method == "GET":
            # It has no repositories: no way gets there, and the file is read by its content.
            file_id = op[len("files/"):-len("/location")]
            return _error(409, t("No way leads to this file."), "not_reachable") if file_id in self.uploads else \
                _error(404, t("The file {0} does not exist.", file_id), "not_found")
        return _error(404, t("The double does not know /internal/v1/{0}.", op), "not_found")

    def _file_content(self, request: httpx.Request, file_id: str) -> httpx.Response:
        """A file of queve given to the service (upload), whole or a range (Range), as portal/jobs/files/files.py."""
        found = self.uploads.get(file_id)
        if found is None:
            return _error(404, t("The file {0} does not exist.", file_id), "not_found")
        data = found["data"]
        return _ranged(request, data, {"X-Queve-File-Sha256": hashlib.sha256(data).hexdigest()})

    def _openai_files(self, request: httpx.Request, rest: str, token: str) -> httpx.Response:
        """/v1/files, the files of the person of the token in its project (portal/jobs/api/files.py): what the SDK asks for
        (ctx.files), with the same uploads that are given to the hooks."""
        whom = self.identity_of(token)
        if whom is None:
            return _error(401, t("The context token is not valid or has expired."), "invalid_token", "authentication_error")
        person, project = whom

        def as_json(file_id: str) -> dict:
            found = self.uploads[file_id]
            return {"id": file_id, "object": "file", "bytes": len(found["data"]), "created_at": int(time.time()),
                    "filename": found.get("name", ""), "purpose": "user_data", "status": "processed", "expires_at": None,
                    "status_details": None}

        if request.method == "POST" and not rest:
            source = Spool.of(request.content)
            file = next((f for f in forms.fields(source, request.headers.get("content-type", "")) if f.name == "file"), None)
            if file is None:
                return _error(400, t("The file is missing (the field file)."), "missing_file")
            given = self.upload(forms.value(source, file), file.filename or "", project=project, person=person)
            return httpx.Response(200, json=as_json(given["id"]))
        file_id, _, what = rest.partition("/")
        found = self.uploads.get(file_id)
        if found is None or (found["person"], found["project"]) != (person, project):
            return _error(404, t("The file {0} does not exist.", file_id), "not_found")
        if request.method == "DELETE":
            del self.uploads[file_id]
            return httpx.Response(200, json={"id": file_id, "object": "file", "deleted": True})
        return _ranged(request, found["data"]) if what == "content" else httpx.Response(200, json=as_json(file_id))

    def _person(self, person: str | None = None) -> dict:
        return self.people[person or self.person]

    def _project(self, project: str | None = None) -> dict:
        return self.projects[project or self.project]

    def _membership(self, project: str, person: str) -> dict | None:
        return self.members.get((project, person))

    def _active(self, project: str) -> bool:
        return self.projects.get(project, {}).get("status") == "active"

    def _manages(self, project: str, person: str | None) -> bool:
        """As queve (projects/access.py, can_manage): the administration in a project that is not deleted, or an active
        owner of an open project."""
        if person is None or project not in self.projects:
            return False
        if self._person(person).get("is_staff"):
            return self.projects[project]["status"] != "deleted"
        me = self._membership(project, person)
        return me is not None and me["role"] == "owner" and me["status"] == "active" and self._active(project)

    def _permissions(self, project: str, person: str | None) -> dict:
        """What the person may do in the project (the permissions of the context, as queve gives them)."""
        if person is None or project not in self.projects:
            return {"view": False, "manage": False, "create": []}
        me = self._membership(project, person)
        manage = self._manages(project, person)
        # As queve (projects/access.py, can_create): who manages, in every offered service where one creates; an active
        # member, in those whose members the project lets create. In the order of the offer.
        effective = self._effective(project)
        active = me is not None and me["status"] == "active"
        create = [s for s in effective["services"] if s in self._creatable() and self._active(project)
                  and (manage or (active and s in effective["members_create"]))]
        return {"view": me is not None or bool(self._person(person).get("is_staff")), "manage": manage,
                "create": create}

    def _creatable(self) -> set[str]:
        return set(CREATABLE) | {s["id"] for s in self.manifest.get("service", []) if s.get("member_creation")}

    def _scopes(self, project: str, person: str | None, via: str = "") -> list[str]:
        if via == "key":
            return list(MEMBER_SCOPES)
        if person is None or project not in self.projects:
            return []
        if self._manages(project, person) and via != "link":
            return list(OWNER_SCOPES)
        me = self._membership(project, person)
        if me is None or self.projects[project]["status"] == "deleted":
            return []
        return list(MEMBER_SCOPES) if me["status"] == "active" else ["projects:member"]

    def project_json(self, project: str | None = None) -> dict:
        """The project as the context gives it (Project of the internal API: ProjectForMember, and its storage)."""
        pid = project or self.project
        found = self._project(pid)
        return {"id": pid, "url": f"/p/{pid}/", "address": found["address"], "name": found["name"],
                "status": found["status"], "personal": found["personal"], "in_force": found["status"] == "active",
                "is_deleting": found["status"] == "deleting", "ends_on": None, "effective": self._effective(pid),
                "storage_mb": found["storage_mb"]}

    def _services(self, project: str | None = None) -> tuple[list[str], list[str]]:
        found = self.manifest.get("service", [])
        services, api = [s["id"] for s in found if s.get("web", True)], [s["id"] for s in found if s.get("api")]
        only_api = {s["id"] for s in found if not s.get("web", True)}
        found = self.projects.get(project or self.project, {})
        offered = found.get("services")
        if offered is not None:
            # Those that the project offers, also of other services (the speech, the chat), as queve says them.
            services, api = list(offered), [s for s in api if s in offered]
        if found.get("api") is not None:
            api = [s for s in found["api"] if s in services or s in only_api]
        return services, api

    def identity_of(self, given: str) -> tuple[str, str] | None:
        """The person and the project of a token of context, a delegated token or a key of API, or None."""
        if given in self.tokens:
            return self.tokens[given]
        if given in self.api_keys:
            return self.api_keys[given]
        if given.startswith("delegated-") and "-" in given[len("delegated-"):]:
            person, project = given[len("delegated-"):].rsplit("-", 1)
            if (project, person) in self.members or (person in self.people and self.people[person].get("is_staff")):
                return person, project
        return None

    def _who(self, body: dict) -> tuple[str, dict | None, tuple[str, str] | None]:
        headers = body["request"].get("headers") or {}
        auth = headers.get("authorization", "")
        if set(headers) - {"authorization", "origin", "x-forwarded-for"}:
            return "invalid", None, None
        if body.get("access") is not None:
            # Only for the path that was signed, as queve's (identity/links.py, read).
            path, who, until = self._links.get(body["access"], ("", None, None))
            if until is not None and until <= time.time():
                path = ""
            if who is not None and path == body["request"].get("path"):
                return "link", None, who
            return "refused", {"status": 401, "error": {"message": t("The link is not valid or has expired."),
                                                        "type": "authentication_error", "code": "invalid_token"}}, None
        if auth:
            given = auth.removeprefix("Bearer ").strip()
            # The delegated token is a token of context of the person: another service that gets it (peers.py) asks
            # their context with it, as queve takes it.
            who = self.identity_of(given)
            if who is not None and given not in self.api_keys:
                return "context", None, who
            if who is not None and body.get("keys"):
                return "key", None, who
            return "refused", {"status": 401, "headers": {"WWW-Authenticate": "Bearer"},
                               "error": {"message": t("That token is not valid."), "type": "authentication_error",
                                         "code": "invalid_token"}}, None
        return "anonymous", None, None

    def _context(self, body: dict) -> httpx.Response:
        if not isinstance(body.get("request"), dict):
            return _error(400, "«request»: {method, path, query, headers}.", "invalid_request")
        via, refusal, who = self._who(body)
        if via == "invalid":
            return _error(400, t("«request.headers»: only authorization, origin, x-forwarded-for, in lower case (never the session of "
                                 "the web)."), "invalid_request")
        if refusal is not None:
            return httpx.Response(200, json={"refusal": refusal}, headers={"Cache-Control": "private, max-age=0"})
        ref = body.get("project") or ""
        subject, own = who if who is not None else (None, "")
        person = None if subject is None else self._person(subject)
        # A token is of its project: another one is not found, as in queve.
        pid = (ref if ref in self.projects and (not own or ref == own) else "") if ref else own
        # Those of the person in the project of their token when the one asked is not theirs: then the refusal is
        # that of the project (404), as queve answers it.
        scopes = self._scopes(pid or own, subject, via) if (pid or own) else []
        scope = body.get("scope")
        if scope and scope not in scopes and {"projects:member": "projects:read",
                                              "projects:act": "projects:write"}.get(scope) not in scopes:
            status, message, code = (401, t("The token is missing."), "missing_token") if person is None else \
                (403, t("With your role in the project you do not have the permission «{0}».", scope), "not_allowed")
            return httpx.Response(200, json={"refusal": {"status": status, "error": {
                "message": message, "type": "invalid_request_error", "code": code}}})
        audit = {"via": via, **({"client": self.service} if via in ("context", "link") else {})}
        found: dict = {"via": via, "person": person, "project": None, "role": None, "seen_as": None,
                       "permissions": {"view": False, "manage": False, "create": []}, "scopes": scopes,
                       "audit": audit, "models": dict(self.uses)}
        anonymous = "anonymous-access@1" in self.manifest.get("capabilities", [])
        until = _iso(datetime.now(UTC) + timedelta(seconds=300))
        me = self._membership(pid, subject) if pid and subject else None
        if ref and via == "anonymous" and anonymous and ref in self.projects and \
                self.projects[ref]["status"] != "deleted":
            # Nobody on a project of a service with anonymous-access@1: a visitor, with the token of its public use.
            found.update(project=self.project_json(ref), seen_as="visitor", visitor=self.visitor)
            if body.get("delegate") and self._active(ref):
                found["token"] = {"value": f"public-{ref}", "expires_at": until}
        elif (ref and not pid) or (ref and person is None):
            found["project_refusal"] = {"status": 404, "error": {"message": t("That project does not exist."),
                                                                 "type": "invalid_request_error", "param": None,
                                                                 "code": "not_found"}}
        elif person is not None and pid:
            seen_as = None if me is not None else "admin" if person.get("is_staff") else "visitor"
            found.update(project=self.project_json(pid), role=me["role"] if me else None, seen_as=seen_as,
                         permissions=self._permissions(pid, subject))
            given = (body["request"].get("headers") or {}).get("authorization", "").removeprefix("Bearer ").strip()
            if via == "context" and given in self.executions:
                # The token of the execution of a deferred call: its job, and it is its own delegated token.
                found["job"] = self.executions[given]
                if body.get("delegate") and me is not None:
                    found["token"] = {"value": given, "expires_at": until}
            elif body.get("delegate") and (me is not None or person.get("is_staff")):
                found["token"] = {"value": f"delegated-{subject}-{pid}", "expires_at": until}
        if via == "anonymous" and anonymous:
            found["visitor"] = self.visitor      # as queve, on any route of the service (web/internal_services.py)
        seconds = 0 if via in ("key", "anonymous") else 60
        return httpx.Response(200, json=found, headers={"Cache-Control": f"private, max-age={seconds}"})

    def _key(self, project: str, person: str) -> tuple[int, bytes]:
        if (project, person) not in self._keys:
            self._keys[(project, person)] = (len(self._keys) + 81, os.urandom(32))
        return self._keys[(project, person)]

    def _data_keys(self, body: dict) -> httpx.Response:
        until = _iso(datetime.now(UTC) + timedelta(seconds=60))
        keys, gone = {}, []
        for owner in body.get("owners") or []:
            key_id, key = self._key(owner["project"], owner.get("subject", ""))
            if key_id not in self._destroyed:
                keys[key_id] = {"id": str(key_id), "owner": {"project": owner["project"],
                                                             "subject": owner.get("subject", "")},
                                "key": base64.b64encode(key).decode(), "expires_at": until}
        by_id = {key_id: (owner, key) for owner, (key_id, key) in self._keys.items()}
        for given in body.get("ids") or []:
            key_id = int(given) if str(given).isdigit() else -1
            if key_id not in by_id or key_id in self._destroyed:
                gone.append(str(given))
            elif key_id not in keys:
                owner, key = by_id[key_id]
                keys[key_id] = {"id": str(key_id), "owner": {"project": owner[0], "subject": owner[1]},
                                "key": base64.b64encode(key).decode(), "expires_at": until}
        return httpx.Response(200, json={"keys": list(keys.values()), "gone": gone},
                              headers={"Cache-Control": "private, max-age=60"})

    def _identities(self, request: httpx.Request, op: str, body: dict) -> httpx.Response:
        if "federated-identity@1" not in self.manifest.get("capabilities", []):
            return _error(403, t("The service does not declare the capability «federated-identity@1»."),
                          "capability_not_declared", "permission_error")
        if request.method == "DELETE":
            identity = op.split("/", 1)[1]
            self.identities = {k: v for k, v in self.identities.items() if v["identity"] != identity}
            return httpx.Response(204)
        if request.method == "GET":
            query = request.url.params
            left_before = query.get("left_before")
            projects = [p for p in query.get_list("project") if p]
            if len(projects) > 100:                      # as queve
                return _error(400, t("«project»: 100 projects at once at most."), "invalid_value")
            found = [i for i in self.identities.values()
                     if (not projects or i["project"] in projects) and query.get("subject") in (None, "", i["subject"])
                     and (not left_before or (i["left_at"] is not None and i["left_at"] < left_before))]
            return httpx.Response(200, json={"identities": found})
        owner = (body["project"], body["subject"])
        if owner not in self.members or not self._active(owner[0]) or owner[1] in self.not_allowed:
            return _error(403, t("That person cannot use the service in that project now."), "not_allowed",
                          "permission_error")
        identity = hashlib.sha256(f"{self.service}/{owner[0]}/{owner[1]}".encode()).hexdigest()[:32]
        person = self.people.get(owner[1], {"name": "", "email": ""})
        # Its claims, as queve gives them (identity/identities.py, claims): the name carries the project.
        found = self.identities.setdefault(owner, {
            "project": owner[0], "subject": owner[1], "identity": identity, "left_at": None,
            "claims": {"sub": identity, "email": f"{identity}@chat.invalid", "email_verified": True,
                       "name": f"{self.projects[owner[0]]['name']} · {person['name']}",
                       "preferred_username": f"{owner[0]}-{identity[:8]}"}})
        return httpx.Response(200, json=found, headers={"Cache-Control": "private, max-age=300"})

    # -- The public API -------------------------------------------------------------------------------------------

    def _caller(self, request: httpx.Request) -> tuple[str, bool]:
        """Who asks the public API: the credential of the person ("key", "context" for the token of context and the
        delegated one, "" without one or with one that does not count) and whether it carries that of the process."""
        auth = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        person = "" if not auth or self.identity_of(auth) is None else "key" if auth in self.api_keys else "context"
        process = request.headers.get("X-Queve-Service-Token") == self.credential and \
            request.headers.get("X-Queve-Service") == self.service
        return person, process

    def _whom(self, request: httpx.Request) -> tuple[str, str]:
        """The person and the project of who calls the public API on their behalf (those of the constructor, for the
        process)."""
        auth = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        return self.identity_of(auth) or (self.person, self.project)

    def _admit(self, request: httpx.Request, path: str) -> tuple[str | None, httpx.Response | None]:
        """Who calls, as the route takes it (SECURITY): "person" or "process", or the refusal of queve."""
        person, process = self._caller(request)
        route = route_of(request.method, path)
        allowed = SECURITY.get(route, {"key", "context", "process"})
        if person and process and f"{person}+process" in allowed:
            return "person", None
        if person and person in allowed:
            return "person", None
        if process and "process" in allowed:
            return "process", None
        if person == "key" and route == ("POST", "/me/links"):
            # As queve: a key counts as the person here, but a signed link is for a token of context.
            return None, _error(403, t("Signed links are for who calls with a context token: with a key, send your header."),
                                "not_allowed_for_token", "permission_error")
        if person and not {"key", "context"} & allowed and not (person == "key" and route in KEY_NOT_A_TOKEN):
            return None, _error(403, t("This route is only for the credential of the process."), "forbidden", "permission_error")
        if process and not person:
            return None, _error(401, t("This route is on behalf of a person: their token is missing."), "missing_token")
        response = _error(401, t("The token is missing, or it is not valid here."), "missing_token")
        response.headers["WWW-Authenticate"] = "Bearer"
        return None, response

    def _public(self, request: httpx.Request, path: str) -> httpx.Response:
        caller, refused = self._admit(request, path)
        if refused is not None:
            return refused
        if path == "/jobs" or path.startswith("/jobs/"):
            return self._jobs(request, path, caller)
        if request.method == "GET":
            found = self._read(request, path, caller)
            if found is not None:
                return found
        if path == "/me/links" and request.method == "POST":
            asked = json.loads(request.content or b"{}")
            given, until = asked.get("path", ""), asked.get("expires_at")
            if not str(given).startswith("/api/"):
                return _error(400, t("Only routes of the API are signed."), "invalid_path")
            if until is not None and (type(until) is not int or until < 0):
                return _error(400, t("«expires_at»: Unix seconds."), "invalid_body")
            access = "double-" + hashlib.sha256(str(given).encode()).hexdigest()[:16]
            self._links[access] = (str(given).split("?", 1)[0], self._whom(request), until)
            return httpx.Response(201, json={"link": f"{given}?access={access}"})
        if path.startswith("/people/") and path.endswith("/notices") and request.method == "POST":
            subject = path.split("/")[2]
            if subject not in self.people:
                return _error(404, t("That person is not a member of any project that offers this service."),
                              "not_found")
            self.notices.append((subject, json.loads(request.content)["message"]))
            return httpx.Response(201)
        if path.startswith("/files/"):
            return _error(403, t("This project has no direct access to the storage: the administration gives it. Use /v1/files, "
                                 "/v1/uploads and /v1/files/{id}/content."), "direct_access_required", "permission_error")
        return _error(404, t("The double does not answer {0} {1}{2}.", request.method, QUEVE, path), "not_found")

    def full_project(self, project: str | None = None) -> dict:
        pid = project or self.project
        found = self._project(pid)
        services, api = self._services(pid)
        own = {"services": services, "api": api}
        now = _iso(datetime.now(UTC) - timedelta(days=30))
        members = [(person, m) for (p, person), m in self.members.items() if p == pid]
        return {"id": pid, "url": f"/p/{pid}/", "name": found["name"], "summary": "",
                "description": "", "status": found["status"], "personal": found["personal"],
                "address": found["address"], "ends_on": None, "in_force": found["status"] == "active",
                "is_deleting": found["status"] == "deleting", "origin": "", "external_id": "",
                "conditions": {"services": own["services"], "member_creation": list(found["members_create"]),
                               "api": own["api"], "api_models": [], "models": list(found["models"]), "quota_week": None,
                               "quota_5h": None, "renews": {"weekday": 0, "time": None}, "priority": "medium",
                               "storage_mb": found["storage_mb"], "api_rpm": None, "api_tpm": None},
                "offer": {"services": own["services"], "member_creation": list(found["members_create"]),
                          "api": own["api"], "api_models": [], "models": list(found["models"])},
                "sharing": {"margin": None, "member_limit_week": None, "member_limit_5h": None},
                "join": {"open": False, "auto": False},
                "effective": self._effective(pid),
                "members": {"active": sum(1 for _, m in members if m["status"] == "active"),
                            "pending": sum(1 for _, m in members if m["status"] == "pending"),
                            "owners": [person for person, m in members if m["role"] == "owner"
                                       and m["status"] == "active"]},
                "tags": {}, "sync": {"state": "ok", "error": ""}, "created_at": now, "closed_at": None, "deleted_at": None}

    def _reaches(self, project: str) -> bool:
        """Whether the credential of the process reaches the project, as in queve (projects/process.py, reach): it has
        any service of the catalog of the service (its [[service]]; an app without them, by its own name), by the web
        or by API."""
        mine = [s["id"] for s in self.manifest.get("service", [])] or [self.service]
        services, api = self._services(project)
        return bool(set(mine) & (set(services) | set(api)))

    def _effective(self, project: str | None = None) -> dict:
        services, api = self._services(project)
        create = [s for s in self.projects.get(project or self.project, {}).get("members_create", []) if s in services
                  and s in self._creatable()]
        return {"services": services, "api": api, "members_create": create,
                "chat_models": list(self.projects.get(project or self.project, {}).get(
                    "models", [doubles.MODELS["chat"]])), "refusals": {}, "creation_refusals": {}}

    def _member(self, detail: bool = False, project: str | None = None, subject: str | None = None) -> dict:
        pid, subject = project or self.project, subject or self.person
        person, me = self._person(subject), self.members[(pid, subject)]
        found = {"id": me.get("id", 1), "email": person["email"], "subject": subject, "name": person["name"],
                 "role": me["role"], "status": me["status"], "limit_week": None, "limit_5h": None, "source": "",
                 "active_keys": 1, "created_at": _iso(datetime.now(UTC) - timedelta(days=30))}
        if detail:
            found.update(keys=[], shared={"limit_week": None, "limit_5h": None}, questions_per_credit=0,
                         permissions=self._permissions(pid, subject))
        return found

    def model_families(self) -> dict[str, str]:
        """The family of each model of the double ({alias: family})."""
        return {doubles.MODELS[use]: family for use, family in doubles.FAMILIES.items()}

    def prices_json(self) -> dict:
        # The models, each with the concepts of its family at the interactive price of `model_prices` (a test changes
        # it), half of it deferred.
        # Each one by its exact name, with its alias (docs/design/model-names.md, 7).
        services = [{"id": doubles.exact(model), "name": model, "group": t("Models"),
                     "aliases": [a for a, said in doubles.DESCRIBED.items() if said["target"] == doubles.exact(model)],
                     "deferred_only": False,
                     "prices": [{"concept": c, "name": c, "unit": t(unit), "per": per,
                                 "interactive": f"{self.model_prices[model][c]:.2f}",
                                 "deferred": f"{self.model_prices[model][c] / 2:.2f}"}
                                for c, _, per, unit in FAMILY_CONCEPTS[family]]}
                    for model, family in self.model_families().items()]
        # The CPU of the deferred parts, at the base of queve (config/platform.toml; docs/design/custom-services.md,
        # 2.12).
        services.append({"id": "cpu", "name": t("CPU compute (deferred only)"), "group": t("Compute"), "aliases": [],
                         "deferred_only": True, "prices": [{"concept": "second", "name": t("CPU time"),
                                                            "unit": t("minute of CPU"), "per": 60,
                                                            "interactive": "0.05", "deferred": "0.025"}]})
        for price in self.manifest.get("price", []):
            services.append({"id": price["id"], "name": said(self.service, price["name"]), "group": said(self.service, price["group"]), "aliases": [],
                             "deferred_only": not price.get("gateway", True),
                             "prices": [{"concept": c["id"], "name": said(self.service, c["name"]), "unit": said(self.service, c["unit"]), "per": c["per"],
                                         "interactive": f"{float(c.get('base', 0)):.2f}",
                                         "deferred": f"{float(c.get('base', 0)) / 2:.2f}"}
                                        for c in price.get("concepts", [])]})
        return {"number": 1, "valid_from": _iso(datetime(2026, 1, 1, tzinfo=UTC)), "reason": "", "deferred_factor":
                "0.50", "services": services, "deferred_words": t("half the price"), "free": [doubles.exact(doubles.MODELS["rerank"])],
                "scheduled": None}

    def _read(self, request: httpx.Request, path: str, caller: str) -> httpx.Response | None:
        query = request.url.params
        subject, own = self._whom(request) if caller == "person" else (None, "")
        parts = path.strip("/").split("/")
        if parts[0] == "projects" and len(parts) >= 2:
            pid = parts[1]
            # On behalf of a person, only the project of their token; the process, those of its service (reach).
            if pid not in self.projects or (caller == "person" and pid != own) or \
                    (caller == "process" and not self._reaches(pid)):
                return _error(404, t("That project does not exist."), "not_found")
            if len(parts) == 2:
                if caller == "person" and not self._manages(pid, subject):
                    return httpx.Response(200, json={k: self.full_project(pid)[k] for k in (
                        "id", "url", "name", "summary", "description", "status", "personal", "address", "ends_on",
                        "in_force", "is_deleting", "effective", "created_at", "closed_at", "deleted_at")})
                return httpx.Response(200, json=self.full_project(pid))
            if parts[2:] == ["members"]:
                role, status = query.get("role"), query.get("status")
                data = [self._member(project=pid, subject=person) for (p, person), m in self.members.items()
                        if p == pid and role in (None, "", m["role"]) and status in (None, "", m["status"])]
                return httpx.Response(200, json={"object": "list", "data": data, "has_more": False,
                                                 "next_cursor": None})
            if parts[2] == "members" and len(parts) == 4:
                who = next((person for (p, person) in self.members if p == pid
                            and parts[3] in (person, self.people[person]["email"])), None)
                if who is None:
                    return _error(404, t("Not a member."), "not_found")
                return httpx.Response(200, json=self._member(detail=True, project=pid, subject=who))
            if parts[2:] == ["job-links"]:
                return httpx.Response(200, json={"data": []})
        if path == "/projects":
            ids, status = query.get_list("id"), query.get("status")
            data = [self.full_project(pid) for pid in self.projects
                    if (not ids or pid in ids) and status in (None, "", self.projects[pid]["status"])
                    and (caller != "process" or self._reaches(pid))]
            return httpx.Response(200, json={"object": "list", "data": data, "has_more": False, "next_cursor": None})
        if path == "/people":
            # The process, the people of its projects (any membership), as queve (projects/process.py, people).
            reached = {person for (p, person) in self.members if self._reaches(p)}
            data = [self.people[s] for s in query.get_list("subject") if s in self.people
                    and (caller != "process" or s in reached)]
            return httpx.Response(200, json={"data": data})
        if path == "/me/projects":
            found = self.projects[own]
            return httpx.Response(200, json={"data": [{"project": {"id": own, "name": found["name"],
                                                                   "address": found["address"] or own,
                                                                   "status": found["status"]},
                                                       "role": (self._membership(own, subject) or {}).get("role")}]})
        if path == "/prices":
            return httpx.Response(200, json=self.prices_json())
        if path == "/me/usage":
            found = self.projects[own]
            renews = _iso(datetime.combine(date.today() + timedelta(days=7), datetime.min.time(), UTC))
            limit = {"spent": "0.00", "limit": None, "percent": None, "renews_at": renews}
            return httpx.Response(200, json={
                "project": {"id": own, "url": f"/p/{own}/", "name": found["name"],
                            "address": found["address"] or own},     # in these two, its name in the address or its id
                "role": (self._membership(own, subject) or {}).get("role"), "week": limit,
                "five_hours": {**limit, "renews_at": None}, "project_week": None,
                "remaining": None if self.quota is None else f"{max(self.quota, 0):.2f}", "refusal": self.refusal,
                "page": f"/p/{own}/usage/"})
        return None

    # -- The jobs -------------------------------------------------------------------------------------------------

    def _own_types(self) -> set[str]:
        return {t["name"] for t in self.manifest.get("job_type", []) if t.get("hooks")}

    def _jobs(self, request: httpx.Request, path: str, caller: str) -> httpx.Response:
        rest = path[len("/jobs"):].strip("/").split("/") if path != "/jobs" else []
        if request.method == "POST" and not rest:
            body, files = _body(request)
            refused = self._on_behalf(body, caller)
            if refused is not None:
                return refused
            if body.get("type") in self._immediate_types() and body.get("immediate"):
                return self._immediate_job(request, body)
            if body.get("type") in self._own_types():
                return self._own_job(request, body, files)
            return self.models.handle(request)
        job_id = rest[0] if rest else ""
        if job_id not in self.jobs:
            if request.method == "GET" and not rest and request.url.params.get_list("id"):
                wanted = request.url.params.get_list("id")
                own = [self.jobs[i] for i in wanted if i in self.jobs]
                theirs = [j for i, j in self.models.jobs.items() if i in wanted]
                return httpx.Response(200, json={"object": "list", "data": own + theirs, "has_more": False,
                                                 "first_id": None, "last_id": None})
            return self.models.handle(request)
        job, what = self.jobs[job_id], rest[1] if len(rest) > 1 else ""
        if what == "" and request.method == "GET":
            return httpx.Response(200, json=job)
        if what == "parts":
            done = request.url.params.get("done") == "true"
            kind = request.url.params.get("kind", "")
            joins = (".split", ".merge")            # as queve, without a kind (jobs/services/service_jobs.py, outputs)
            parts = [dict(p) for p in self.parts[job_id] if (not kind or p["kind"] == kind)
                     and (not done or p["status"] == "completed" and (kind or not p["kind"].endswith(joins)))]
            return httpx.Response(200, json={"data": parts})
        if what == "files" and len(rest) == 2:
            folder = request.url.params.get("folder", "")
            return httpx.Response(200, json={"data": sorted(n for n in self.files[job_id] if n.startswith(folder))})
        if what == "files":
            name = "/".join(rest[2:])
            if request.method == "PUT":
                self.files[job_id][name] = request.content
                return httpx.Response(204)
            if name not in self.files[job_id]:
                return _error(404, t("That file is not there."), "not_found")
            return _ranged(request, self.files[job_id][name], {"Content-Type": "application/octet-stream"})
        if what == "start" and request.method == "POST":
            body, files = _body(request)
            extra = self.reservation(body.get("parts") or [], job_id in self.now)
            margin = self.margins.get(job_id, 0.0)
            extra, left = max(extra - margin, 0.0), max(margin - extra, 0.0)
            refused = self._refusal(job, extra, allow_very_low=job_id not in self.now, started=True)
            if refused is not None:
                return refused
            self.margins[job_id] = left
            self._add_parts(job_id, body.get("parts") or [], files)
            job.update(status="queued", params={**job["params"], **(body.get("params") or {})},
                       estimated_cost=f"{float(job['estimated_cost']) + extra:.2f}")
            return httpx.Response(200, json=job)
        if what == "discard" and request.method == "POST":
            job.update(status="cancelled", status_label=t("Cancelled"))
            return httpx.Response(204)
        if what == "cancel" and request.method == "POST":
            job.update(status="cancelled", status_label=t("Cancelled"))
            return httpx.Response(200, json=job)
        if what == "result":
            # As queve (jobs/api/jobs.py, job_result): the file of its format among its results (those that its hook named,
            # job.results), the video or the first one without a format, and 400 with another. A job that a test
            # ended with finish(), without its hook, has no results: its files result/<format>.… or result/….<format>.
            if job["status"] != "completed":
                return _error(409, t("The job has not ended (state: {0}).", job['status']), "not_completed")
            results = self.results.get(job_id)
            if not results:
                found = sorted(n for n in self.files[job_id] if n.startswith("result/"))
                results = {**{n.rsplit(".", 1)[-1]: n for n in found},
                           **{n.split("/", 1)[1].split(".", 1)[0]: n for n in found}}
            wanted = request.url.params.get("format") or ("mp4" if "mp4" in results else next(iter(results), ""))
            if wanted not in results:
                return _error(400, t("Available formats: {0}.", ', '.join(sorted(results))), "invalid_format")
            return _ranged(request, self.files[job_id][results[wanted]])
        return _error(404, t("The double does not answer {0} {1}{2}.", request.method, QUEVE, path), "not_found")

    def _add_parts(self, job_id: str, parts: list, files: dict) -> None:
        for spec in parts:
            n = len(self.parts[job_id])
            given = spec.get("input")
            name = f"parts/{n}/input"
            if isinstance(given, dict) and given.get("file") in files:
                self.files[job_id][name] = files[given["file"]]
            elif spec.get("input_path"):
                name = spec["input_path"]
            else:
                name = ""
            self.parts[job_id].append({"id": f"{job_id}-{n}", "seq": n, "kind": spec["kind"],
                                       "resource": spec["resource"], "status": "queued",
                                       "params": spec.get("params") or {}, "units": spec.get("units", 0),
                                       "input": name, "output": "", "usage": {}, "error": ""})

    def cap(self, type_: str) -> float:
        """The most that a job of a type reserves: max_cost of its [[job_type]], or 50 credits (jobs/queue/costs.py)."""
        found = next((t.get("max_cost") for t in self.manifest.get("job_type", []) if t.get("name") == type_), None)
        return float(found) if found is not None else DEFAULT_MAX_COST

    def _refusal(self, job: dict, extra: float, *, allow_very_low: bool, started: bool = False):
        """What queve answers to what a job reserves when it is ordered or started: a 429 over its cap, a 422 over the
        quota (if it may not wait with very low priority), or None, reserved (and the job, of very low priority if
        it did not fit)."""
        if float(job["estimated_cost"]) + extra > self.cap(job["type"]) + 1e-9:
            return _error(429, t(CAP_MESSAGE).format(cap=_credits(self.cap(job["type"]))), "job_cost_cap")
        if self.quota is None or not extra or job.get("priority") == "very_low":
            return None
        if extra > self.quota + 1e-9:
            if not allow_very_low:
                return _error(422, t(QUOTA_MESSAGE).format(cost=_credits(extra)), "quota_exceeded")
            job.update(priority="very_low", estimated_end=None)
            return None
        self.quota -= extra
        return None

    def grow(self, job_id: str, parts: list) -> dict:
        """What a hook of the service adds while the job runs (on_split, on_part_done, finish), as queve takes it: the
        parts reserve as the first ones, and over the cap of the job or the quota of the person (never with very low
        priority, unless it already waits so), the job fails with its code (error_code), with what it did."""
        job = self.jobs[job_id]
        extra = self.reservation(parts, job_id in self.now)
        margin = self.margins.get(job_id, 0.0)               # the margin of its estimate first (jobs/queue/costs.py)
        self.margins[job_id], extra = max(margin - extra, 0.0), max(extra - margin, 0.0)
        refused = self._refusal(job, extra, allow_very_low=False)
        if refused is not None:
            error = refused.json()["error"]
            return self.fail(job_id, error["message"], error["code"])
        self._add_parts(job_id, parts, {})
        job["estimated_cost"] = f"{float(job['estimated_cost']) + extra:.2f}"
        job["progress"] = {**job["progress"], "parts_total": len(self.parts[job_id])}
        return job

    def fail(self, job_id: str, message: str = later("The job has failed."), code: str = "") -> dict:
        """A job of the service failed (its parts not run): with its message in `error` and its code in `error_code`."""
        job = self.jobs[job_id]
        for part in self.parts.get(job_id, []):
            if part["status"] == "queued":
                part["status"] = "cancelled"
        job.update(status="failed", status_label=t("Failed"), finished_at=int(time.time()), error=t(message),
                   error_code=code or None, estimated_end=None)
        return job

    def reservation(self, parts: list, now: bool = False) -> float:
        """What a job reserves, as queve says it (jobs/queue/costs.py): the units of each part at the highest deferred price
        per unit of its resource (asked «now», the interactive one); also those of its start and of its division. A
        part of the CPU, the seconds of a part of the CPU of queve while its kind has no history (CPU_PART_SECONDS),
        at the price of «cpu»: the double keeps no history."""
        price = "interactive" if now else "deferred"
        each = {name: {p["concept"]: float(p[price]) / p["per"] for p in s["prices"]}
                for s in self.prices_json()["services"] for name in (s["id"], *s["aliases"])}
        total = 0.0
        for part in parts:
            found, units = each.get(part.get("resource"), {}), part.get("units") or 0
            if part.get("resource") == "cpu":
                total += CPU_PART_SECONDS * found.get("second", 0.0)
                continue
            if not units:
                continue
            if isinstance(units, dict):     # by concept, each at its price (input_tokens: the concept "input"…)
                total += sum(float(n) * found.get(CONCEPTS.get(c, c), 0.0) for c, n in units.items())
            else:
                total += float(units) * max(found.values(), default=0.0)
        return total

    @staticmethod
    def _first(body: dict) -> list:
        """The parts that a new job reserves: its parts, or its division (held: none yet)."""
        return [body["split"]] if body.get("split") else list(body.get("parts") or [])

    def _on_behalf(self, body: dict, caller: str) -> httpx.Response | None:
        """A job of a type of the service without a person in the request (only the credential of the process): for
        the person that `on_behalf` names, an active member of the project of the double (as queve: jobs/api/service.py,
        on_behalf_caller), and it goes to `audits`; with a person, `on_behalf` is 400."""
        given = body.get("on_behalf")
        own = body.get("type") in set(self._immediate_types()) | self._own_types()
        if caller == "person":
            if given is not None:
                return _error(400, t("«on_behalf» is for ordering without a person in the request."), "invalid_body")
            return None
        if given is None or not own:
            return _error(401, t("A job belongs to a person: their delegated token or their key in Authorization, or «on_behalf» with "
                                 "the project and the person."), "missing_api_key", "authentication_error")
        if not isinstance(given, dict) or set(given) != {"project", "subject"}:
            return _error(400, t("«on_behalf»: {\"project\": <its identifier>, \"subject\": <the person>}."),
                          "invalid_body")
        member = self.members.get((given["project"], given["subject"]))
        if member is None or member["status"] != "active" or not self._active(given["project"]):
            return _error(404, t("That person is not an active member of that project, or the project does not have this "
                                 "service."), "not_found")
        self.audits.append({"action": "job.on-behalf", "target": body.get("type"), "details": dict(given)})
        return None

    def _orderer(self, request: httpx.Request, body: dict) -> tuple[str, str]:
        """The person and the project of a new job: those of the token in the request, or those of `on_behalf`."""
        given = body.get("on_behalf")
        if isinstance(given, dict) and not request.headers.get("Authorization"):
            return given["subject"], given["project"]
        return self._whom(request)

    def _own_job(self, request: httpx.Request, body: dict, files: dict) -> httpx.Response:
        if request.headers.get("X-Queve-Service-Token") != self.credential:
            return _error(403, t("A type of a service, only with the credential of its process."), "forbidden",
                          "permission_error")
        if "cost" in body:
            return _error(400, t("The request is not valid: queve works out what a job reserves from its parts."),
                          "invalid_body")
        estimate = body.get("estimate")
        if estimate is not None and (not isinstance(estimate, list) or not all(isinstance(p, dict) and "resource" in p
                                                                               for p in estimate)):
            return _error(400, t("The request is not valid: «estimate»: a list of parts, with their «resource» and their «units»"),
                          "invalid_body")
        job_id = f"job_qdouble{len(self.jobs) + 1:04d}"
        now = int(time.time())
        subject, project = self._orderer(request, body)
        for given in (body.get("inputs") or {}).values():
            if isinstance(given, dict) and "file_id" in given:      # only of the person of the job, in its project
                found = self.uploads.get(str(given["file_id"]))
                if found is None or (found["person"], found["project"]) != (subject, project):
                    return _error(404, t("The file {0} does not exist.", given['file_id']), "file_not_found")
            if isinstance(given, dict) and "local" in given and given["local"] not in self.local_files:
                return _error(404, t("Your project has no local data on that node."), "local_data_not_found")
        job = {
            "id": job_id, "object": "job", "type": body["type"], "title": body.get("title", body["type"]),
            "status": "queued" if not body.get("hold") else "splitting", "status_label": t("Queued"),
            "url": f"/p/{project}/jobs/{job_id}", "project": project, "created_at": now, "started_at": None,
            "finished_at": None, "estimated_end": now + 60, "deadline": None, "deadline_at_risk": False,
            "priority": "medium", "expires_at": None,
            "progress": {"parts_total": len(body.get("parts") or []), "parts_done": 0, "percent": 0},
            "estimated_cost": f"{self.reservation(self._first(body), bool(body.get('now'))):.2f}", "cost": "0.00",
            "params": body.get("params") or {}, "results": [], "error": None, "error_code": None, "details": {},
            "subject": subject,
            "via": "key" if self._caller(request)[0] == "key" else "context", "metadata": body.get("metadata") or {}}
        reserves, job["estimated_cost"] = job["estimated_cost"], "0.00"
        whole = self.reservation(estimate or [], bool(body.get("now")))
        margin = max(whole - float(reserves), 0.0)
        reserves = f"{float(reserves) + margin:.2f}"
        refused = self._refusal(job, float(reserves), allow_very_low=bool(body.get("allow_very_low", True))
                                and not body.get("now"))
        if refused is not None:
            return refused
        job["estimated_cost"] = reserves
        self.jobs[job_id] = job
        self.margins[job_id] = margin
        self.parts[job_id], self.files[job_id] = [], {}
        if body.get("split"):
            self.splits[job_id] = dict(body["split"])
        if body.get("now"):
            self.now.add(job_id)
        for path, given in (body.get("inputs") or {}).items():
            if "local" in given:            # it stays in its runner
                continue
            if "file_id" in given:          # a file of queve (checked above)
                self.files[job_id][path] = self.uploads[str(given["file_id"])]["data"]
                continue
            self.files[job_id][path] = files.get(given.get("file"), b"")
        self._add_parts(job_id, body.get("parts") or [], files)
        return httpx.Response(201, json=self.jobs[job_id])

    def _immediate_types(self) -> dict[str, dict]:
        return {t["name"]: t for t in self.manifest.get("job_type", []) if t.get("pattern") == "immediate"}

    def implausible(self, type_: str, params: dict) -> httpx.Response | None:
        """What queve refuses of what the service of an immediate type says it measured (jobs/services/service_types.py): a
        negative quantity or one beyond the limit of its rule (400 implausible_quantity), or a cost over the cap of
        its type (429 job_cost_cap)."""
        spec = self._immediate_types()[type_]
        for rule in spec.get("cost", []):
            limits = rule.get("limits", {})
            for quantity, path in rule.items():
                if quantity not in FIELDS:
                    continue
                value = {"params": params}
                for step in str(path).split("."):
                    value = value.get(step, 0) if isinstance(value, dict) else 0
                value = float(value or 0)
                if value < 0 or (quantity in limits and value > limits[quantity]):
                    return _error(400, t("«params»: {0} = {1} is not plausible for a job of «{2}».",
                                         quantity, f"{value:g}", type_), "implausible_quantity")
            break                                   # the first rule, as queve (an immediate part has one kind)
        cap = float(spec.get("max_cost", DEFAULT_MAX_COST))
        if self.immediate_cost(type_, params) > cap:
            return _error(429, t(CAP_MESSAGE).format(cap=_credits(cap)), "job_cost_cap")
        return None

    def immediate_cost(self, type_: str, params: dict) -> float:
        """What queve charges for a job of an immediate type (jobs/services/service_types.py): each rule of its [[job_type.cost]], the
        quantities that its paths read of `params`, at the interactive price of its model."""
        per_unit: dict[str, dict[str, float]] = {}
        for price in self.manifest.get("price", []):
            per_unit[price["id"]] = {c["field"]: float(c.get("base", 0)) / c["per"] for c in price.get("concepts", [])}
        for model, family in self.model_families().items():
            per_unit.setdefault(model, {field: self.model_prices[model][c] / per
                                        for c, field, per, _ in FAMILY_CONCEPTS[family]})
        total = 0.0
        for rule in self._immediate_types()[type_].get("cost", []):
            prices = per_unit.get(rule.get("model", ""), {})
            for quantity, path in rule.items():
                if quantity in FIELDS:
                    value = {"params": params}
                    for step in str(path).split("."):
                        value = value.get(step, 0) if isinstance(value, dict) else 0
                    total += float(value or 0) * prices.get(FIELDS[quantity], 0.0)
        return total

    def _immediate_job(self, request: httpx.Request, body: dict) -> httpx.Response:
        if request.headers.get("X-Queve-Service-Token") != self.credential:
            return _error(403, t("A type of a service, only with the credential of its process."), "forbidden",
                          "permission_error")
        if set(body) - {"type", "immediate", "params", "title", "on_behalf"}:
            return _error(400, t("An immediate job has only «type», «params» and «title»."), "invalid_body")
        refused = self.implausible(body["type"], body.get("params") or {})
        if refused is not None:
            return refused
        job_id = f"job_qdouble{len(self.jobs) + 1:04d}"
        now = int(time.time())
        cost = f"{self.immediate_cost(body['type'], body.get('params') or {}):.2f}"
        subject, project = self._orderer(request, body)
        self.jobs[job_id] = {
            "id": job_id, "object": "job", "type": body["type"], "title": body.get("title") or body["type"],
            "status": "completed", "status_label": t("Completed"), "url": f"/p/{project}/jobs/{job_id}",
            "project": project, "created_at": now, "started_at": now, "finished_at": now, "estimated_end": now,
            "priority": "medium", "expires_at": None, "progress": {"parts_total": 1, "parts_done": 1, "percent": 100},
            "estimated_cost": cost, "cost": cost, "params": body.get("params") or {}, "results": [], "error": None,
            "details": {}, "subject": subject,
            "via": "key" if self._caller(request)[0] == "key" else "context", "metadata": {}}
        self.parts[job_id], self.files[job_id] = [], {}
        return httpx.Response(201, json=self.jobs[job_id])

    def finish(self, job_id: str, results: list[str] | None = None) -> dict:
        """A job of the service completed (what queve does after its merge)."""
        job = self.jobs[job_id]
        job.update(status="completed", status_label=t("Completed"), finished_at=int(time.time()),
                   results=results or sorted({n.split("/", 1)[1].rsplit(".", 1)[-1] for n in self.files[job_id]
                                              if n.startswith("result/")}))
        return job


class _Refused(Exception):
    """A hook of a type of job refused what it was given (`refused` of its answer)."""


def _credits(value: float) -> str:
    """Credits as queve says them to a person: two decimals, with a comma (projects/credits.py)."""
    return f"{value:.2f}".replace(".", ",")


def _body(request: httpx.Request) -> tuple[dict, dict[str, bytes]]:
    """The JSON of a request, or of the field `job` of its multipart, and its files."""
    kind = request.headers.get("content-type", "")
    if not kind.startswith("multipart/"):
        return (json.loads(request.content) if request.content else {}), {}
    message = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + request.content)
    fields, files = {}, {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if part.get_filename() is not None:
            files[name] = part.get_payload(decode=True)
        else:
            fields[name] = part.get_payload(decode=True).decode()
    return (json.loads(fields["job"]) if "job" in fields else fields), files
