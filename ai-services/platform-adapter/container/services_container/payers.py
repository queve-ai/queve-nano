"""Who pays the models of a person who signed in: a key of theirs for each project that they may use, their personal one or one
that they share. Where the keys come from is only here (adapter.Payers, and what the frame asks):

    projects(subject) -> (projects, gone)     those that the person may choose, checked now, and the names of those whose key has
                                              stopped counting
    who(subject, project) -> Who              the person in one of them, with its key; QueveError if they have none that counts
    renewed(subject, project, key) -> str     another key instead of one that the platform has refused; "" if only the person can give it
    for_work(subject, project, dead) -> Who   the person whose job runs, maybe long after they left, with a key that is not `dead`; the
                                              reason, in words for them, if there is none
    lasting(subject, project)                 when a job is ordered: that its key counts for as long as can be
    work_done(subject, project)               the person has no more jobs to do there: what was kept only for them goes
    add(subject, key) -> Who, remove(subject, project)       only if the person gives their keys (`gives_keys`)
    check(session, subject), leave(session, subject)         whether the person is still signed in, and when they sign out

- OnePerson, with ADAPTER_SOURCE=fixed: one person, and the adapter pays.
- Applications, with nano and ADAPTER_APPLICATIONS_URL: queve-nano, which has registered the container, gives it the projects of
  the person who signed in and a key in each one.
- PastedKeys, without that address: each person pastes a key of theirs, once for each project."""

from __future__ import annotations

import base64
import json
import logging
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import quote

import httpx
from django.conf import settings
from django.utils import timezone
from queve_service.errors import QueveError, Unavailable

import adapter
import sources
from vault import Box

from . import texts, tokens

log = logging.getLogger("queve.services")

# A key that queve-nano gives lasts a day. Another one is asked when RENEW is left of it; if it cannot be now, that one is still
# used while ENOUGH is left, more than what lasts the delegated token that carries it (vault.py).
# Another key cuts the former one to ten minutes, and a batch of the platform ends with the key that ordered it. So while the
# person has one there, no other is asked until ENOUGH: one with less than those ten minutes is not cut.
RENEW, ENOUGH = timedelta(hours=1), timedelta(minutes=9)
# What is left at least of the key of a job when it is ordered: its person may go, and nobody else can ask for another one.
LASTING = timedelta(hours=20)

CHECK = 1000                # the projects of which queve-nano says at once whether they are gone


class Payers(adapter.Payers, Protocol):
    gives_keys: bool
    sign_ins: tokens.SignIns

    def projects(self, subject: str) -> tuple[list[sources.Who], list[str]]: ...

    def add(self, subject: str, key: str) -> sources.Who: ...

    def remove(self, subject: str, project: str) -> None: ...

    def check(self, session, subject: str) -> None: ...

    def leave(self, session, subject: str) -> None: ...

    def for_work(self, subject: str, project: str, dead: str = "") -> sources.Who: ...

    def lasting(self, subject: str, project: str) -> None: ...

    def work_done(self, subject: str, project: str) -> None: ...


def none() -> QueveError:
    return QueveError(401, texts.NO_KEY, "no_project_key", type="authentication_error")


def unpaid(message: str) -> QueveError:
    return QueveError(401, message, "key_ended", type="authentication_error")


class KeysThatStay:
    """Of those whose keys are the same whether the person is here or not: a job is paid as what they ask themselves."""

    def for_consumers(self, who: sources.Who) -> frozenset[str] | None:
        return None

    def for_work(self, subject: str, project: str, dead: str = "") -> sources.Who:
        try:
            found = self.who(subject, project)              # ty: ignore[unresolved-attribute] - of the class that has it
        except QueveError as e:
            if isinstance(e, Unavailable):
                raise
            raise unpaid(e.message if e.code == "confidential_project" else texts.WORK_WITHOUT_KEY) from None
        if dead and found.key == dead:
            raise unpaid(texts.WORK_WITHOUT_KEY)
        return found

    def lasting(self, subject: str, project: str) -> None:
        pass

    def work_done(self, subject: str, project: str) -> None:
        pass


