"""Who calls and in which project: the piece of the adapter that changes with the platform behind it
(docs/design/platform-adapter.md, 4). A source turns the credential of a request into its person, its project and the
key that pays its models. A person comes only from a credential that is checked here, never from a header that says who
they are: a browser can write one.

    who(credential) -> Who        QueveError if the credential does not count (its answer), 503 if it cannot be known now

- Fixed: one person in one project, with the key that the settings give them; the adapter pays with its own.
- Nano: the key of a person in a project of queve-nano, which says whose it is (GET /api/v1/key) and applies its limits, asked
  with that same key: the adapter has no key of administration.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
from dataclasses import dataclass, field, replace
from typing import Protocol

import httpx
from queve_common.texts import texts_of
from queve_service.errors import QueveError, Unavailable

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


log = logging.getLogger("queve.adapter")

# The identifier and the name of a project, as the SDK reads them (queve_service.addresses, which needs Django).
ID_PATTERN, NAME_PATTERN = "[0-9][0-9a-hjkmnp-tv-z]{9}", "[a-z][a-z0-9-]{1,48}[a-z0-9]"


@dataclass(frozen=True)
class Who:
    subject: str
    project: str                                    # as the contract wants it: opaque, «0000000001» (queve_service.addresses)
    name: str = ""
    email: str = ""
    address: str | None = None                      # the name of the project in an address, if it has one
    project_name: str = ""
    personal: bool = False
    owner: bool = False
    # A project whose data may only be processed where its organisation says. No platform behind the adapter can promise
    # it, so nobody uses a service in it.
    confidential: bool = False
    # What queve-nano says of a project: its name for it, the identity that never repeats, the models that it allows (None: it does
    # not say) and what is left of its limit.
    ref: str = ""
    uid: str = ""
    models: frozenset[str] | None = None
    # What the person may use of the services, by the names of their manifests (None: all). The owners of a project choose it for its
    # consumers, whom a key only names: what they may use is asked apart (Payers.for_consumers).
    consumer: bool = False
    offered: frozenset[str] | None = None
    limit: dict | None = None
    # What pays the models of this person; "" is the key of the adapter.
    key: str = field(default="", repr=False)


class Source(Protocol):
    def who(self, credential: str) -> Who: ...


def refused() -> QueveError:
    return QueveError(401, t("That key is not valid."), "invalid_api_key", type="authentication_error",
                      headers={"WWW-Authenticate": "Bearer"})


class InvalidKey(QueveError):
    """The platform says that the key does not count: a mistake, or it is no longer valid. Not that its person may not use it."""

    def __init__(self):
        e = refused()
        super().__init__(e.status, e.message, e.code, type=e.type, headers=e.headers)


class Fixed:
    def __init__(self, who: Who, credential: str):
        self.person, self._credential = who, credential

    def who(self, credential: str) -> Who:
        if not hmac.compare_digest(credential.encode(), self._credential.encode()):
            raise refused()
        return self.person


# -- queve-nano ------------------------------------------------------------------------------------------------------------------

PERSONAL = later("Personal project")
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
SUBJECT = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")      # the `sub` of a person in Keycloak


def project_id(uid: str) -> str:
    """The identifier of a project in the contract (queve_service.addresses, ID_PATTERN), always the same for its `uid`."""
    number = int.from_bytes(hashlib.sha256(uid.encode()).digest()[:8])
    return str(number % 10) + "".join(ALPHABET[number >> 5 * n & 31] for n in range(1, 10))


def _read(found: httpx.Response, what: str) -> dict:
    """The JSON of an answer that had to be good; 503 if it is not."""
    if found.status_code != 200:
        log.warning("%s answers %s", what, found.status_code)
        raise Unavailable()
    return found.json()


def _manages(found: dict) -> bool:
    """Whether the person manages what the services keep in a project: its owner and its editors do, not its consumers. queve-nano says
    the `role` from 0.12; until then, only whether they own it."""
    return found["role"] in ("owner", "editor") if "role" in found else bool(found.get("owner"))


def in_nano(subject: str, found: dict) -> Who:
    """The person in a project of queve-nano, as its API says it. Its data are of its `uid`: a project that is made again with the
    name of another one is not that one. A personal project is only of its person, who creates and manages there: queve-nano keeps no
    owner of it, and gives it their address of mail as its name."""
    ref, models, personal = found["id"], found.get("models"), bool(found.get("personal"))
    return Who(subject=subject, project=project_id(found["uid"]), address=ref if re.fullmatch(NAME_PATTERN, ref) else None,
               project_name=t(PERSONAL) if personal else found.get("name") or ref, personal=personal, owner=personal or _manages(found),
               # «With sensitive data»: its rule is only about the machines that others lend, not about the providers.
               confidential=bool(found.get("trusted_nodes")), ref=ref, uid=found["uid"],
               models=None if models is None else frozenset(models), limit=_limit(found),
               consumer=not personal and found.get("role") == "consumer",
               offered=None if personal or found.get("services") is None else frozenset(found["services"]))


def _limit(found: dict) -> dict | None:
    """What ends first. From its 0.13, queve-nano also says whose it is (`of`: of the person in the project, of the project or of the key),
    and the one of the person (`own`), though that of the project ends before."""
    if found.get("limit") is None:
        return None
    named = {name: found.get(name) for name in ("limit", "limit_remaining", "limit_reset")}
    return {**named, **({"of": found["limit_of"]} if found.get("limit_of") else {}),
            **({"own": found["person_limit"]} if found.get("person_limit") else {})}


def own_api(openai_url: str) -> str:
    """Where queve-nano answers what is not of OpenAI. Its LiteLLM has /v1 and /api/v1, and so had its address for everybody until its
    version 0.9; from 0.10.0 that one has /api/openai/v1 and /api/queve/v1."""
    root, new = openai_url.removesuffix("/v1"), "/api/openai"
    return f"{root.removesuffix(new)}/api/queve/v1" if root.endswith(new) else f"{root}/api/v1"


class Nano:
    """`url`: own_api()."""

    def __init__(self, client: httpx.Client, url: str):
        self._client, self._url = client, url

    def key(self, credential: str) -> dict | None:
        """What queve-nano says of a key; None if it does not count."""
        if not credential.startswith("sk-"):        # a session, or a token of something else, is not sent anywhere
            return None
        found = self._client.get(f"{self._url}/key", headers={"Authorization": f"Bearer {credential}"})
        return None if found.status_code in (401, 403) else _read(found, "the key, in queve-nano")["data"]

    def who(self, credential: str) -> Who:
        """Whose a key is, and of which project. One that is not of a person, or of no project (that of a program, made in LiteLLM),
        pays and works as somebody that is only that key: `key:…`, which no person of Keycloak can be."""
        data = self.key(credential)
        if data is None:
            raise InvalidKey()
        if "person" not in data or "project" not in data:
            raise QueveError(501, t("This platform does not say whose a key is nor of which project."), "not_implemented")
        own = f"key:{hashlib.sha256(credential.encode()).hexdigest()[:40]}"
        subject = (data["person"] or {}).get("id") or ""
        if not SUBJECT.fullmatch(subject):
            subject = own
        if data["project"] is None:
            return Who(subject=subject, project=project_id(own), project_name=t("Without a project"), key=credential, limit=_limit(data))
        who = in_nano(subject, data["project"])
        # What is left of a limit is of the key: that which ends first, of its own, that of its project and that of the person in it.
        return replace(who, owner=who.owner and subject != own, key=credential, limit=_limit(data))
