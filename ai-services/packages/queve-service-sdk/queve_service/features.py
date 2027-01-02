"""The features of the deployment, as a service of the SDK sees them (the manifest of each service declares its own,
[[feature]]; in queve, portal/config/features.py): a function that the deployment turns on or off, whose routes answer
404 (feature_disabled) when it is off.

    enabled(name) -> bool       whether a feature is on
    require(name)               QueveError 404 feature_disabled when it is off (in a route)
    of(manifests, environ, has) -> [name]     those that are on where nobody of queve says it (a platform without its settings)
    use(enabled)                the answer of queve, in a process that has it (the Governance and the services host)
    answer()                    the one in use (None: the environment), to give it back after a test

In the tests of a service (the fixture queve), queve.feature(name, False) turns one off, alone or installed.

Alone, each one is what its variable says (FEATURE_<NAME>, in the environment of the process, the same that queve
reads), and on without it: a service alone has everything it declares.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping

from queve_common.texts import texts_of

from .errors import QueveError

t = texts_of(__file__)

TRUE = ("1", "true", "yes", "on")
_enabled = None


def use(enabled) -> None:
    """The answer of queve: a function of the name of a feature that says whether it is on (None: the environment)."""
    global _enabled
    _enabled = enabled


def answer():
    return _enabled


def from_environment(name: str) -> bool:
    return os.environ.get(f"FEATURE_{name.upper()}", "true").strip().lower() in TRUE


def enabled(name: str) -> bool:
    if _enabled is not None:
        return bool(_enabled(name))
    return from_environment(name)


def require(name: str) -> None:
    if not enabled(name):
        raise QueveError(404, t("This feature is not available in this service."), "feature_disabled")


def of(manifests: Iterable[dict], environ: Mapping[str, str], has: Callable[[str], bool]) -> frozenset[str]:
    """The features that are on for the services of those manifests on a platform that is not queve: each one as its variable or its
    default says, if the one that it needs is on and the platform has what it needs of it (`has`, a capability). Of the features of
    queve, `jobs` is the queue of the platform; any other that no manifest declares is off."""
    declared = {f["name"]: f for manifest in manifests for f in manifest.get("feature", [])}

    def on(name: str, *asked: str) -> bool:
        if name == "jobs":
            return has("jobs@1")
        feature = declared.get(name)
        if feature is None or name in asked:
            return False
        given = environ.get(feature["variable"], "").strip().lower()
        return ((given in TRUE if given else feature["default"]) and ("capability" not in feature or has(feature["capability"]))
                and ("needs" not in feature or on(feature["needs"], *asked, name)))

    return frozenset(filter(on, [*declared, "jobs"]))
