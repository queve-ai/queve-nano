"""The public API of queve for a service (config/api/queve-v1.yaml; docs/api-guide.md, 12): the same that any program
uses, on behalf of the person who calls (the delegated token of the context: `ctx.api`) or of the process (its
credential: `connection.api()`), by the internal network.

    api.get(path, **params) / post / put / delete       any route of /api/queve/v1, its JSON (Refused, Unavailable)
    api.project(ref) -> Project                         GET /projects/{project}, as ctx.project (ProjectForMember)
    api.projects(ids) -> dict[id, Project]              GET /projects?id=…, in bulk (the process)
    api.people(subjects) -> dict[subject, Person]       GET /people?subject=…, in bulk (the process)
    api.members(project) -> list[dict]                  GET /projects/{project}/members (the active ones, every page)
    api.member(project, subject) -> dict | None         GET /projects/{project}/members/{subject}, with its permissions
    api.my_projects() -> list[dict]                     GET /me/projects
    api.prices() -> dict                                GET /prices
    api.usage() -> dict                                 GET /me/usage: what the person has left, and why not
    api.link(path) -> str                               POST /me/links: a route of the API signed for the person
    api.notify(subject, message)                        POST /people/{subject}/notices (the process)
    api.jobs                                            the jobs (Jobs, below)
    api.models                                          /api/openai/v1 (Models, below)

**The cache** (CACHE): what changes little is kept a short time in the process, by the credential that asks it (the
delegated token, or the credential of the process: never one answer for another token), and forgotten before by the
events that change it (x-queve-invalidated-by of the public API; portal/tests/test_service_sdk_contract.py compares them),
which queve sends to every service, whether it consumes them or not, and which every process of the service forgets
(forgets.py). Every entry has its bound (x-queve-max-age). The rest is asked each time.
"""

from __future__ import annotations

import builtins
import hashlib
import json
import re
from urllib.parse import quote

from .cache import MISSING
from .connection import QUEVE, refused_of
from .context import Person, Project
from .errors import Refused

_MEMBERS = ("member.added", "member.activated", "member.suspended", "member.role-changed", "member.removed",
            "person.deleted")
_PROJECT = ("project.approved", "project.changed", "project.closed", "project.reopened", "project.deleting",
            "offer.changed")
# The GETs of the public API that a process may keep (their path, with its parameters in braces): for how long at most,
# in seconds, and the events that forget them. The same in the OpenAPI (x-queve-max-age, x-queve-invalidated-by).
CACHE = {
    "/projects/{project}": (60, _PROJECT),
    "/projects/{project}/members": (60, _MEMBERS + ("project.deleting",)),
    "/projects/{project}/members/{member}": (60, _MEMBERS + _PROJECT),
    "/projects/{project}/job-links": (60, _PROJECT),
    "/me/projects": (60, _MEMBERS + _PROJECT),
    "/projects": (60, _PROJECT),
    "/people": (60, ("member.added", "member.activated", "member.removed", "person.deleted")),
    "/prices": (60, ("prices.changed",)),
}
GLOBAL = ("/prices", "/people")
_PATTERNS = [(re.compile("^" + re.sub(r"\\{[a-z_]+\\}", "[^/]+", re.escape(p)) + "$"), p) for p in CACHE]


def cached_as(path: str) -> str | None:
    """The entry of CACHE of a path of the API (without its base), or None."""
    return next((name for pattern, name in _PATTERNS if pattern.match(path)), None)


