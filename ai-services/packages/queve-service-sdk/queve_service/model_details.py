"""What each model is, in one shape for every platform (docs/design/model-names.md, 6): what the person is told to choose
one, and what a service looks at to offer only those that serve for its use.

    read(entry) -> Model            an entry of GET /models of the platform, as queve writes it
    options(models, …) -> [Option]  those that fit what a service needs of the model of a use (`model_needs` of its
                                    [[service]] in the manifest), the one by default first

What the platform does not say is None: it is never guessed. A model of which something is not known is offered, with
what is not known in `unknown`, for the page to say it: hiding it would leave without models a platform that says only
their names."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass

# The type of each family of queve (portal/config/compute/types.py), as the person is told, and that of each use.
TYPES = {"llm": "chat", "embedding": "embedding", "rerank": "rerank", "stt": "transcription", "tts": "speech",
         "image": "image", "video": "video", "music": "music"}
USE_TYPES = {"chat": "chat", "reasoning": "chat", "agent": "chat", "embedding": "embedding", "rerank": "rerank",
             "stt": "transcription", "tts": "speech", "image": "image"}
# What a price is of, and its units.
OF = ("input", "output", "cached_input")
UNITS = ("token", "character", "second", "image")
# What a service may need of a model: tokens of context at least, and what it has to be able to do.
NEEDS = {"context": int, "vision": bool, "reasoning": bool, "tools": bool}


@dataclass(frozen=True)
class Price:
    of: str                 # OF: what it reads, what it makes, or what it had already read
    credits: float          # for each `per` units, asked at once
    per: int
    unit: str               # UNITS


@dataclass(frozen=True)
class Model:
    name: str
    type: str | None = None                 # one of TYPES
    description: str = ""
    exact: str | None = None                # the exact model of an alias
    context: int | None = None              # in tokens
    vision: bool | None = None
    reasoning: bool | None = None
    tools: bool | None = None
    interactive: bool | None = None         # whether it answers at once now
    deferred: bool | None = None            # whether it takes deferred work
    deferred_factor: float | None = None    # the part of the price that the deferred work pays
    prices: tuple[Price, ...] | None = None     # None: the platform does not say it; free, 0 credits

    def json(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Option(Model):
    unknown: tuple[str, ...] = ()           # what the service needs that nobody has said: "type", or one of NEEDS


def _flag(value) -> bool | None:
    return value if isinstance(value, bool) else None


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _number(value) -> float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def _price(row) -> Price | None:
    """A row of `pricing`; None if it is of something that this SDK does not know."""
    if not isinstance(row, Mapping) or row.get("for") not in OF or row.get("unit") not in UNITS:
        return None
    credits, per = _number(row.get("credits")), row.get("per")
    if credits is None or not isinstance(per, int) or per < 1:
        return None
    return Price(row["for"], credits, per, row["unit"])


def read(entry: Mapping) -> Model:
    context, pricing = entry.get("context"), entry.get("pricing")
    prices = tuple(p for p in map(_price, pricing if isinstance(pricing, list) else ()) if p is not None)
    return Model(name=str(entry["id"]), type=TYPES.get(_text(entry.get("family"))), description=_text(entry.get("description")),
                 exact=_text(entry.get("target")) or None,
                 context=context if isinstance(context, int) and context > 0 else None,
                 vision=_flag(entry.get("vision")), reasoning=_flag(entry.get("reasoning")), tools=_flag(entry.get("tools")),
                 interactive=_flag(entry.get("interactive")), deferred=_flag(entry.get("deferred")),
                 deferred_factor=_number(entry.get("deferred_factor")), prices=prices or None)


def needs_of(manifest: Mapping, use: str, service: str = "") -> dict:
    """What the manifest of an app says that it needs of the model of a use; `service`, in which of its [[service]] (without
    it, the first that says something of that use)."""
    said = [s.get("model_needs", {}) for s in manifest.get("service", []) if not service or s["id"] == service]
    return next((needs[use] for needs in said if use in needs), {})


def problems(needs) -> list[str]:
    """What is wrong in the `model_needs` of a [[service]]."""
    if not isinstance(needs, Mapping):
        return ["model_needs is a table: use = { context = …, vision = true, reasoning = true, tools = true }"]
    found = []
    for use, wanted in needs.items():
        if use not in USE_TYPES or not isinstance(wanted, Mapping):
            found.append(f"model_needs.{use}: a table for one of the uses {', '.join(USE_TYPES)}")
            continue
        for name, value in wanted.items():
            good = isinstance(value, int) and not isinstance(value, bool) and value > 0 if name == "context" else value is True
            if name not in NEEDS or not good:
                found.append(f"model_needs.{use}.{name}: context, in tokens, or vision, reasoning or tools = true")
    return found


def option(model: Model, use: str, needs: Mapping) -> Option | None:
    """The model as an option for a use, or None if it is known that it does not serve."""
    if model.type not in (None, USE_TYPES[use]) or model.interactive is False:
        return None
    unknown = ["type"] if model.type is None else []
    for name, wanted in needs.items():
        has = getattr(model, name)
        if has is None:
            unknown.append(name)
        elif has < wanted:              # of what it can do, False < True
            return None
    return Option(**vars(model), unknown=tuple(unknown))


def options(models: Iterable[Model], use: str, needs: Mapping, default: str = "") -> list[Option]:
    """Those that fit, the one by default first, by its name or by that of its exact model."""
    found = [o for m in models if (o := option(m, use, needs)) is not None]
    return sorted(found, key=lambda o: 0 if o.name == default else 1 if o.exact == default else 2)
