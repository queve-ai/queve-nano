"""What queve does around its services and here a thread of the container does (docs/design/platform-adapter.md, 6): the events, the end
of the projects, the periodic tasks and the checks. It calls the services by their receiver (queve_service.hooks), as queve would, but
in this process.

- The events that a service emits ([[event]]), to those that consume them ([[consumer]]). Kept until each one has taken its own, in the
  database of the vault: another start goes on.
- Nobody tells the container that a project is deleted, nor that a person has left one. It asks which of the projects that it knows no
  longer exist (payers.Applications.deleted) in each pass, and compares the projects of a person each time that the platform says them.
- A project that no longer exists ends as in queve: each service that has been in it gets project.deleting, deletes its data and says so;
  then what it says that is left is asked, and only with nothing left go its jobs, its files, its keys and what is known of it. If something
  fails, all of it again in the next pass. If the platform does not answer, or this place cannot ask it, nothing is deleted.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import httpx
from django.conf import settings
from django.db import connections
from queve_common import webhooks
from queve_common.texts import texts_of
from queve_service import web
from queve_service.capabilities import manifest_of
from queve_service.connection import TOKEN
from queve_service.errors import QueveError

import adapter as adapters
import sources
from directory import ACTIVE, DELETED, DELETING

if TYPE_CHECKING:
    from .jobs.work import Work

t = texts_of(__file__)

log = logging.getLogger("queve.services")

# Between two attempts of an event that a service did not take, and how long one that was taken is remembered, for its identifier.
AGAIN, KEPT = 60, 24 * 3600
TABLES = """
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS deliveries (event TEXT, service TEXT, due REAL NOT NULL, PRIMARY KEY (event, service));
CREATE TABLE IF NOT EXISTS confirmed (project TEXT, service TEXT, PRIMARY KEY (project, service));
"""
KINDS: dict[str, Callable[[object], bool]] = {
    "string": lambda v: isinstance(v, str), "integer": lambda v: type(v) is int, "number": lambda v: type(v) in (int, float),
    "boolean": lambda v: isinstance(v, bool), "date": lambda v: isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v) is not None,
    "datetime": lambda v: isinstance(v, str) and re.match(r"\d{4}-\d\d-\d\dT", v) is not None,
    "string[]": lambda v: isinstance(v, list) and all(isinstance(i, str) for i in v)}


class Failed(Exception):
    """A service did not answer well to a call back: another time."""


def well_formed(declared: dict[str, str], data: dict) -> bool:
    return set(data) <= set(declared) and all(
        KINDS[kind.removesuffix("?")](data[name]) if data.get(name) is not None else kind.endswith("?") for name, kind in declared.items())


class Events:
    """The extension of the adapter that takes what the services tell (events@1), and the passes. `deleted`: which of some projects (their uid) no longer exist; None if nobody can say it."""

    capabilities = ("events@1",)

    def __init__(self, adapter: adapters.Adapter, deleted: Callable[[list[str]], list[str]] | None):
        self._adapter, self._deleted, self._directory = adapter, deleted, adapter.directory
        self._manifests = {service: manifest_of(service) for service in settings.HOSTED_SERVICES}
        self._ask = adapter.directory._all
        self._pass, self._wake = threading.Lock(), threading.Event()
        self._stop, self._due, self._said = False, 0.0, {}
        self.jobs: Work | None = None               # what else keeps something of a project and of a person (jobs/work.py)
        with adapter.directory._lock:
            adapter.directory.db.executescript(TABLES)

    # -- What the services tell -------------------------------------------------------------------------------------------------------------

    def answer(self, request: httpx.Request, here: str) -> httpx.Response | None:
        path = request.url.path
        if request.method != "POST" or path not in ("/internal/v1/events", "/internal/v1/deletion"):
            return None
        service, body = here or self._adapter.service(request), adapters.body_of(request)
        project = body.get("project")
        if path.endswith("/deletion"):
            if not isinstance(project, str):
                raise adapters.invalid(t("«project» is missing."))
            return adapters.answer({"deleted": self.confirmed(service, project, bool(body.get("check")))})
        if not all(isinstance(body.get(name), str) and body[name] for name in ("id", "type")) or not isinstance(body.get("data", {}), dict):
            raise adapters.invalid(t("«id», «type» and «data»: two strings and an object."))
        if project is not None and not self._adapter.vault.has_seen(service, project):
            raise QueveError(404, t("That project does not exist."), "not_found")
        return adapters.answer({"id": self.emitted(service, body)}, status=202)

    def emitted(self, service: str, event: dict) -> str:
        """An event of a service, kept to be given to those that consume it: its identifier."""
        declared = next((e for e in self._manifests[service].get("event", []) if e["name"] == event["type"]), None)
        if declared is None:
            raise QueveError(422, t("The manifest of «{0}» does not declare the event «{1}».", service, event['type']), "unknown_event")
        data = event.get("data") or {}
        if not well_formed(declared["data"], data):
            raise QueveError(422, t("The data of «{0}» are not those of its manifest.", event['type']), "invalid_data")
        return self.tell(event["type"], event.get("project"), data, id=f"{service}:{event['id']}").partition(":")[2]

    def confirmed(self, service: str, project: str, check: bool) -> bool:
        """The service has deleted its data of a project (or only asks, with `check`): whether the project is deleted."""
        state = self._directory.state(project)
        if not check and state == DELETING:
            self._ask("INSERT OR IGNORE INTO confirmed VALUES (?, ?)", project, service)
        return state == DELETED

    def changed(self, subject: str, project: str, back: bool) -> None:
        # What the SDK keeps for a minute of the projects and their people, forgotten.
        for service in self._manifests:
            for kind in ("project.changed", "member.added"):
                web.connection(service).forget(kind, project=project, subject=subject)
        if back:
            self.tell("member.added", project, {"subject": subject, "role": "member", "status": "active"})

    def of_a_person(self, subject: str, projects: Iterable[sources.Who]) -> None:
        """All the projects of a person, as the platform says them now."""
        for project in self._directory.left(subject, (who.project for who in projects)):
            self.tell("member.removed", project, {"subject": subject})

    def person_deleted(self, subject: str) -> None:
        self.tell("person.deleted", None, {"subject": subject})

    def _people(self) -> None:
        """The rest of a deleted person, their jobs, their files, their name and the keys of their data, once every service has deleted what
        was theirs. With a part of a job still running, in the next pass: it would leave what it writes."""
        for event, body in self._ask("SELECT id, body FROM events WHERE id NOT IN (SELECT event FROM deliveries) AND body LIKE '%person.deleted%'"):
            if (told := json.loads(body))["type"] != "person.deleted":
                continue
            subject = told["data"]["subject"]
            if self.jobs is not None:
                if self.jobs.stop(subject=subject):
                    continue
                self.jobs.delete(subject=subject)
            self._directory.without_person(subject)
            self._ask("DELETE FROM events WHERE id = ?", event)

    # -- Giving the events ------------------------------------------------------------------------------------------------------------------

    def _consumers(self, kind: str, project: str | None) -> list[str]:
        there = set(self._directory.services(project)) if project else set(self._manifests)
        return [service for service, manifest in self._manifests.items()
                if service in there and any(kind in c["events"] for c in manifest.get("consumer", []))]

    def tell(self, kind: str, project: str | None, data: dict, id: str = "") -> str:
        """An event, kept for those that consume it; each one gets it soon, once. The others, only forget what they keep of it."""
        id = id or str(uuid.uuid4())
        body = json.dumps({"id": id, "type": kind, "project": project, "data": data, "created_at": datetime.now(UTC).isoformat()}, ensure_ascii=False)
        with self._directory._lock:
            if not self._ask("SELECT 1 FROM events WHERE id = ?", id):
                for service in self._consumers(kind, project):
                    self._ask("INSERT OR IGNORE INTO deliveries VALUES (?, ?, 0)", id, service)
                self._ask("INSERT INTO events VALUES (?, ?, ?)", id, body, time.time())
        for service in self._manifests:
            web.connection(service).forget(kind, project=project or "", subject=str(data.get("subject") or ""))
        self._wake.set()
        return id

    def _call(self, service: str, path: str, body: dict | str, delivery: str = "") -> dict:
        """A call back, as queve makes it."""
        connection, receiver = web.connection(service), web.receiver(service)
        receiver.connection = connection
        raw = (body if isinstance(body, str) else json.dumps(body)).encode()
        status, answer = receiver.handle("POST", path, {TOKEN: connection.credential, webhooks.DELIVERY: delivery or str(uuid.uuid4()),
                                                        webhooks.SIGNATURE: webhooks.sign(connection.events_key, raw)}, raw)
        if status != 200:
            raise Failed(f"{service} answers {status} to {path}: {answer['error']['message']}")
        return answer

    def give(self) -> None:
        """The events that are due, in their order: one that a service does not take holds those that come after for it."""
        held: set[str] = set()
        for event, service, body, due in self._ask("SELECT events.id, service, body, due FROM deliveries JOIN events ON events.id = event "
                                                   "ORDER BY created, events.rowid"):
            if service in held or due > time.time():
                held.add(service)
                continue
            try:
                if service in self._manifests:
                    self._call(service, "/events", body, event)
            except Exception as e:  # noqa: BLE001 - it waits, and the others go on
                log.warning("an event waits: %s", e)
                self._ask("UPDATE deliveries SET due = ? WHERE event = ? AND service = ?", time.time() + AGAIN, event, service)
                held.add(service)
            else:
                self._ask("DELETE FROM deliveries WHERE event = ? AND service = ?", event, service)
        self._people()
        self._ask("DELETE FROM events WHERE created < ? AND id NOT IN (SELECT event FROM deliveries)", time.time() - KEPT)

    # -- The projects that no longer exist -----------------------------------------------------------------------------------------------------

    def compare(self) -> None:
        known = self._directory.uids(ACTIVE)
        if known and self._deleted is not None:
            for uid in self._deleted(list(known)):
                if uid in known:
                    log.warning("a project no longer exists: its data are deleted (%s)", known[uid])
                    self._directory.mark(known[uid], DELETING)

    def delete(self, project: str) -> bool:
        """The data of a project, of every service; False if something is left, for another pass."""
        # Its jobs first: the end of one makes its service write.
        if self.jobs is not None and (running := self.jobs.stop(project=project)):
            raise Failed(f"{running} parts of the jobs of {project} are still running")
        for service in self._directory.services(project):
            if service not in self._manifests:
                log.error("the project %s keeps its data: the service %s, which has been in it, does not run now", project, service)
                return False
            manifest = self._manifests[service]
            web.connection(service).forget("project.deleting", project=project)
            if any("project.deleting" in c["events"] for c in manifest.get("consumer", [])):
                body = {"id": f"deleting:{project}", "type": "project.deleting", "project": project, "data": {}, "created_at": datetime.now(UTC).isoformat()}
                self._call(service, "/events", body)
                if not self._ask("SELECT 1 FROM confirmed WHERE project = ? AND service = ?", project, service):
                    raise Failed(f"{service} does not say that it has deleted the data of {project}")
            if "remaining" in manifest.get("hooks", []) and (left := self._call(service, "/remaining", {"project": project})["remaining"]):
                raise Failed(f"{service} still has {left} things of {project}")
        if self.jobs is not None:
            self.jobs.delete(project=project)
        for service in self._manifests:
            web.connection(service).files.delete_project(project)
        from .models import PersonKey

        PersonKey.objects.filter(project=project).delete()
        self._ask("DELETE FROM confirmed WHERE project = ?", project)
        self._directory.forget(project)
        self._adapter.vault.audit({"at": datetime.now(UTC).isoformat(), "service": "", "action": "project.deleted", "target": project, "project": project})
        log.warning("the data of a project that no longer exists are deleted (%s)", project)
        return True

    # -- The tasks and the checks of the services -----------------------------------------------------------------------------------------

    def tasks(self) -> None:
        for service, manifest in self._manifests.items():
            for task in manifest.get("periodic", []):
                if not (found := self._call(service, f"/periodic/{task['name']}", {})).get("ok"):
                    log.error("the task %s of %s failed: %s", task["name"], service, found.get("error"))

    def checks(self) -> None:
        """What the services say of themselves, in the log each time that it changes."""
        for service in [s for s, manifest in self._manifests.items() if manifest.get("check")]:
            found = self._call(service, "/checks", {"now": datetime.now(UTC).isoformat()})
            for check in found["checks"]:
                before, now = self._said.get(check["name"], 0), check["status"]
                if now != before:
                    log.warning("the check %s is %s: %s", check["name"], ("well", "worth a look", "wrong")[now], check["text"])
                self._said[check["name"]] = now

    # -- The passes --------------------------------------------------------------------------------------------------------------------------------

    def _each(self, what: str, function: Callable, *args) -> None:
        try:
            function(*args)
        except Exception as e:  # noqa: BLE001 - the others go on, and this one in the next pass
            log.warning("%s: %s", what, e if isinstance(e, Failed) else f"{type(e).__name__}: {e}")

    def run(self) -> None:
        """A whole pass."""
        with self._pass:
            self._each("the projects were not compared", self.compare)
            self._each("the events were not given", self.give)
            for project in self._directory.in_state(DELETING):
                self._each("a project was not deleted", self.delete, project)
            self._each("the periodic tasks did not end", self.tasks)
            self._each("the checks did not end", self.checks)

    def start(self) -> None:
        for service in self._manifests:                 # what each one registers in its receiver
            if importlib.util.find_spec(f"{service}.internal") is not None:
                importlib.import_module(f"{service}.internal")
        threading.Thread(target=self._loop, name="services-events", daemon=True).start()

    def _loop(self) -> None:
        self._due = time.monotonic() + min(10, settings.SERVICES_PERIOD)               # with the process already answering
        while not self._stop:
            self._wake.wait(max(0.0, min(AGAIN, self._due - time.monotonic())))
            self._wake.clear()
            try:
                if time.monotonic() >= self._due:
                    self.run()
                    self._due = time.monotonic() + settings.SERVICES_PERIOD
                else:
                    with self._pass:
                        self._each("the events were not given", self.give)
            finally:
                connections.close_all()
