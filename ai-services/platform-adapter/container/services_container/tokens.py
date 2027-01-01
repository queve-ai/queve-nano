"""The tokens that Keycloak gave to the people who signed in: kept sealed, a row for each sign-in, never in the browser. The one of
access is what queve-nano wants to know who asks (payers.Applications), and its renewal, how a disabled account is known without
reading the accounts. It is renewed when it is about to end; when Keycloak no longer does it (its session ended, or the account is
disabled), that sign-in is over, and the person signs in again."""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import timedelta

import httpx
from django.conf import settings
from django.utils import timezone
from queve_service.errors import QueveError, Unavailable

from vault import Box

from . import texts

log = logging.getLogger("queve.services")

MARGIN = 30                 # a token is renewed these seconds before its end
SESSION = "sign_in"         # the number of the sign-in, in the session


def signed_out() -> QueveError:
    return QueveError(401, texts.SIGNED_OUT, "signed_out", type="authentication_error")


class Locks:
    """One at a time for each thing, with a few locks for all of them: there is one process (container/Dockerfile)."""

    def __init__(self):
        self._locks = [threading.Lock() for _ in range(64)]

    def of(self, *about) -> threading.Lock:
        return self._locks[hash(about) % len(self._locks)]


class SignIns:
    def __init__(self, client: httpx.Client, secret: str):
        self._client, self._box, self._locks = client, Box(secret, "sign-ins"), Locks()

    def start(self, session, subject: str, given: dict) -> None:
        from .models import SignIn

        SignIn.objects.filter(ends__lt=timezone.now()).delete()
        session[SESSION] = SignIn.objects.create(subject=subject, sealed=self._seal(subject, given),
                                                 ends=timezone.now() + timedelta(seconds=settings.SESSION_COOKIE_AGE)).pk

    def end(self, session) -> None:
        from .models import SignIn

        SignIn.objects.filter(pk=session.pop(SESSION, None)).delete()

    def another(self, session, subject: str) -> bool:
        """Whether the person has signed in somewhere else too."""
        return self._rows(subject).exclude(pk=session.get(SESSION)).exists()

    def anywhere(self, subject: str) -> bool:
        return self._rows(subject).exists()

    def check(self, session, subject: str) -> None:
        """401 if the sign-in of a session is over."""
        row = self._rows(subject).filter(pk=session.get(SESSION)).first()
        if row is None or not self._access(row):
            raise signed_out()

    def access(self, subject: str, refused: str = "") -> str:
        """The token of access of a person, of any of their sign-ins; never `refused`, which queve-nano has not taken."""
        for row in self._rows(subject).order_by("-pk"):
            if token := self._access(row, refused):
                return token
        raise signed_out()

    @staticmethod
    def _rows(subject: str):
        from .models import SignIn

        return SignIn.objects.filter(subject=subject, ends__gt=timezone.now())

    def _access(self, row, refused: str = "") -> str:
        """The token of a sign-in, renewed if it is needed; "" if the sign-in is over."""
        if token := self._good(row, refused):
            return token
        # One at a time: a Keycloak that takes each token of renewal only once would end the session at the second.
        with self._locks.of(row.pk):
            now = self._rows(row.subject).filter(pk=row.pk).first()
            if now is None:
                return ""
            if token := self._good(now, refused):
                return token
            given = self._renew(self._open(now)["refresh"])
            if given is None:
                now.delete()
                return ""
            # Nothing is changed, nor made again, if the person has left meanwhile.
            kept = self._rows(now.subject).filter(pk=now.pk).update(sealed=self._seal(now.subject, given))
            return given["access_token"] if kept else ""

    def _good(self, row, refused: str) -> str:
        kept = self._open(row)
        return kept["access"] if kept["until"] - MARGIN > time.time() and kept["access"] != refused else ""

    def _renew(self, refresh: str) -> dict | None:
        found = self._client.post(settings.OIDC_OP_TOKEN_ENDPOINT, timeout=settings.OIDC_TIMEOUT, data={
            "grant_type": "refresh_token", "refresh_token": refresh, "client_id": settings.OIDC_RP_CLIENT_ID,
            "client_secret": settings.OIDC_RP_CLIENT_SECRET})
        if found.status_code == 200:
            return found.json()
        if found.status_code == 400 and '"invalid_grant"' in found.text:
            return None
        log.warning("Keycloak answers %s to the renewal of a token", found.status_code)
        raise Unavailable()

    def _seal(self, subject: str, given: dict) -> bytes:
        return self._box.seal(json.dumps({"access": given["access_token"], "refresh": given.get("refresh_token", ""),
                                          "until": time.time() + given["expires_in"]}).encode(), subject)

    def _open(self, row) -> dict:
        return json.loads(self._box.open(bytes(row.sealed), row.subject))
