"""The decision about a request (POST /internal/v1/decisions of portal-internal; docs/design/custom-services.md, 1.1): what
the portal gives the door before each one, written here and nowhere else.

- **Answer** is what goes over the wire: each field with its type and what it says. The portal writes it
  (portal/projects/decisions.py), and mypy checks there its names and its types; its tests pass every decision by problems().
- **Decision** is what the door reads of it (read): each field already with its type, and its default if the answer does not
  say it. The door names no key of the answer by itself: one that is misspelt is an error, not a None.

**Two versions talk to each other** during a hot update. So, of one that is newer, read() leaves out the fields that it does
not know; of one that is older, a field that is missing has its default, which is what was done before that field existed. A
value of another type counts as not said, never as a permission. To change the decision: a new field is optional, with its
default here; one that goes, or changes its meaning, only once no version in use reads it."""

from __future__ import annotations

import re
import types
import typing
from dataclasses import dataclass
from functools import cache
from typing import Any, TypedDict

from .audience import SENSITIVITIES

# -- What the portal writes -------------------------------------------------------------------------------------------------


class LimitsSaid(TypedDict):
    """The limits per minute, which the door counts (door/limits.py)."""
    rpm: int | None
    tpm: int | None
    per: str                        # api_key (those of the key) or end_user (of each end user of the key of the chat)


class DataSaid(TypedDict):
    """Whose the data of the request are and how sensitive: which donated GPUs may answer it (queve_common.audience)."""
    project: str                    # p<its number>
    sensitivity: str                # one of SENSITIVITIES


class DeprecationSaid(TypedDict, total=False):
    """The notice of a deprecated model, in seconds since 1970 (compute.Catalog.deprecation)."""
    at: int | None
    sunset: int | None


class BudgetSaid(TypedDict):
    """The limit that rules over who asks with a key, in credits, and what was spent against it."""
    max: float | None
    spent: float


class ServedBySaid(TypedDict):
    """Where the service that serves a model answers it, and the token of context of who asks for it."""
    url: str
    token: str


class Part(TypedDict, total=False):
    """All that an answer may say, and none of it always."""
    managed: bool                      # whether the portal manages who asks (a person), or it is a service of queve
    prices: int | None                 # the number of the list of prices in force
    lane: str                          # interactive or, inside a deferred job, that of the job
    ttl: int                           # how long its ticket is valid, in seconds
    fallback_ttl: int                  # how long it stands while the portal does not answer; 0: it does not
    ticket: str | None                 # the decision signed (queve_common.ticket)
    # Of a refusal: what the client gets
    reason: str                        # quota, refused, model_unavailable, or unknown (a key that is nobody's)
    status: int
    message: str
    retry_after: int | None            # in seconds; null, without Retry-After
    type: str                          # the `type` of the error of OpenAI, if it is not that of its code
    param: str                         # the field of the request that it refuses
    # Who asks
    project: str
    person: str
    priority: str
    mode: str
    key: str                           # of a token of context: the key and the end user to count
    end_user: str
    limits: LimitsSaid
    budget: BudgetSaid
    data: DataSaid
    # A request inside a deferred job (docs/design/custom-services.md, 2.15)
    job: str
    price_factor: float                # what its price is multiplied by
    # Where it goes
    served: bool                       # a service serves the model: it does not go to the gateway
    served_by: ServedBySaid
    serve: str                         # the name that the gateway is asked for (it may be the route to the servers of queve)
    says: str                          # its name for who asks and for the ledger
    own_only: bool                     # whether it may only go to the servers of queve
    fallback_serve: str | None         # `serve` while the portal does not answer; null: it goes nowhere
    queue: str | None                  # its admission queue; null: it has none
    price_item: str | None             # its entry in the list of prices
    external: bool                     # a model of others, which is not asked as those of queve
    deprecation: DeprecationSaid


class Answer(Part):
    allow: bool


# What the portal says and the door does not use.
UNREAD = frozenset({"managed", "mode", "ttl", "ticket"})


def _fits(value, kind) -> bool:
    if typing.is_typeddict(kind):
        return isinstance(value, dict) and not problems(value, kind)
    if typing.get_origin(kind) in (typing.Union, types.UnionType):
        return any(_fits(value, k) for k in typing.get_args(kind))
    if kind in (int, float):
        return isinstance(value, (int, kind)) and not isinstance(value, bool)
    return isinstance(value, kind)


def problems(said: Any, kind: type = Answer) -> list[str]:
    """What an answer has that is not of the type: a name that nobody knows, one missing, a value of another type. For the
    tests of who writes it; the door takes what it can read."""
    fields = _fields(kind)
    found = [f"{name}: not a field of {kind.__name__}" for name in said if name not in fields]
    found += [f"{name}: missing" for name, (_, required) in fields.items() if required and name not in said]
    return found + [f"{name}: {said[name]!r}" for name, (expected, _) in fields.items()
                    if name in said and not _fits(said[name], expected)]


@cache
def _fields(kind: type) -> dict[str, tuple[Any, bool]]:
    """The type of each field, and whether it is always there."""
    required = getattr(kind, "__required_keys__")  # noqa: B009 - no type of a TypedDict says it has them
    return {name: (hint, name in required) for name, hint in typing.get_type_hints(kind).items()}


