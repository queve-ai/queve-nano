"""The keys of the data in the process (docs/design/software-architecture.md, 2.15; config/api/queve-internal-v1.yaml,
/data-keys): the sealed columns of a service are encrypted and decrypted here, with the key of the data of their owner
(a project, or a person in a project), without a call for each value.

    keys.seal(text, (project, subject)) -> str       «qvk1:…»; Unavailable if queve gives no key (never in the clear)
    keys.unseal(value) -> str | None                 the text; None if its key was destroyed (treated as empty)
    keys.prefetch(values)                            the keys of some values asked in one call (a list of rows)
    keys.forget(project=, subject=)                  what this process keeps of them (project.deleting)

The format is that of the Governance (portal/datakeys/fields.py): «qvk1:» and the base64 (url, without padding) of the
identifier of the key (8 bytes, big endian), the nonce (12) and the text encrypted with AES-256-GCM and the additional
data AAD. A value sealed here opens there, and the other way round (portal/tests/test_service_sdk_contract.py).

The Governance gives each key in the clear, only by the internal network, to the process that runs a service with data
of that owner; the process keeps it as long as the answer says (at most MAX_AGE) and forgets it earlier by the events of
deletion. A key destroyed (its project or its person deleted) comes in `gone`: what it encrypted stays unreadable,
also in the backups.
"""

from __future__ import annotations

import base64
import os
import struct
import threading
import time

from queve_common.texts import texts_of

t = texts_of(__file__)

PREFIX = "qvk1:"
AAD = b"queve-column"
MAX_AGE = 300
# The events that forget keys kept (x-queve-invalidated-by of POST /data-keys; Connection.forget).
EVENTS = ("project.deleting", "project.deleted", "member.removed", "person.deleted")


