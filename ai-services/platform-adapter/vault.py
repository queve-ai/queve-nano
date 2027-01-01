"""What the adapter keeps (docs/design/platform-adapter.md, 3): the keys of the data of each owner, sealed with the
secret of the adapter; which projects each service has been in, the only ones whose keys it gets; and the audit, a line
of JSON for each entry in audit.jsonl. And the tokens, which it does not keep: each one carries, sealed, who
it is of.

Losing its folder or its secret makes unreadable what the services sealed: a start with another secret fails, instead
of making new keys over the old ones."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# The tokens, each kind sealed with a key of its own: one is never taken for another. The delegated one opens the models; that of
# context, with which the page of a service calls it, carries no key; that of a link opens one address of the API for its person;
# and that of a part, what an executor needs of it (container/services_container/jobs/).
TOKEN, CONTEXT, LINK, PART = "qpa1.", "qpc1.", "qpl1.", "qpw1."
TOKEN_SECONDS = 300
CHECK = b"the secret of this folder"
TABLES = """
CREATE TABLE IF NOT EXISTS secret_check (sealed BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS seen (service TEXT, project TEXT, PRIMARY KEY (service, project));
CREATE TABLE IF NOT EXISTS data_keys (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, subject TEXT NOT NULL,
                                      sealed BLOB NOT NULL, UNIQUE (project, subject));
"""


class WrongSecret(RuntimeError):
    """The folder was sealed with another secret."""


class Box:
    """AES-256-GCM with a key derived from the secret for one use."""

    def __init__(self, secret: str, use: str):
        self._cipher = AESGCM(hmac.new(secret.encode(), f"platform-adapter:{use}".encode(), hashlib.sha256).digest())

    def seal(self, data: bytes, about: str = "", nonce: bytes | None = None) -> bytes:
        nonce = nonce or os.urandom(12)
        return nonce + self._cipher.encrypt(nonce, data, about.encode())

    def open(self, sealed: bytes, about: str = "") -> bytes:
        return self._cipher.decrypt(sealed[:12], sealed[12:], about.encode())


class Vault:
    def __init__(self, folder: Path, secret: str):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._keys, self._tokens = Box(secret, "data-keys"), {
            kind: Box(secret, use) for kind, use in ((TOKEN, "tokens"), (CONTEXT, "context"), (LINK, "links"), (PART, "parts"))}
        self._lock = threading.Lock()
        self._db = sqlite3.connect(folder / "adapter.sqlite3", isolation_level=None, check_same_thread=False)
        self._db.executescript(TABLES)
        found = self._db.execute("SELECT sealed FROM secret_check").fetchone()
        if found is None:
            self._db.execute("INSERT INTO secret_check VALUES (?)", (self._keys.seal(CHECK),))
        else:
            try:
                self._keys.open(found[0])
            except InvalidTag:
                raise WrongSecret(f"{folder} was sealed with another ADAPTER_SECRET") from None
        self._audit = os.fdopen(os.open(folder / "audit.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a",
                                encoding="utf-8")

    def close(self) -> None:
        self._db.close()
        self._audit.close()

    def _ask(self, query: str, *values) -> tuple | None:
        """The first row of a query. One at a time: the threads of the server share the connection, and it is not made for that."""
        with self._lock:
            return self._db.execute(query, values).fetchone()

    # -- The projects of each service, and the keys of their data ---------------------------------------------------------

    def saw(self, service: str, project: str) -> bool:
        """Whether it is the first time."""
        with self._lock:
            return self._db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (service, project)).rowcount > 0

    def has_seen(self, service: str, project: str) -> bool:
        return self._ask("SELECT 1 FROM seen WHERE service = ? AND project = ?", service, project) is not None

    def key_of(self, project: str, subject: str) -> tuple[int, bytes]:
        """The key of the data of an owner, made the first time."""
        about = json.dumps([project, subject])
        found = self._ask("SELECT id, sealed FROM data_keys WHERE project = ? AND subject = ?", project, subject)
        if found is None:
            self._ask("INSERT OR IGNORE INTO data_keys (project, subject, sealed) VALUES (?, ?, ?)",
                      project, subject, self._keys.seal(os.urandom(32), about))
            found = self._ask("SELECT id, sealed FROM data_keys WHERE project = ? AND subject = ?", project, subject)
        assert found
        key_id, sealed = found
        return key_id, self._keys.open(sealed, about)

    def owner_of(self, key_id: int) -> tuple[str, str] | None:
        return self._ask("SELECT project, subject FROM data_keys WHERE id = ?", key_id)

    # -- The audit ------------------------------------------------------------------------------------------------------------

    def audit(self, entry: dict) -> None:
        with self._lock:
            self._audit.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self._audit.flush()

    # -- The tokens ---------------------------------------------------------------------------------------------------

    def token(self, claims: dict, kind: str = TOKEN, seconds: float = TOKEN_SECONDS) -> tuple[str, float]:
        """A token that says `claims`, which only the adapter reads, and when it ends."""
        until = time.time() + seconds
        return self._sealed({**claims, "exp": until}, kind), until

    def link(self, claims: dict, until: float) -> str:
        """That of a link. The same for the same file until it ends: a page that asks again does not load it again."""
        return self._sealed({**claims, "exp": until}, LINK, fixed=True)

    def _sealed(self, claims: dict, kind: str, fixed: bool = False) -> str:
        data = json.dumps(claims).encode()
        # With a nonce that comes from what it seals, two different links never share one.
        nonce = hashlib.sha256(LINK.encode() + data).digest()[:12] if fixed else None
        return kind + base64.urlsafe_b64encode(self._tokens[kind].seal(data, nonce=nonce)).decode().rstrip("=")

    def claims(self, token: str, kind: str = TOKEN) -> dict | None:
        """What a token says; None if it is not of the adapter, or it has ended."""
        if not token.startswith(kind):
            return None
        text = token[len(kind):]
        try:
            found = json.loads(self._tokens[kind].open(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))))
        except (InvalidTag, ValueError):
            return None
        return found if found["exp"] > time.time() else None
