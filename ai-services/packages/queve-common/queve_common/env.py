"""${VAR} and ${VAR:-default} in the files that the pieces read at start (the slots of the worker of the services VM,
which the scheduler reads too, and the models of the admission queue, both generated from the catalog of compute by
scripts/compute-config.py), with the values of the environment of the container (docs/design/software-architecture.md,
2.6).

One meaning for every piece: a variable that is not set, or is empty, takes its default; without a default it is
an error, so that a piece does not start with an address or a model that nobody gave it. Whoever needs the empty
string instead passes strict=False. Names as in Compose and the shell (a letter or _, then letters, digits or _).
Neither ${VAR-default} nor $VAR: the files do not use them.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def expand(text: str, environ: Mapping[str, str] | None = None, *, strict: bool = True) -> str:
    """`text` with its variables replaced by their values in `environ` (by default, os.environ when called).
    A variable without a value nor a default raises ValueError, or gives "" with strict=False."""
    environ = os.environ if environ is None else environ

    def value(match: re.Match) -> str:
        found = environ.get(match.group(1), "")
        if found:
            return found
        if match.group(2) is not None:
            return match.group(2)
        if strict:
            raise ValueError(f"the variable {match.group(1)} is not set")
        return ""

    return _VARIABLE.sub(value, text)
