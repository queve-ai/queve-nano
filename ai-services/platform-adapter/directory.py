"""The projects and the people that the services have met here (docs/design/platform-adapter.md, 3): what the platform said of each
one in the last request of somebody. No platform behind the adapter lists the members of a project to an application, so its members are
those who have come. In the database of the vault (adapter.sqlite3).

    saw(who) -> bool                   a person in a project, noted; whether they had left it and are back
    project(ref) -> Who | None         one, by its identifier or by its name, with nobody in it (and no key)
    projects(service) -> [Who]         those in which a service has been
    members(project), member(project, subject), people(subjects)      without those who left
    left(subject, projects) -> [str]   the projects of the person that are not in the list that the platform gives now, noted
    state(project)                     active, deleting or deleted ("", never seen); mark(project, state)
    forget(project)                    what is known of a deleted project, but that it was

A project is that of its identifier for ever; its name, of whoever has it last (sources.project_id)."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import sources

ACTIVE, DELETING, DELETED = "active", "deleting", "deleted"
AGAIN = 3600                # what is the same is written again after a while, for the date
TABLES = """
CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, uid TEXT NOT NULL, address TEXT, said TEXT NOT NULL, state TEXT NOT NULL,
                                     seen REAL NOT NULL, met REAL NOT NULL);
CREATE TABLE IF NOT EXISTS members (project TEXT, subject TEXT, name TEXT NOT NULL, email TEXT NOT NULL, owner INTEGER NOT NULL,
                                    seen REAL NOT NULL, gone REAL, PRIMARY KEY (project, subject));