class Api:
    def __init__(self, connection, token: str = "", *, person: str = "", project: str = "",
                 defaults: dict | None = None):
        self.connection = connection
        self.defaults = defaults            # the models by default of its context (Context.models), if it has one
        self.token = token
        # Who asks, for the cache: the person of the token in its project, or the process.
        self.person, self.project_id = person, project
        if token and not person:
            self.person, self.project_id = _claims(token)

    @property
    def who(self) -> str:
        """The credential that asks, for the key of the cache (its hash: never the token itself)."""
        credential = self.token or f"process:{self.connection.credential}:{self.connection.service}"
        return hashlib.sha256(credential.encode()).hexdigest()

    def headers(self, process: bool = False) -> dict:
        found = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        if process or not self.token:
            found.update(self.connection.process_headers())
        return found

    # -- Any route ------------------------------------------------------------------------------------------------

    def request(self, method: str, path: str, *, process: bool = False, **kwargs):
        response = self.connection.send("queve", method, f"{self.connection.internal}{QUEVE}{path}",
                                        headers={**self.headers(process), **kwargs.pop("headers", {})}, **kwargs)
        if response.status_code >= 400:
            raise refused_of(response)
        return response

    def get(self, path: str, params=None, *, project: str = ""):
        """The JSON of a GET; from the cache if CACHE keeps it (`project`, the one it is about, for its events)."""
        name = cached_as(path)
        key = ("api", self.who, path, json.dumps(params, sort_keys=True, default=str)) if name else None
        if key is not None:
            found = self.connection.cache.get(key)
            if found is not MISSING:
                return found
        found = self.request("GET", path, params=params).json()
        if key is not None:
            seconds, events = CACHE[name]
            # What is not of a project (the prices, the people in bulk) any of its events forgets, whatever they are of.
            about = {"projects": [project, self.project_id], "people": [self.person]} if name not in GLOBAL else {}
            self.connection.cache.put(key, found, seconds, events=events, **about)
        return found

    def post(self, path: str, body=None, **kwargs):
        response = self.request("POST", path, json=body, **kwargs)
        return response.json() if response.content else None

    def put(self, path: str, content: bytes, **kwargs):
        response = self.request("PUT", path, content=content, **kwargs)
        return response.json() if response.content else None

    def delete(self, path: str, **kwargs):
        response = self.request("DELETE", path, **kwargs)
        return response.json() if response.content else None

    # -- What a service asks most ---------------------------------------------------------------------------------

    def project(self, ref: str) -> Project:
        """The project of its identifier or its name, with the fields of ProjectForMember (Refused if not there)."""
        return Project.from_json(self.get(f"/projects/{quote(ref, safe='')}", project=ref))

    def projects(self, ids, **filters) -> dict[str, Project]:
        """Several projects by their identifiers, in one request (up to 100 at a time), with the filters of the list
        (status="active", in_force="true")."""
        ids = list(dict.fromkeys(i for i in ids if i))
        found: dict[str, Project] = {}
        for start in range(0, len(ids), 100):
            chunk = ids[start:start + 100]
            page = self.get("/projects", {"id": chunk, "limit": len(chunk), **filters})
            found.update({p["id"]: Project.from_json(p) for p in page["data"]})
        return found

    def people(self, subjects) -> dict[str, Person]:
        """Several people by their subjects, in one request for each hundred: those that are not there, missing."""
        subjects = list(dict.fromkeys(s for s in subjects if s))
        found: dict[str, Person] = {}
        for start in range(0, len(subjects), 100):
            page = self.get("/people", {"subject": subjects[start:start + 100]})
            found.update({p["subject"]: Person.from_json(p) for p in page["data"]})
        return found

    def members(self, project: str, **filters) -> list[dict]:
        found, cursor = [], None
        while True:
            page = self.get(f"/projects/{quote(project, safe='')}/members",
                            {"status": "active", "limit": 500, **filters, **({"cursor": cursor} if cursor else {})},
                            project=project)
            found.extend(page["data"])
            if not page.get("has_more"):
                return found
            cursor = page["next_cursor"]

    def member(self, project: str, subject: str) -> dict | None:
        try:
            return self.get(f"/projects/{quote(project, safe='')}/members/{quote(subject, safe='')}", project=project)
        except Refused as e:
            if e.status == 404:
                return None
            raise

    def my_projects(self) -> list[dict]:
        return self.get("/me/projects")["data"]

    def prices(self) -> dict:
        return self.get("/prices")

    def usage(self) -> dict:
        return self.get("/me/usage")

    def link(self, path: str, until: float | None = None) -> str:
        """`until`: when its file goes (Unix seconds), if the service deletes it by itself: the link lasts no longer."""
        return self.post("/me/links", {"path": path, **({"expires_at": int(until)} if until is not None else {})})["link"]

    def notify(self, subject: str, message: str) -> None:
        self.request("POST", f"/people/{quote(subject, safe='')}/notices", json={"message": message}, process=True)

    @property
    def jobs(self) -> Jobs:
        return Jobs(self)

    @property
    def models(self):
        from .models import Models

        if not self.token:          # the process, without a person: the models of the platform (Models.platform)
            return Models(self.connection, "", platform=True)
        return Models(self.connection, self.token, self.defaults)