# -- What the door reads ------------------------------------------------------------------------------------------------------

# The lanes of a request inside a deferred job (the token of the execution of a deferred call to a service).
VERY_LOW = "very_low"
JOB_LANES = ("deferred", VERY_LOW)
RETRY_AFTER = 60                # of a refusal that does not say it
_PROJECT = re.compile(r"p[0-9]{1,18}")


def _text(value) -> str | None:
    return value if isinstance(value, str) else None


def _whole(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _number(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _table(value) -> dict:
    return value if isinstance(value, dict) else {}


@dataclass(frozen=True, slots=True)
class Limits:
    rpm: int | None = None          # None: without a limit
    tpm: int | None = None
    per: str = ""

    @classmethod
    def read(cls, said) -> Limits | None:
        """None: it says no limit."""
        found = _table(said)
        rpm, tpm = (n if (n := _whole(found.get(k))) is not None and n > 0 else None for k in ("rpm", "tpm"))
        return cls(rpm, tpm, _text(found.get("per")) or "") if rpm or tpm else None


@dataclass(frozen=True, slots=True)
class Data:
    """Both, or neither: without one of them, nobody knows whose the data are."""
    project: str = ""
    sensitivity: str = ""

    @classmethod
    def read(cls, said) -> Data:
        project, sensitivity = _text(_table(said).get("project")), _table(said).get("sensitivity")
        known = project is not None and _PROJECT.fullmatch(project) and sensitivity in SENSITIVITIES
        return cls(project or "", sensitivity) if known else NOBODY


NOBODY = Data()


@dataclass(frozen=True, slots=True)
class Deprecation:
    at: int | None = None
    sunset: int | None = None

    @classmethod
    def read(cls, said) -> Deprecation:
        return cls(_whole(_table(said).get("at")), _whole(_table(said).get("sunset")))


@dataclass(frozen=True, slots=True)
class Budget:
    max: float | None = None
    spent: float | None = None

    @classmethod
    def read(cls, said) -> Budget:
        return cls(_number(_table(said).get("max")), _number(_table(said).get("spent")))


@dataclass(frozen=True, slots=True)
class ServedBy:
    url: str
    token: str

    @classmethod
    def read(cls, said) -> ServedBy | None:
        """None: the door does not know where, and the request is not available."""
        url, token = _text(_table(said).get("url")), _text(_table(said).get("token"))
        return cls(url.rstrip("/"), token) if url and url.startswith("http") and token else None


@dataclass(frozen=True, slots=True)
class Decision:
    allow: bool = True
    prices: int | None = None
    lane: str = ""
    fallback_ttl: float = 0
    reason: str = ""
    status: int | None = None       # of a refusal, an error (a refusal is never a 200); None: that of a quota that ran out
    message: str = ""
    retry_after: int | None = RETRY_AFTER
    type: str | None = None
    param: str | None = None
    project: str = ""
    person: str = ""
    priority: str = ""
    key: str = ""
    end_user: str = ""
    limits: Limits | None = None
    budget: Budget = Budget()
    data: Data = NOBODY
    job: str = ""
    price_factor: float = 1.0       # only inside a deferred job
    served: bool = False
    served_by: ServedBy | None = None
    serve: str = ""                 # "": it does not say it (a model that a service serves)
    says: str = ""
    own_only: bool = False
    fallback_serve: str = ""
    queue: str | None = None        # "": it has none; None: it does not say, and the door looks for it by the name of the model
    price_item: str = ""
    external: bool = False
    deprecation: Deprecation = Deprecation()

    @classmethod
    def read(cls, said: dict) -> Decision:
        """What an answer says; see above what it does with what it does not know."""
        text = {name: _text(said.get(name)) or "" for name in _TEXTS}
        retry = said.get("retry_after", RETRY_AFTER)
        in_job = text["job"] != "" and text["lane"] in JOB_LANES
        factor = _number(said.get("price_factor")) if in_job else None
        queue, status = said.get("queue", _UNSAID), _whole(said.get("status"))
        return cls(**text, allow=said.get("allow", True) is True, prices=_whole(said.get("prices")),
                   fallback_ttl=_number(said.get("fallback_ttl")) or 0, status=status if status is not None and 400 <= status < 600 else None,
                   retry_after=None if retry is None else _whole(retry) or RETRY_AFTER,
                   type=_text(said.get("type")), param=_text(said.get("param")),
                   limits=Limits.read(said.get("limits")), budget=Budget.read(said.get("budget")), data=Data.read(said.get("data")),
                   price_factor=factor if factor is not None and factor >= 0 else 1.0,
                   served=bool(said.get("served")), served_by=ServedBy.read(said.get("served_by")),
                   own_only=bool(said.get("own_only")), queue=None if queue is _UNSAID else _text(queue) or "",
                   external=bool(said.get("external")), deprecation=Deprecation.read(said.get("deprecation")))

    @property
    def in_job(self) -> bool:
        """Whether the request is made inside a deferred job."""
        return self.job != "" and self.lane in JOB_LANES


_UNSAID = object()
_TEXTS = ("lane", "reason", "message", "project", "person", "priority", "key", "end_user", "job", "serve", "says", "fallback_serve",
          "price_item")
