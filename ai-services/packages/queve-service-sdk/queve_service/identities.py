"""The federated identities of a service (capability federated-identity@1; config/api/queve-internal-v1.yaml, identities):
one per project and person, for an application with its own login that the service integrates (the chat: LibreChat).
The application takes `identity` (opaque, stable) for its user, and its `claims` at the login.

    service.identities.identity(project, subject) -> Identity | None   made the first time; None if that person may not
                                                                        use the service in that project now
    service.identities.list(project=, subject=, left_before=) -> [Identity]
                                                                        those that exist, also of who left (left_at)
    service.identities.of_projects(projects) -> {project: [Identity]}  those of several projects, in bulk
    service.identities.delete(identity)                                once the service deleted its user there

The identity of who may use it is kept the time that queve says (Cache-Control, at most 300 s) and forgotten earlier by
the events of the contract (x-queve-invalidated-by: who leaves, the project closed…); the lists, never kept.
"""

from __future__ import annotations

import builtins
from dataclasses import dataclass, field
from datetime import datetime

from .cache import MISSING, max_age
from .errors import Refused

MAX_AGE = 300
# The events that forget an identity kept (x-queve-invalidated-by of POST /identities).
EVENTS = ("member.removed", "member.suspended", "offer.changed", "project.closed", "project.deleting", "person.deleted")
CAPABILITY = "federated-identity@1"
BULK = 100                      # the projects of a request (the limit of queve)


@dataclass(frozen=True)
class Identity:
    """An identity: of `subject` (the person in queve) in `project`; `identity`, what the application takes for its
    user (the `sub` of its claims); `left_at`, when the person left the project, if they did and did not come back."""

    project: str
    subject: str
    identity: str
    claims: dict = field(default_factory=dict, compare=False)
    left_at: datetime | None = None

    @classmethod
    def from_json(cls, given: dict) -> Identity:
        left = given.get("left_at")
        return cls(str(given["project"]), str(given["subject"]), str(given["identity"]), dict(given.get("claims") or {}),
                   datetime.fromisoformat(left.replace("Z", "+00:00")) if left else None)


class Identities:
    def __init__(self, connection):
        self.connection = connection

    def identity(self, project: str, subject: str) -> Identity | None:
        """The identity of `subject` in `project`, made the first time; None if they may not use the service there now
        (403 not_allowed of queve)."""
        if not (project and subject):
            return None
        key = ("identity", project, subject)
        found = self.connection.cache.get(key)
        if found is MISSING:
            try:
                response = self.connection.call("POST", "identities", json={"project": project, "subject": subject})
            except Refused as e:
                if e.status == 403 and e.code == "not_allowed":
                    return None
                raise
            found = response.json()
            self.connection.cache.put(key, found, max_age(response, MAX_AGE), projects=[project], people=[subject],
                                      events=EVENTS)
        return Identity.from_json(found)

    def list(self, *, project: str = "", subject: str = "", left_before: datetime | None = None) -> builtins.list[Identity]:
        """Those that exist of `project`, of `subject` or of both (also of who no longer may use it); with
        `left_before`, only of who left the project before then and did not come back."""
        params = {k: v for k, v in (("project", project), ("subject", subject)) if v}
        if left_before is not None:
            params["left_before"] = left_before.isoformat()
        found = self.connection.call("GET", "identities", params=params).json()["identities"]
        return [Identity.from_json(i) for i in found]

    def of_projects(self, projects) -> dict[str, builtins.list[Identity]]:
        """Those of several projects (their identifiers; also of who no longer may use it), by project: a request for
        each hundred, not one each. An empty list for a project without any."""
        projects = [*dict.fromkeys(p for p in projects if p)]
        found: dict[str, list[Identity]] = {p: [] for p in projects}
        for start in range(0, len(projects), BULK):
            answer = self.connection.call("GET", "identities", params={"project": projects[start:start + BULK]})
            for given in answer.json()["identities"]:
                identity = Identity.from_json(given)
                found.setdefault(identity.project, []).append(identity)
        return found

    def delete(self, identity: Identity | str) -> None:
        """An identity goes (once the service deleted its user in the application); the person who uses the service
        in that project again gets a new one. Twice, nothing more."""
        from urllib.parse import quote

        value = identity.identity if isinstance(identity, Identity) else str(identity)
        if isinstance(identity, Identity):
            self.connection.forget("", project=identity.project, subject=identity.subject)
        self.connection.call("DELETE", f"identities/{quote(value, safe='')}")


__all__ = ["CAPABILITY", "Identities", "Identity"]
