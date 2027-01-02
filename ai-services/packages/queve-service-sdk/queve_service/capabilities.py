"""The capabilities, on both sides of the contract: those that a service declares, and those that the platform has.

**Those of a service** (config/api/queve-manifest-v1.schema.json, `capabilities`; docs/design/software-
architecture.md, 2.18): the optional parts of the contract that it uses, declared in its manifest. The core (the
context, the public API, the keys of the data, the events, the deletion and the audit) is for every service; a
capability, only for one that declares it, and queve refuses its operations to one that does not
(403 capability_not_declared).

    manifest_of(service) -> dict                     its queve-service.toml, as it is written ({} if it has none)
    said(service, text) -> str                       a text of its manifest, in the language of the request
    Capabilities(manifest).has("served-models@1")    whether it declares it
    Capabilities(manifest).require("…")              Missing if not: what uses it says so when the service starts
    problems(manifest) -> [str]                      what does not fit with this SDK: a contract of another major
                                                     version, or of a minor one later than its own, and a capability
                                                     that it does not know
    check(services)                                  Incompatible if a manifest of those has problems: the process that
                                                     runs them does not start (state/apps.py; in queve, also
                                                     portal/config/manifests.py)

**Those of the platform** (PLATFORM; GET /internal/v1/default-models, `capabilities`): not every platform that speaks the
contract is queve (platform-adapter/), and what one lacks is optional. The basic part, that every one has: the context, the
models, the keys of the data and the audit. A service asks whether there is one, never on which platform it is:

    service.platform.has("jobs@1")                   whether the platform has it, to do without it
    service.platform.require("jobs@1")               501 capability_absent if not, as the platform answers what needs it
    needed_by(path)                                  the one that a route of the platform needs ("", the basic part)
"""

from __future__ import annotations

import importlib.util
import re
import tomllib
from pathlib import Path

from queve_common.texts import texts_of

from . import CONTRACT, model_details
from .errors import QueveError

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


MANIFEST = "queve-service.toml"
KNOWN = {
    "federated-identity@1": later("an identity by project and person for an application with its own sign-in"),
    "served-models@1": later("models that it serves itself at /api/openai/v1"),
    "anonymous-access@1": later("requests of people without an account, within the limits of the door"),
    "own-pages@1": later("pages of its own outside the shell, with their middleware"),
}
# Those that a platform may lack: those of above, which it gives to who declares them, and these, that nobody declares.
PLATFORM = {
    **KNOWN,
    "jobs@1": later("jobs in the background and deferred calls"),
    "prices@1": later("the prices, the quota and what each person spends"),
    "events@1": later("the events, the deletion of projects with its confirmation and the events that a service sends"),
    "files@1": later("the files of the platform, by their reference"),
    "pages@1": later("the shell, where the pages of the services are shown"),
    "peers@1": later("the API of a service for the others"),
    "notices@1": later("the notices to a person when what they ordered ends"),
    "marking@1": later("the invisible marks of what is generated with AI, and the visible one in an image"),
}
_NEEDS = [(re.compile(pattern), name) for pattern, name in (
    (r"/internal/v1/(events|deletion)(/|$)", "events@1"),
    (r"/internal/v1/identities(/|$)", "federated-identity@1"),
    (r"/(internal/v1|api/openai/v1)/files(/|$)", "files@1"),
    (r"/internal/[a-z][a-z0-9_]*/v1/api/", "peers@1"),
    (r"/api/queve/v1/(jobs|projects/[^/]+/job-links)(/|$)", "jobs@1"),
    (r"/api/queve/v1/(prices|me/usage)(/|$)", "prices@1"),
)]


class Missing(RuntimeError):
    """The service uses a capability that its manifest does not declare."""


class Incompatible(RuntimeError):
    """A service asks a version of the contract or a capability that this SDK does not have."""


def manifest_of(service: str) -> dict:
    spec = importlib.util.find_spec(service)
    for folder in (spec.submodule_search_locations or []) if spec else []:
        path = Path(folder) / MANIFEST
        if path.is_file():
            return tomllib.loads(path.read_text(encoding="utf-8"))
    return {}


def said(service: str, text: str) -> str:
    """A text of the manifest of a service (its name, a title, a label), in the language of the request, with the catalogue of that
    service (locale/ next to the manifest)."""
    spec = importlib.util.find_spec(service) if service and text else None
    folders = (spec.submodule_search_locations or []) if spec else []
    return next((texts_of(str(Path(folder) / MANIFEST))(text) for folder in folders), text)


def compatible(wanted: str, offered: str = CONTRACT) -> bool:
    """Whether a service that asks the contract `wanted` («<major>.<minor>») runs with `offered`: the same major, and a
    minor that is not later."""
    try:
        w_major, w_minor = (int(n) for n in wanted.split("."))
        o_major, o_minor = (int(n) for n in offered.split("."))
    except ValueError:
        return False
    return w_major == o_major and w_minor <= o_minor


class Capabilities:
    def __init__(self, manifest: dict):
        found = manifest.get("capabilities") or []
        self.declared = frozenset(str(c) for c in found) if isinstance(found, list) else frozenset()

    def has(self, name: str) -> bool:
        return name in self.declared

    def require(self, name: str) -> None:
        if name not in self.declared:
            raise Missing(f"the manifest does not declare the capability {name!r} (capabilities = [\"{name}\"])")


class Platform(Capabilities):
    """Those of the platform behind a connection (Connection.platform)."""

    def has(self, name: str) -> bool:
        if name not in PLATFORM:
            raise ValueError(f"no platform has the capability {name!r}: {', '.join(sorted(PLATFORM))}")
        return name in self.declared

    def require(self, name: str) -> None:
        if not self.has(name):
            raise absent(name)


def absent(name: str) -> QueveError:
    return QueveError(501, t("This platform does not have {0} ({1}).", t(PLATFORM[name]), name), "capability_absent")


def needed_by(path: str) -> str:
    return next((name for pattern, name in _NEEDS if pattern.match(path)), "")


def problems(manifest: dict) -> list[str]:
    found = []
    if "contract" in manifest and not compatible(str(manifest["contract"])):
        found.append(f"it asks the contract {manifest['contract']}, and this SDK speaks {CONTRACT}")
    for name in Capabilities(manifest).declared - set(KNOWN):
        found.append(f"unknown capability {name}")
    for service in manifest.get("service") or []:
        found += model_details.problems(service.get("model_needs", {}))
    return sorted(found)


def check(services) -> None:
    found = [f"{service}: {problem}" for service in services for problem in problems(manifest_of(service))]
    if found:
        raise Incompatible("; ".join(found))