CREATE INDEX IF NOT EXISTS members_subject ON members (subject);
"""
SAID = ("project_name", "personal", "confidential", "ref")


@dataclass(frozen=True)
class Member:
    subject: str
    name: str
    email: str
    owner: bool
    number: int = 0


class Directory:
    def __init__(self, folder: Path):
        self._lock = threading.RLock()
        self.db = sqlite3.connect(folder / "adapter.sqlite3", isolation_level=None, check_same_thread=False, timeout=20)
        with self._lock:
            self.db.executescript(TABLES)

    def close(self) -> None:
        self.db.close()

    def _all(self, query: str, *values) -> list[tuple]:
        with self._lock:
            return self.db.execute(query, values).fetchall()

    def _one(self, query: str, *values) -> tuple | None:
        return next(iter(self._all(query, *values)), None)

    # -- What the platform says ----------------------------------------------------------------------------------------------------

    def saw(self, who: sources.Who) -> tuple[bool, bool]:
        now, said = time.time(), json.dumps({**{name: getattr(who, name) for name in SAID},
                                             "models": None if who.models is None else sorted(who.models)}, ensure_ascii=False)
        with self._lock:
            row = self._one("SELECT address, said, seen FROM projects WHERE id = ?", who.project)
            if (new := row is None or row[:2] != (who.address, said)) or now - row[2] > AGAIN:
                if who.address:         # the project that had this name has it no longer
                    self._all("UPDATE projects SET address = NULL WHERE address = ? AND id != ?", who.address, who.project)
                self._all("INSERT INTO projects VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET address = excluded.address, "
                          "said = excluded.said, seen = excluded.seen", who.project, who.uid, who.address, said, ACTIVE, now, now)
            person = (who.name, who.email, int(who.owner))
            row = self._one("SELECT name, email, owner, seen, gone FROM members WHERE project = ? AND subject = ?", who.project, who.subject)
            if (other := row is None or row[:3] != person or row[4] is not None) or now - row[3] > AGAIN:
                self._all("INSERT INTO members VALUES (?, ?, ?, ?, ?, ?, NULL) ON CONFLICT (project, subject) DO UPDATE SET "
                          "name = excluded.name, email = excluded.email, owner = excluded.owner, seen = excluded.seen, gone = NULL", who.project, who.subject, *person, now)
            return new or other, row is not None and row[4] is not None

    def left(self, subject: str, projects: Iterable[str]) -> list[str]:
        now = set(projects)
        with self._lock:
            found = [project for (project,) in self._all("SELECT project FROM members WHERE subject = ? AND gone IS NULL", subject) if project not in now]
            for project in found:
                self._all("UPDATE members SET gone = ? WHERE project = ? AND subject = ?", time.time(), project, subject)
        return found

    # -- What is known ----------------------------------------------------------------------------------------------------------------

    @staticmethod
    def _who(row: tuple) -> sources.Who:
        project, uid, address, said = row
        found = json.loads(said)
        models = found.pop("models")
        return sources.Who(subject="", project=project, uid=uid, address=address, models=None if models is None else frozenset(models), **found)

    def project(self, ref: str) -> sources.Who | None:
        row = self._one("SELECT id, uid, address, said FROM projects WHERE (id = ? OR address = ?) AND state != ?", ref, ref, DELETED)
        return self._who(row) if row else None

    def projects(self, service: str) -> list[sources.Who]:
        return [self._who(row) for row in self._all(
            "SELECT id, uid, address, said FROM projects JOIN seen ON seen.project = projects.id WHERE seen.service = ? AND state != ? "
            "ORDER BY id", service, DELETED)]

    def members(self, project: str) -> list[Member]:
        return [Member(subject, name, email, bool(owner), number) for subject, name, email, owner, number in self._all(
            "SELECT subject, name, email, owner, rowid FROM members WHERE project = ? AND gone IS NULL ORDER BY name, subject", project)]

    def member(self, project: str, subject: str) -> Member | None:
        return next((m for m in self.members(project) if subject in (m.subject, m.email)), None)

    def left_at(self, project: str, subject: str) -> float | None:
        """When a person left a project, if they did and are not back."""
        return (self._one("SELECT gone FROM members WHERE project = ? AND subject = ?", project, subject) or (None,))[0]

    def people(self, service: str, subjects: Iterable[str]) -> list[Member]:
        """Those of the projects in which a service has been, also who left one: what they made there keeps its author."""
        found = []
        for subject in dict.fromkeys(subjects):
            row = self._one("SELECT name, email FROM members JOIN seen USING (project) WHERE subject = ? AND service = ? ORDER BY members.seen DESC",
                            subject, service)
            if row:
                found.append(Member(subject, row[0], row[1], False))
        return found

    # -- The projects that are deleted ------------------------------------------------------------------------------------------------

    def state(self, project: str) -> str:
        return (self._one("SELECT state FROM projects WHERE id = ?", project) or ("",))[0]

    def met(self, project: str) -> float:
        """When somebody first came in it."""
        return self._all("SELECT met FROM projects WHERE id = ?", project)[0][0]

    def mark(self, project: str, state: str) -> None:
        self._all("UPDATE projects SET state = ? WHERE id = ?", state, project)

    def uids(self, state: str) -> dict[str, str]:
        """{uid: project} of those in a state; none of the keys without a project, which have no `uid`."""
        return {uid: project for uid, project in self._all("SELECT uid, id FROM projects WHERE state = ? AND uid != ''", state)}

    def in_state(self, state: str) -> list[str]:
        return [project for (project,) in self._all("SELECT id FROM projects WHERE state = ? ORDER BY id", state)]

    def services(self, project: str) -> list[str]:
        """Those that have been in a project."""
        return [service for (service,) in self._all("SELECT service FROM seen WHERE project = ? ORDER BY service", project)]

    def forget(self, project: str) -> None:
        with self._lock:
            self._all("DELETE FROM members WHERE project = ?", project)
            self._all("DELETE FROM seen WHERE project = ?", project)
            self._all("DELETE FROM data_keys WHERE project = ?", project)
            self._all("UPDATE projects SET state = ?, address = NULL, said = '{}' WHERE id = ?", DELETED, project)

    def without_person(self, subject: str) -> None:
        with self._lock:
            self._all("DELETE FROM members WHERE subject = ?", subject)
            self._all("DELETE FROM data_keys WHERE subject = ?", subject)

