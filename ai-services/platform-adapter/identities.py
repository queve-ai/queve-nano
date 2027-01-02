"""The identities that the application of a service takes for its users (federated-identity@1; config/api/queve-internal-v1.yaml,
/identities): one for each person in each project, so that what somebody has in a project is never seen in another one. In the
database of the vault (adapter.sqlite3).

    of(service, who) -> Identity           that of a person who may be in the project now, made the first time
    find(service, identity) -> Identity | None
    listed(service, projects, subject)     those that exist, also of who has left
    delete(service, identity)              the same person gets another one afterwards

When somebody left their project is in directory.py, not here."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from urllib.parse import unquote

import httpx
from queve_common.texts import texts_of
from queve_service.errors import QueveError

import sources

if TYPE_CHECKING:
    from adapter import Adapter

t = texts_of(__file__)

API = "/internal/v1/identities"
BULK = 100                      # the projects of a question, the limit of queve
TABLES = """
CREATE TABLE IF NOT EXISTS identities (identity TEXT PRIMARY KEY, service TEXT NOT NULL, project TEXT NOT NULL, subject TEXT NOT NULL,
                                       name TEXT NOT NULL, project_name TEXT NOT NULL, UNIQUE (service, project, subject));
CREATE INDEX IF NOT EXISTS identities_subject ON identities (subject);
"""


@dataclass(frozen=True)
class Identity:
    identity: str
    project: str
    subject: str
    name: str
    project_name: str

    def claims(self) -> dict:
        """What the application is told, as queve does: nothing that says who the person is on the platform but their name, and an
        address of mail that is of nobody."""
        return {"sub": self.identity, "email": f"{self.identity}@chat.invalid", "email_verified": True,
                "name": f"{self.project_name} · {self.name}", "preferred_username": f"{self.project}-{self.identity[:8]}"}


class Identities:
    """An optional part of the contract (adapter.Extension). Only where there are pages: they are of people who sign in."""

    capabilities = ("federated-identity@1",)

    def __init__(self, adapter: Adapter):
        self._adapter = adapter
        with adapter.directory._lock:
            adapter.directory.db.executescript(TABLES)

    def _all(self, query: str, *values) -> list[Identity]:
        return [Identity(*row) for row in self._adapter.directory._all(query, *values)]

    def of(self, service: str, who: sources.Who) -> Identity:
        found = self._all(
            "INSERT INTO identities VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (service, project, subject) DO UPDATE SET name = excluded.name, "
            "project_name = excluded.project_name RETURNING identity, project, subject, name, project_name",
            uuid.uuid4().hex, service, who.project, who.subject, who.name or who.email or who.subject, who.project_name or who.project)
        return found[0]

    def find(self, service: str, identity: str) -> Identity | None:
        found = self._all("SELECT identity, project, subject, name, project_name FROM identities WHERE service = ? AND identity = ?", service, identity)
        return found[0] if found else None

    def listed(self, service: str, projects: Iterable[str] = (), subject: str = "") -> list[Identity]:
        projects = list(projects)
        where = "service = ?" + (f" AND project IN ({', '.join('?' * len(projects))})" if projects else "") + (" AND subject = ?" if subject else "")
        return self._all(f"SELECT identity, project, subject, name, project_name FROM identities WHERE {where} ORDER BY project, subject",  # noqa: S608
                         service, *projects, *([subject] if subject else []))

    def delete(self, service: str, identity: str) -> None:
        self._all("DELETE FROM identities WHERE service = ? AND identity = ? RETURNING identity, project, subject, name, project_name", service, identity)

    # -- What a service asks ----------------------------------------------------------------------------------------------------

    def answer(self, request: httpx.Request, here: str) -> httpx.Response | None:
        path = unquote(request.url.raw_path.decode().partition("?")[0])
        if path != API and not path.startswith(API + "/"):
            return None
        service, rest = here or self._adapter.service(request), path.removeprefix(API).strip("/")
        if request.method == "DELETE" and rest:
            self.delete(service, rest)
            return httpx.Response(204)
        if rest or request.method not in ("GET", "POST"):
            raise QueveError(405 if not rest else 404, t("That route does not exist."), "not_found")
        found = self.made(request, service) if request.method == "POST" else {"identities": self.asked(request, service)}
        return httpx.Response(200, json=found, headers={"Cache-Control": "no-store"})

    def _json(self, identity: Identity) -> dict:
        gone = self._adapter.directory.left_at(identity.project, identity.subject)
        return {"project": identity.project, "subject": identity.subject, "identity": identity.identity, "claims": identity.claims(),
                "left_at": datetime.fromtimestamp(gone, UTC).isoformat() if gone else None}

    def made(self, request: httpx.Request, service: str) -> dict:
        from adapter import body_of, invalid

        body = body_of(request)
        if not all(isinstance(body.get(name), str) and body[name] for name in ("project", "subject")):
            raise invalid(t("«project» and «subject»: two strings."))
        assert self._adapter.payers
        try:
            who = self._adapter.usable_in(service, self._adapter.payers.who(body["subject"], body["project"]))
        except QueveError as e:
            if e.status >= 500:
                raise
            raise QueveError(403, t("That person cannot use the service in that project now."), "not_allowed", type="permission_error") from None
        return self._json(self.of(service, who))

    def asked(self, request: httpx.Request, service: str) -> list[dict]:
        from adapter import invalid

        asked = request.url.params
        projects, subject, before = asked.get_list("project"), asked.get("subject", ""), asked.get("left_before", "")
        if len(projects) > BULK or not (projects or subject or before):
            raise invalid(t("«project» (at most {0}), «subject» or «left_before».", BULK))
        found = [self._json(i) for i in self.listed(service, projects, subject)]
        if not before:
            return found
        try:
            limit = datetime.fromisoformat(before)
        except ValueError:
            raise invalid(t("«left_before»: a date.")) from None
        return [i for i in found if i["left_at"] and datetime.fromisoformat(i["left_at"]) < limit]