def is_sealed(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def key_id_of(value: str) -> int | None:
    """The identifier of the key that sealed a value (None: not sealed, or not of this format)."""
    if not is_sealed(value):
        return None
    try:
        body = base64.urlsafe_b64decode(value[len(PREFIX):] + "=" * (-len(value[len(PREFIX):]) % 4))
        return struct.unpack(">Q", body[:8])[0]
    except (ValueError, struct.error):
        return None


def seal_with(key_id: int, key: bytes, text: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    body = struct.pack(">Q", key_id) + nonce + AESGCM(key).encrypt(nonce, text.encode(), AAD)
    return PREFIX + base64.urlsafe_b64encode(body).decode().rstrip("=")


def unseal_with(key: bytes, value: str) -> str | None:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        body = base64.urlsafe_b64decode(value[len(PREFIX):] + "=" * (-len(value[len(PREFIX):]) % 4))
        return AESGCM(key).decrypt(body[8:20], body[20:], AAD).decode()
    except (InvalidTag, ValueError):
        return None


class KeyGone(LookupError):
    """queve does not give that key of the data: it was destroyed (its project or its person were deleted)."""


class Keys:
    """The keys of the data of a connection: by owner, to seal; by identifier, to open."""

    def __init__(self, connection, clock=time.monotonic):
        self.connection = connection
        self._clock = clock
        self._lock = threading.Lock()
        self._by_id: dict[int, tuple[bytes, float, tuple[str, str]]] = {}
        self._by_owner: dict[tuple[str, str], int] = {}
        self._gone: dict[int, float] = {}

    def _remember(self, found: dict, seconds: float) -> None:
        until = self._clock() + seconds
        with self._lock:
            for key in found.get("keys", []):
                owner = (key["owner"]["project"], key["owner"].get("subject", ""))
                self._by_id[int(key["id"])] = (base64.b64decode(key["key"]), until, owner)
                self._by_owner[owner] = int(key["id"])
            for gone in found.get("gone", []):
                if str(gone).isdigit():
                    self._gone[int(gone)] = until

    def _ask(self, owners=(), ids=()) -> None:
        from .cache import max_age

        body = {"owners": [{"project": p, "subject": s} for p, s in owners], "ids": [str(i) for i in ids]}
        response = self.connection.call("POST", "data-keys", json=body)
        self._remember(response.json(), max_age(response, MAX_AGE) or 0)

    def _live(self, key_id: int) -> bytes | None:
        with self._lock:
            found = self._by_id.get(key_id)
            if found is not None and found[1] > self._clock():
                return found[0]
            return None

    def _known_gone(self, key_id: int) -> bool:
        with self._lock:
            until = self._gone.get(key_id)
            return until is not None and until > self._clock()

    def for_owner(self, project: str, subject: str = "") -> tuple[int, bytes] | None:
        """The key that seals the data of an owner (made the first time); None if queve does not give one (no master
        key, or a deleted project)."""
        owner = (project, subject)
        if hasattr(self.connection, "catch_up"):
            self.connection.catch_up()    # never a key that another process forgot (its project deleted)
        with self._lock:
            key_id = self._by_owner.get(owner)
        if key_id is not None and (key := self._live(key_id)) is not None:
            return key_id, key
        self._ask(owners=[owner])
        with self._lock:
            key_id = self._by_owner.get(owner)
        key = self._live(key_id) if key_id is not None else None
        return (key_id, key) if key_id is not None and key is not None else None

    def prefetch(self, values) -> None:
        """The keys of the sealed values that it does not have, in one call."""
        wanted = {i for v in values if (i := key_id_of(v)) is not None and self._live(i) is None
                  and not self._known_gone(i)}
        if wanted:
            self._ask(ids=sorted(wanted))

    def seal(self, text: str, owner: tuple[str, str] | None) -> str:
        """The text sealed with the key of its owner. Empty stays empty, and a row without an owner (None: the model
        says it is not of a project) as it is; but an owner without a key is an error (Unavailable): what has to be
        sealed is never kept in the clear."""
        if not text or is_sealed(text) or owner is None:
            return text
        if not owner[0]:
            raise ValueError("a sealed value needs the project of its owner")
        found = self.for_owner(*owner)
        if found is None:
            from .errors import Unavailable

            raise Unavailable(t("queve does not give the key of the data of that project now: nothing is saved without encryption."),
                              "data_key_unavailable")
        return seal_with(found[0], found[1], text)

    def by_id(self, key_id: int) -> bytes:
        """A key by its identifier (the files: files.py), asked if this process does not have it; KeyGone if queve does
        not give it."""
        key = self._live(key_id)
        if key is None and not self._known_gone(key_id):
            self._ask(ids=[key_id])
            key = self._live(key_id)
        if key is None:
            raise KeyGone(key_id)
        return key

    def unseal(self, value: str) -> str | None:
        """The text of a sealed value (a value that is not sealed, as it is); None if it cannot be read."""
        if not is_sealed(value):
            return value
        key_id = key_id_of(value)
        if key_id is None:
            return None
        key = self._live(key_id)
        if key is None and not self._known_gone(key_id):
            self._ask(ids=[key_id])
            key = self._live(key_id)
        return unseal_with(key, value) if key is not None else None

    def unseal_many(self, values) -> list[str | None]:
        values = list(values)
        self.prefetch(values)
        return [self.unseal(v) for v in values]

    def forget(self, *, project: str = "", subject: str | None = None) -> None:
        """The keys of a project (and of its people), of one person in it, or of a person in every project (without
        `project`), forgotten here."""
        with self._lock:
            gone = [i for i, (_, _, owner) in self._by_id.items()
                    if (owner[0] == project or not project and subject) and (subject is None or owner[1] == subject)]
            for key_id in gone:
                owner = self._by_id.pop(key_id)[2]
                self._by_owner.pop(owner, None)

    def clear(self) -> None:
        with self._lock:
            self._by_id.clear()
            self._by_owner.clear()
            self._gone.clear()