def _claims(token: str) -> tuple[str, str]:
    """The person and the project of a token of context (a JWT: its sub and its prj), without checking it (queve does);
    empty if it is not one."""
    import base64

    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return str(claims.get("sub", "")), str(claims.get("prj", ""))
    except (IndexError, ValueError):
        return "", ""


class Jobs:
    """The jobs of queve (/api/queve/v1/jobs): those of its public types on behalf of the person, and those of the types
    of the service (its [[job_type]]), which the service orders with the credential of its process too."""

    def __init__(self, api: Api):
        self.api = api

    def create(self, type: str, *, parts=None, split=None, hold: bool = False, inputs: dict | None = None,
               title: str = "", params: dict | None = None, metadata: dict | None = None, estimate=None,
               idempotency_key: str = "", on_behalf: tuple[str, str] | None = None, **fields) -> dict:
        """A job. Of a public type, its fields (`fields`); of a type of the service (with `parts`, `split`, `hold`,
        `inputs` or `metadata`), what it orders: its parts (each with its input, its bytes or a file of the job, and
        its `units`, its size in the unit of the price of its resource), its input files (path in the job -> bytes, a
        path, a file, or a file of queve that it got by its reference, files.QueveFile: queve links it without its bytes; or one of a donated GPU, files.LocalFile, which only its runner reads) and
        whether it stays held until start() or discard(). What it reserves of the quota, queve says it from its parts:
        the service never declares it. A job whose parts come later (a division on the CPU, which measures nothing; a
        held job) may give `estimate`, all its parts with their `units` (their input is not sent): it reserves the
        larger of its first parts and those, which decides whether it fits in the quota, and what it adds later uses
        that margin first. `on_behalf=(project, subject)`: as the process (service.api(), a hook or a periodic task,
        without a person in the request), the person whose job it is, an active member of a project of the service;
        queve keeps it in its audit."""
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        own = parts is not None or split is not None or hold or inputs or metadata is not None or estimate is not None
        if on_behalf is not None:
            fields["on_behalf"] = {"project": on_behalf[0], "subject": on_behalf[1]}
        if not own:
            return self.api.request("POST", "/jobs", json={"type": type, **fields}, headers=headers).json()
        files: dict = {}
        body = {"type": type, **({"title": title} if title else {}), **({"params": params} if params else {}),
                **({"metadata": metadata} if metadata is not None else {}),
                **({"parts": [_part(p, files) for p in parts]} if parts is not None else {}),
                **({"split": _part(split, files)} if split is not None else {}), **({"hold": True} if hold else {}),
                **({"estimate": [_estimated(p) for p in estimate]} if estimate is not None else {}), **fields}
        if inputs:
            from .files import LocalFile, QueveFile

            body["inputs"] = {}
            for path, data in inputs.items():
                if isinstance(data, QueveFile):     # a file of queve: its reference, which queve links into the job
                    body["inputs"][path] = {"file_id": data.id}
                    continue
                if isinstance(data, LocalFile):
                    body["inputs"][path] = {"local": data.ref}
                    continue
                name = f"input{len(files)}"
                files[name] = (path.rsplit("/", 1)[-1], data)
                body["inputs"][path] = {"file": name}
        return _send(self.api, "/jobs", body, files, headers)

    def immediate(self, type: str, *, params: dict | None = None, title: str = "", idempotency_key: str = "",
                  on_behalf: tuple[str, str] | None = None) -> dict:
        """What the service has just done for the person, of an immediate type of its own (`pattern = "immediate"`):
        queve keeps it as a job already completed and charges it now, at its interactive price, by what its
        [[job_type.cost]] reads of `params` (what it measured: `characters`…). The service never says a cost.
        `on_behalf=(project, subject)`, as in create."""
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        body = {"type": type, "immediate": True, "params": params or {}, **({"title": title} if title else {}),
                **({"on_behalf": {"project": on_behalf[0], "subject": on_behalf[1]}} if on_behalf else {})}
        return _send(self.api, "/jobs", body, {}, headers)

    def get(self, job_id: str) -> dict:
        return self.api.request("GET", f"/jobs/{job_id}").json()

    def many(self, ids) -> dict[str, dict]:
        ids = list(dict.fromkeys(ids))
        found: dict[str, dict] = {}
        for start in range(0, len(ids), 100):
            chunk = ids[start:start + 100]
            found.update({j["id"]: j for j in self.api.request("GET", "/jobs", params={"id": chunk}).json()["data"]})
        return found

    def list(self, **filters) -> list[dict]:
        return self.api.request("GET", "/jobs", params=filters).json()["data"]

    def cancel(self, job_id: str) -> dict:
        return self.api.request("POST", f"/jobs/{job_id}/cancel").json()

    def result(self, job_id: str, format: str = "") -> bytes:
        """The result of a job, whole in memory; one that may be large, by result_file()."""
        return self.api.request("GET", f"/jobs/{job_id}/result", params={"format": format} if format else None).content

    def result_file(self, job_id: str, format: str = ""):
        """The same, read by pieces: files.JobResult (open, local, response)."""
        from .files import JobResult

        return JobResult(self.api, job_id, format)

    def start(self, job_id: str, *, parts=None, params: dict | None = None, metadata: dict | None = None) -> dict:
        files: dict = {}
        body = {**({"parts": [_part(p, files) for p in parts]} if parts is not None else {}),
                **({"params": params} if params is not None else {}),
                **({"metadata": metadata} if metadata is not None else {})}
        return _send(self.api, f"/jobs/{job_id}/start", body, files, {})

    def discard(self, job_id: str) -> None:
        self.api.request("POST", f"/jobs/{job_id}/discard", process=True)

    def parts(self, job_id: str, *, kind: str = "", done: bool = False) -> builtins.list[dict]:
        """Its parts; with `done`, those that ended well, without the division nor the one that joins them. Each one names its
        output, a file of the job (`output`)."""
        params = {**({"kind": kind} if kind else {}), **({"done": "true"} if done else {})}
        return self.api.request("GET", f"/jobs/{job_id}/parts", params=params, process=True).json()["data"]

    def outputs(self, job_id: str, kind: str = "") -> builtins.list:
        """The parts that ended well of a kind, in their order, each with its output: (the part, files.JobFile), which is read
        when it is asked (`read()`, `open()`, `local()`), not all at once."""
        return [(p, self.file(job_id, p.get("output") or "")) for p in self.parts(job_id, kind=kind, done=True)]

    def file(self, job_id: str, name: str):
        """A file of the job, read by pieces: files.JobFile."""
        from .files import JobFile

        return JobFile(self.api, job_id, name)

    def files(self, job_id: str, folder: str = "") -> builtins.list[str]:
        params = {"folder": folder} if folder else None
        return self.api.request("GET", f"/jobs/{job_id}/files", params=params, process=True).json()["data"]

    def read(self, job_id: str, name: str) -> bytes:
        return self.api.request("GET", f"/jobs/{job_id}/files/{name}", process=True).content

    def write(self, job_id: str, name: str, data) -> str:
        """A file of the job (`result/…` is what its result gives), from bytes, a text, a path or something to read, by pieces;
        its path."""
        from .files import sized

        with sized(data) as (content, size):
            self.api.request("PUT", f"/jobs/{job_id}/files/{name}", content=content, process=True,
                             headers={"Content-Type": "application/octet-stream", "Content-Length": str(size)})
        return name


