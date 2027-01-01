"""The types of job of the services of this container, as their manifests declare them ([[job_type]]), with the attributes that
count here. Those of the price and of the quota do not: there is none (`prices@1`)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from queve_common.texts import Texts
from queve_service.capabilities import manifest_of, said as said_by
from queve_service.errors import QueveError
from queve_service.settings import value

t = Texts(Path(__file__).resolve().parents[1])


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text



@dataclass(frozen=True)
class Type:
    name: str
    service: str
    pattern: str = "hooks"
    label: str = ""
    hooks: bool = False
    id_prefix: str = "job_"
    # A part that fails takes the job with it; if not, its service decides with those that ended well.
    fatal_part_failure: bool = True
    in_jobs_api: bool = True
    silent: bool = False            # its service says itself how it goes, where it is used
    max_active: int = 0
    max_per_project_day: int = 0
    noun: str = later("jobs")
    default_format: str = ""
    result_labels: dict = field(default_factory=dict)
    cost: tuple = ()

    @property
    def immediate(self) -> bool:
        return self.pattern == "immediate"

    def told(self, text: str) -> str:
        """A text of its manifest (its label, its noun, that of a result), or one of here, in the language of the request."""
        return t(said_by(self.service, text))

    def plausible(self, params: dict) -> None:
        """What the service says that it measured, believed only up to the limits of its manifest, as in queve."""
        for rule in self.cost:
            for concept, limit in (rule.get("limits") or {}).items():
                path = re.fullmatch(r"params\.(\w+)", str(rule.get(concept, "")))
                said = params.get(path[1]) if path else None
                if isinstance(said, int | float) and not 0 <= said <= limit:
                    raise QueveError(400, t("«params»: {0} = {1} cannot be: from 0 to {2}.",
                                            concept, f"{said:g}", f"{limit:g}"), "implausible_quantity")


def of(services: Iterable[str]) -> dict[str, Type]:
    """A limit is a number, or the name of the setting of the service that gives it."""
    found = {}
    for service in services:
        for said in (manifest := manifest_of(service)).get("job_type", []):
            said = said | {name: int(value(manifest, said[name])) for name in ("max_active", "max_per_project_day") if isinstance(said.get(name), str)}
            known = {name: said[name] for name in Type.__dataclass_fields__ if name in said and name not in ("service", "cost", "hooks")}
            attributes: dict[str, Any] = {"in_jobs_api": said.get("pattern") != "immediate", "label": said["name"], **known, "service": service,
                                          "hooks": said.get("hooks") is True, "cost": tuple(said.get("cost", ()))}
            kind = Type(**attributes)
            found[kind.name] = kind
    return found