class GivesNoKeys:
    gives_keys = False

    def add(self, subject: str, key: str) -> sources.Who:
        raise QueveError(404, texts.NO_KEYS_HERE, "not_found")

    def remove(self, subject: str, project: str) -> None:
        raise QueveError(404, texts.NO_KEYS_HERE, "not_found")


class OnePerson(KeysThatStay, GivesNoKeys):
    """The only person of the source fixed, in their project: the adapter pays."""

    sign_ins: tokens.SignIns            # none: they enter with their password

    def __init__(self, source: sources.Fixed):
        self._who = source.person

    def projects(self, subject: str) -> tuple[list[sources.Who], list[str]]:
        return [self.who(subject, self._who.project)], []

    def who(self, subject: str, project: str) -> sources.Who:
        if subject != self._who.subject or project not in (self._who.project, self._who.address):
            raise none()
        return self._who

    def renewed(self, subject: str, project: str, key: str) -> str:
        return ""

    def check(self, session, subject: str) -> None:
        if subject != self._who.subject:
            raise tokens.signed_out()

    def leave(self, session, subject: str) -> None:
        pass


class WithKeycloak:
    """What the two of queve-nano share: the people who sign in with Keycloak, and their keys, sealed."""

    def __init__(self, client: httpx.Client, secret: str):
        self._client, self._box, self.sign_ins = client, Box(secret, "person-keys"), tokens.SignIns(client, secret)

    def check(self, session, subject: str) -> None:
        self.sign_ins.check(session, subject)

    def leave(self, session, subject: str) -> None:
        self.sign_ins.end(session)

    def _keep(self, who: sources.Who, key: str, expires: datetime | None = None) -> None:
        from .models import PersonKey

        PersonKey.objects.update_or_create(subject=who.subject, project=who.project, defaults={
            "name": who.project_name[:200], "sealed": self._box.seal(key.encode(), self._about(who.subject, who.project)), "expires": expires})

    def _open(self, row) -> str:
        return self._box.open(bytes(row.sealed), self._about(row.subject, row.project)).decode()

    @staticmethod
    def _about(subject: str, project: str) -> str:
        return json.dumps([subject, project])

    @staticmethod
    def _named(who: sources.Who) -> sources.Who:
        """With their name and their address, which the sign-in says."""
        from django.contrib.auth.models import User

        user = User.objects.get(username=who.subject)
        return replace(who, name=user.get_full_name(), email=user.email)


class PastedKeys(KeysThatStay, WithKeycloak):
    """The keys that each person pastes, checked each time against the platform. Never given back; one that the platform says that
    is no longer valid is forgotten."""

    gives_keys = True

    def __init__(self, source: sources.Source, client: httpx.Client, secret: str):
        super().__init__(client, secret)
        self._source = source

    def add(self, subject: str, key: str) -> sources.Who:
        found = adapter.usable(self._source.who(key))
        if found.subject != subject:
            raise QueveError(403, texts.KEY_OF_ANOTHER, "key_of_another", type="permission_error")
        if not found.uid:
            raise QueveError(403, texts.KEY_WITHOUT_PROJECT, "person_only", type="permission_error")
        self._keep(found, key)
        return found

    def remove(self, subject: str, project: str) -> None:
        self._rows(subject).filter(project=project).delete()

    def projects(self, subject: str) -> tuple[list[sources.Who], list[str]]:
        found, gone = [], []
        for row in self._rows(subject):
            try:
                found.append(self._check(row))
            except sources.InvalidKey:
                gone.append(row.name)
        return found, gone

    def who(self, subject: str, project: str) -> sources.Who:
        rows = self._rows(subject)
        if not (row := rows.filter(project=project).first()) and re.fullmatch(sources.NAME_PATTERN, project):
            # By its name in an address, that of an own page of a service: which one has it, its key says.
            row = rows.filter(project__in=[who.project for who in self.projects(subject)[0] if who.address == project]).first()
        if row is None:
            raise none()
        try:
            return self._named(self._check(row))
        except sources.InvalidKey:
            raise none() from None

    def renewed(self, subject: str, project: str, key: str) -> str:
        return ""                                   # only its owner can make another one

    @staticmethod
    def _rows(subject: str):
        from .models import PersonKey

        return PersonKey.objects.filter(subject=subject, expires=None)

    def _check(self, row) -> sources.Who:
        """The person of a key that is kept, as the platform says now: still theirs, and of that project."""
        try:
            who = self._source.who(self._open(row))
            if (who.subject, who.project) != (row.subject, row.project):
                raise sources.InvalidKey
        except sources.InvalidKey:
            row.delete()
            raise
        return who