def _send(api: Api, path: str, body: dict, files: dict, headers: dict) -> dict:
    """A job of the service: JSON, or multipart with its files (the field `job`, the JSON)."""
    if not files:
        return api.request("POST", path, json=body, headers=headers, process=True).json()
    import contextlib

    from .files import sized

    with contextlib.ExitStack() as opened:
        sent = {field: (name, opened.enter_context(sized(data))[0]) for field, (name, data) in files.items()}
        return api.request("POST", path, data={"job": json.dumps(body)}, files=sent, headers=headers, process=True).json()


def _estimated(spec) -> dict:
    """A part of the estimate of a job: its kind, its resource and its units, without its input (queve does not read
    it: it prices what it measures)."""
    found = dict(spec) if isinstance(spec, dict) else vars(spec)
    return {k: found[k] for k in ("kind", "resource", "units") if found.get(k) not in (None, "")}


def _part(spec, files: dict) -> dict:
    """A part as the API takes it (JobPartSpec), from a dict or an object with its fields (queve_common.jobs.PartSpec):
    its input, if it carries its bytes, goes as a file of the multipart."""
    found = dict(spec) if isinstance(spec, dict) else {k: v for k, v in vars(spec).items()
                                                       if v not in (None, "", {}, [], 0)}
    if isinstance(found.get("input"), (bytes, str)):
        name = f"part{len(files)}"
        data = found["input"]
        files[name] = (name, data.encode() if isinstance(data, str) else data)
        found["input"] = {"file": name}
    return found
