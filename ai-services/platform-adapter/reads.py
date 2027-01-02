"""What a service reads of the projects and the people (GET /api/queve/v1/…; config/api/queve-v1.yaml), with what the adapter knows
of them (directory.py), and the signed links of the files (POST /api/queve/v1/me/links).

As the process, the projects in which the service has been, and their people; with a delegated token, only the project of the token.
What no platform behind the adapter says is said as unknown: the members of a project are those who have come, each one active, and a
project has no dates nor room of its own."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from urllib.parse import unquote

import httpx
from queve_common.texts import texts_of
from queve_service.errors import QueveError

import directory
import sources

if TYPE_CHECKING:
    from adapter import Adapter

t = texts_of(__file__)

API = "/api/queve/v1"
FIELDS = {"summary": "", "description": "", "closed_at": None, "deleted_at": None}
# As those of queve (portal/identity/links.py): rounded to the hour, so that the address of a file does not change in each answer.
LINK_SECONDS, ROUND = 8 * 3600, 3600


def link_ends() -> int:
    return (int(time.time()) // ROUND) * ROUND + LINK_SECONDS + ROUND


def missing(message: str) -> QueveError:
    return QueveError(404, message, "not_found")


def pages(found: list[dict]) -> dict:
    return {"object": "list", "data": found, "has_more": False, "next_cursor": None}


def person(found: directory.Member) -> dict:
    return {"subject": found.subject, "name": found.name, "email": found.email, "is_staff": False, "is_active": True}


class Reads:
    """An extension of the adapter that every one has: of the basic part of the contract."""

    capabilities = ()

    def __init__(self, adapter: Adapter):
        self._adapter, self._directory = adapter, adapter.directory
        one = f"{API}/projects/([^/]+)"
        self._routes: list[tuple[str, re.Pattern, Callable[..., dict]]] = [(method, re.compile(path), view) for method, path, view in (
            ("GET", f"{API}/projects", self.projects), ("GET", one, self.project), ("GET", f"{one}/members", self.members),
            ("GET", f"{one}/members/([^/]+)", self.member), ("GET", f"{API}/people", self.people), ("GET", f"{API}/me/projects", self.mine),
            ("GET", f"{API}/shell", self.shell), ("POST", f"{API}/me/links", self.link))]

    def answer(self, request: httpx.Request, here: str) -> httpx.Response | None:
        """None for what is not of here."""
        path = request.url.raw_path.decode().partition("?")[0]
        for method, pattern, view in self._routes:
            if request.method == method and (found := pattern.fullmatch(path)):
                service, claims = self._who_asks(request, here)
                return httpx.Response(201 if method == "POST" else 200, json=view(request, service, claims, *map(unquote, found.groups())),
                                      headers={"Cache-Control": "no-store"})
        return None

    def _who_asks(self, request: httpx.Request, here: str) -> tuple[str, dict | None]:
        """The service, and what its delegated token says; None, as its process."""
        from adapter import bad_token, bearer

        if token := bearer(request.headers.get("Authorization", "")):
            if (claims := self._adapter.vault.claims(token)) is None:
                raise bad_token(t("That token is not valid here, or has expired."))
            return claims["service"], claims
        return here or self._adapter.service(request), None

    # -- The projects -----------------------------------------------------------------------------------------------------------

    def _reached(self, service: str, claims: dict | None) -> dict[str, sources.Who]:
        return {who.project: who for who in self._directory.projects(service) if claims is None or claims["project"] == who.project}

    def _project(self, ref: str, service: str, claims: dict | None) -> sources.Who:
        found = self._directory.project(ref)
        if found is None or found.project not in self._reached(service, claims):
            raise missing(t("That project does not exist."))
        return found

    def _json(self, who: sources.Who) -> dict:
        state = self._directory.state(who.project)
        active = state == directory.ACTIVE
        found = {name: value for name, value in self._adapter.project(who).items() if name != "storage_mb"}
        return {**found, **FIELDS, "status": state,
                "created_at": datetime.fromtimestamp(self._directory.met(who.project), UTC).isoformat(), "in_force": active, "is_deleting": not active}

    def projects(self, request: httpx.Request, service: str, claims: dict | None) -> dict:
        asked = request.url.params
        found = [self._json(who) for project, who in self._reached(service, claims).items()
                 if not asked.get_list("id") or project in asked.get_list("id")]
        return pages([p for p in found if asked.get("status") in (None, "", p["status"]) and (
            asked.get("in_force") in (None, "") or p["in_force"] == (asked["in_force"] == "true"))])

    def project(self, request: httpx.Request, service: str, claims: dict | None, ref: str) -> dict:
        return self._json(self._project(ref, service, claims))

    def mine(self, request: httpx.Request, service: str, claims: dict | None) -> dict:
        if claims is None:
            raise QueveError(403, t("This request does not act on behalf of a person."), "person_only", type="permission_error")
        who = self._project(claims["project"], service, claims)
        me = self._directory.member(who.project, claims["subject"])
        return {"data": [{"project": {"id": who.project, "name": who.project_name, "address": who.address or who.project, "status": "active"},
                          "role": "owner" if me and me.owner else "member"}]}

    # -- The people ------------------------------------------------------------------------------------------------------------------

    @staticmethod
    def _member(found: directory.Member) -> dict:
        return {"id": found.number, "subject": found.subject, "name": found.name, "email": found.email,
                "role": "owner" if found.owner else "member", "status": "active"}

    def _process(self, claims: dict | None) -> None:
        """What a service asks only as its process: a person does not see here who the others are."""
        if claims is not None:
            raise QueveError(403, t("Only the process of a service asks for that."), "forbidden", type="permission_error")

    def members(self, request: httpx.Request, service: str, claims: dict | None, ref: str) -> dict:
        self._process(claims)
        asked, found = request.url.params, map(self._member, self._directory.members(self._project(ref, service, claims).project))
        return pages([m for m in found if all(asked.get(name) in (None, "", m[name]) for name in ("role", "status"))])

    def member(self, request: httpx.Request, service: str, claims: dict | None, ref: str, who: str) -> dict:
        self._process(claims)
        found = self._directory.member(self._project(ref, service, claims).project, who)
        if found is None:
            raise missing(t("Not a member of the project."))
        return {**self._member(found), "permissions": self._adapter.permissions(found.owner)}

    def people(self, request: httpx.Request, service: str, claims: dict | None) -> dict:
        self._process(claims)
        return {"data": [person(m) for m in self._directory.people(service, request.url.params.get_list("subject"))]}

    # -- The pages --------------------------------------------------------------------------------------------------------------------

    def shell(self, request: httpx.Request, service: str, claims: dict | None) -> dict:
        """The rest of the web, for an own page: here there is none."""
        return {"pages": [], "notices": [], "report_url": None, "browser_errors": None}

    def link(self, request: httpx.Request, service: str, claims: dict | None) -> dict:
        """The address of a file for the person of a page, which a browser opens without headers: only that path, until it ends."""
        from adapter import body_of, invalid

        if claims is None or not claims["page"]:
            raise QueveError(403, t("A signed link is asked for with the context token of a page."), "context_only", type="permission_error")
        asked = body_of(request)
        path, until = asked.get("path"), asked.get("expires_at")
        if not isinstance(path, str) or not path.startswith("/api/"):
            raise QueveError(400, t("Only routes of the API are signed."), "invalid_path")
        if until is not None and (type(until) is not int or until < 0):
            raise invalid(t("«expires_at»: Unix seconds."))
        ends = link_ends()
        return {"link": self._adapter.link({**claims, "service": service}, path, min(ends, until) if until is not None else ends)}