class Applications(GivesNoKeys, WithKeycloak):
    """The API of queve-nano for its applications, asked with the credential of the container and the token of the person who
    signed in. The projects are asked each time, so whoever leaves one stops at once; the key serves all the requests of the person
    in the project."""

    def __init__(self, client: httpx.Client, secret: str, source: sources.Source | None = None):
        super().__init__(client, secret)
        self._source = source
        self._locks = tokens.Locks()
        pair = f"{settings.OIDC_RP_CLIENT_ID}:{settings.OIDC_RP_CLIENT_SECRET}"
        # Who wants to know all the projects of a person, each time that queve-nano says them (events.py).
        self.told: Callable[[str, list[sources.Who]], None] = lambda subject, projects: None
        self._credential = {"Authorization": f"Basic {base64.b64encode(pair.encode()).decode()}"}

    # -- What the API answers -------------------------------------------------------------------------------------------------

    def _ask(self, method: str, path: str, subject: str = "", body: dict | None = None) -> httpx.Response:
        """An answer of the API, with the token of `subject`: once more, with a renewed one, if it does not take it."""
        token = self.sign_ins.access(subject) if subject else ""
        found = self._send(method, path, token, body)
        if subject and self._refuses_the_person(found):
            found = self._send(method, path, self.sign_ins.access(subject, refused=token), body)
            if self._refuses_the_person(found):
                log.warning("queve-nano does not take the token of a person: their account is disabled, or the token is not for it")
                raise tokens.signed_out()
        if found.status_code == 404:
            raise QueveError(404, texts.NOT_YOURS, "project_not_found")
        if found.status_code not in (200, 204):
            if found.status_code != 503:        # 401, the credential of the container: a fault of its settings, not of the person
                log.error("queve-nano answers %s to the application (%s)", found.status_code, method)
            raise Unavailable()
        return found

    def _send(self, method: str, path: str, token: str, body: dict | None) -> httpx.Response:
        return self._client.request(method, f"{settings.APPLICATIONS_URL}/projects{path}", json=body, timeout=10,
                                    headers={**self._credential, **({"X-Person-Token": token} if token else {})})

    @staticmethod
    def _refuses_the_person(found: httpx.Response) -> bool:
        return found.status_code == 401 and '"invalid_person"' in found.text

    def deleted(self, uids: list[str]) -> list[str]:
        """Those that no longer exist of the projects (Who.uid) of which the container has had a key: for a service that keeps data
        to delete theirs."""
        return [uid for start in range(0, len(uids), CHECK)
                for uid in self._ask("POST", "/check", body={"uids": uids[start:start + CHECK]}).json()["deleted"]]

    # -- The projects and their keys --------------------------------------------------------------------------------------------

    def projects(self, subject: str) -> tuple[list[sources.Who], list[str]]:
        found = [sources.in_nano(subject, project) for project in self._ask("GET", "", subject).json()["projects"]]
        self.told(subject, found)
        return found, []

    def who(self, subject: str, project: str) -> sources.Who:
        return self._in(subject, project)

    def renewed(self, subject: str, project: str, key: str) -> str:
        return self._in(subject, project, dead=key).key

    def for_work(self, subject: str, project: str, dead: str = "") -> sources.Who:
        """While the person is signed in somewhere, as what they ask themselves: in their project, checked now. Without them, only
        the key that was kept for their jobs (leave), which queve-nano stops itself if they leave the project or their account is
        disabled: nobody can ask for another one in their name, and it is not asked to queve-nano to be able to."""
        try:
            if self.sign_ins.anywhere(subject):
                return self._in(subject, project, dead)
        except Unavailable:
            raise
        except QueveError as e:
            if e.code != "signed_out":              # their sign-in ended without them: as if they had left
                raise unpaid(texts.WORK_OUT_OF_PROJECT if e.code == "project_not_found" else e.message) from None
        row = self._kept(subject, project).filter(expires__gt=timezone.now()).first()
        key = self._open(row) if row else ""
        if not key or key == dead:
            raise unpaid(texts.WORK_WITHOUT_PERSON)
        return sources.Who(subject=subject, project=project, project_name=row.name, key=key)

    def lasting(self, subject: str, project: str) -> None:
        if self.sign_ins.anywhere(subject):
            self._in(subject, project, least=LASTING)

    def work_done(self, subject: str, project: str) -> None:
        if not self.sign_ins.anywhere(subject):
            self._kept(subject, project).delete()

    @staticmethod
    def _kept(subject: str, project: str):
        from .models import PersonKey

        return PersonKey.objects.filter(subject=subject, project=project).exclude(expires=None)

    def for_consumers(self, who: sources.Who) -> frozenset[str] | None:
        return frozenset(self._ask("GET", f"/{quote(who.ref, safe='')}/consumers").json()["services"])

    def _in(self, subject: str, project: str, dead: str = "", least: timedelta = RENEW) -> sources.Who:
        """The person in one of their projects, by its identifier or its name in an address. Never in another one instead: somebody
        else would pay."""
        found = next((who for who in self.projects(subject)[0] if project in (who.project, who.address)), None)
        if found is None:
            raise QueveError(404, texts.NOT_YOURS, "project_not_found")
        return replace(self._named(found), key=self._key(adapter.usable(found), dead, least))

    def _key(self, who: sources.Who, dead: str, least: timedelta) -> str:
        """The key of the person in the project, but `dead`: that which is kept, if `least` is left of it, or another one. With a
        batch of theirs in the platform, that which is kept while it can be."""
        from .jobs.models import Sent
        from .models import PersonKey

        # What queve-nano says of a 401 of a model is to ask for another key; but an engine may answer it too.
        if Sent.objects.filter(subject=who.subject, project=who.project, trash__isnull=True).exists():
            least, dead = ENOUGH, "" if dead and self._counts(dead) else dead

        def kept(least: timedelta) -> str:
            row = PersonKey.objects.filter(subject=who.subject, project=who.project, expires__gt=timezone.now() + least).first()
            key = self._open(row) if row else ""
            return key if key != dead else ""

        if key := kept(least):
            return key
        # One at a time: each key that is given takes the place of the former one.
        with self._locks.of(who.subject, who.project):
            if key := kept(least):
                return key
            try:
                given = self._ask("PUT", f"/{quote(who.ref, safe='')}/key", who.subject).json()
            except (Unavailable, httpx.HTTPError):
                if key := kept(ENOUGH):
                    return key
                raise
            self._keep(who, given["key"], datetime.fromisoformat(given["expires"]))
            return given["key"]

    def _counts(self, key: str) -> bool:
        try:
            return self._source is not None and bool(self._source.who(key))
        except sources.InvalidKey:
            return False
        except (QueveError, httpx.HTTPError):
            return True                         # not known: whoever asks next will see

    def leave(self, session, subject: str) -> None:
        """With the last sign-in of the person, their keys go too, but those of the projects where a job of theirs is not done: those
        stay sealed until it ends (work_done), a day at most. If they cannot be taken back now, they end by themselves within a
        day, and nobody has them any more."""
        from .jobs.models import Job
        from .models import PersonKey

        if not self.sign_ins.another(session, subject):
            working = Job.objects.filter(subject=subject, status__in=Job.ACTIVE, via="context").values_list("project", flat=True)
            mine = PersonKey.objects.filter(subject=subject).exclude(expires=None).exclude(project__in=set(working))
            kept = set(mine.values_list("project", flat=True))
            mine.delete()
            try:
                for who in self.projects(subject)[0] if kept else ():
                    if who.project in kept:
                        self._ask("DELETE", f"/{quote(who.ref, safe='')}/key", subject)
            except (QueveError, httpx.HTTPError) as e:
                log.warning("the keys of a person who signed out were not taken back: %s", type(e).__name__)
        super().leave(session, subject)
