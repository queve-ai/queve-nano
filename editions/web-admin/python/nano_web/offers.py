"""What of the AI services the consumers of a project can use.

Their owners choose it. The experts and the notebooks that somebody of the project has shared are
always for them, because whoever shared them has already decided it.
"""

import logging
from collections.abc import Collection, Iterable, Mapping
from typing import Any

import httpx2
from nano.gateway import Gateway, Row

log = logging.getLogger(__name__)

ALWAYS = ("experts", "notebooks")
# What an owner chooses, with the names that the services have in their manifests. The chat goes
# with what it uses.
OFFERS = {
    "chat": ("chat", "skills", "connectors", "web-search"),
    "documents": ("documents",),
    "image": ("image",),
    "speech": ("speech",),
    "transcription": ("transcription",),
    "music": ("music",),
    "video": ("video",),
    "examples": ("hello", "summary_now", "summary_page", "summary_queue"),
}


# What the keys of the consumers can use by the API, with the types of the models of the gateway.
MODELS = {
    "chat": ("chat", "classification"),
    "search": ("embedding", "rerank"),
    "image": ("image",),
    "speech": ("speech",),
    "transcription": ("transcription",),
    "music": ("music",),
    "video": ("video",),
}


# The type of model that each service cannot do without.
SERVED_BY = {
    "chat": ("chat",),
    "documents": ("chat",),
    "examples": ("chat",),
    **{name: (name,) for name in ("image", "speech", "transcription", "music", "video")},
}
EVERY = "all-proxy-models"  # for LiteLLM
HERE, STOPPED, MISSING = "here", "stopped", "missing"
NOTICED = 120  # seconds without a machine: a shorter stop is not told


async def read_types(gateway: Gateway) -> dict[str, str] | None:
    """How the models of each type are. Nothing, if the gateway does not say it."""
    try:
        found: list[dict[str, Any]] = (await gateway.get("/api/v1/availability"))["data"]
    except (httpx2.HTTPError, ValueError, KeyError, TypeError) as problem:
        log.warning("It is not known which models answer: %s", type(problem).__name__)
        return None
    types: dict[str, str] = {}
    for model in found:
        here = model["available"] or (model["seconds"] or 0) < NOTICED
        kind = model["type"]
        types[kind] = HERE if here or types.get(kind) == HERE else STOPPED
    return types


async def read_models(gateway: Gateway, project: str) -> list[tuple[str, bool]]:
    """The models of the platform, and if the project can use each one. None of them: all."""
    team = await gateway.team(project)
    allowed = [name for name in (team or {}).get("models") or [] if name != EVERY]
    try:
        found = [model["id"] for model in (await gateway.get("/api/v1/availability"))["data"]]
    except (httpx2.HTTPError, ValueError, KeyError, TypeError):
        found = []
    # Also a group of models that an administrator has written there.
    return [(name, name in allowed) for name in sorted({*found, *allowed})]


def states(
    wanted: Mapping[str, Collection[str]], types: Mapping[str, str] | None
) -> dict[str, str]:
    """How each thing that an owner chooses is, by the best of its types of model."""
    if types is None:
        return dict.fromkeys(wanted, HERE)
    return {
        name: next((s for s in (HERE, STOPPED) if s in {types.get(k) for k in kinds}), MISSING)
        for name, kinds in wanted.items()
    }


def chosen_models(names: Iterable[str]) -> tuple[str, ...]:
    given = set(names)
    return tuple(name for name in MODELS if name in given)


def types(names: Iterable[str]) -> list[str]:
    """What is written in a key: see `catalogue.py`, in the gateway."""
    return [kind for name in chosen_models(names) for kind in MODELS[name]]


async def write_types(gateway: Gateway, project: str, models: Iterable[str]) -> None:
    """What the keys of the consumers can use from now on. Once for all of them: see `credit.py`, in
    the gateway."""
    team, chosen = await gateway.team(project), types(models)
    metadata = (team or {}).get("metadata") or {}
    if team and metadata.get("consumer_types") != chosen:
        metadata = {**metadata, "consumer_types": chosen}
        await gateway.post("/team/update", {"team_id": project, "metadata": metadata})


async def mark(gateway: Gateway, keys: list[Row], *, consumer: bool) -> None:
    """Whether they are of a consumer. Not the ones of the applications, which never give them to
    the person."""
    for key in keys:
        before = key["metadata"] or {}
        metadata = {name: value for name, value in before.items() if name != "consumer"}
        if consumer:
            metadata["consumer"] = True
        if metadata != before and not before.get("application"):
            await gateway.post("/key/update", {"key": key["token"], "metadata": metadata})


def chosen(names: Iterable[str]) -> tuple[str, ...]:
    """Without the ones that do not exist, and always in the same order."""
    given = set(names)
    return tuple(name for name in OFFERS if name in given)


def allowed(names: Iterable[str]) -> list[str]:
    """What a consumer can use, by the names of the services."""
    return [*ALWAYS, *(service for name in chosen(names) for service in OFFERS[name])]
