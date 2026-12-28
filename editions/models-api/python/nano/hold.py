"""The hours of the week, of the batches and of the nodes, and the engines that have a queue."""

import re
from collections.abc import Collection
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PERIOD = re.compile(r"([a-z]{3})(?:-([a-z]{3}))? (\d{1,2})-(\d{1,2})")
# The label `instance` is the name of a node, or the address of any other engine. vLLM-Omni is
# not here: only batches use it, so the queue is their own. It also has the numbers of vLLM for
# each stage, that do not change when it has nothing to do.
QUEUES = (
    'sum by (instance) ({__name__=~"vllm:num_requests_waiting|sglang:num_queue_reqs'
    '|llamacpp:requests_deferred",stage=""})'
)
Hours = set[tuple[int, int]]


def parse(text: str) -> Hours:
    """Each hour of the week in periods such as `mon-fri 9-20, sat 10-14`."""
    hours: Hours = set()
    for period in filter(None, (part.strip().lower() for part in text.split(","))):
        found = PERIOD.fullmatch(period)
        first, last = (found[1], found[2] or found[1]) if found else ("", "")
        start, end = (int(found[3]), int(found[4])) if found else (0, 0)
        if first not in DAYS or last not in DAYS or not start < end <= 24:  # noqa: PLR2004
            message = f"Hours: {period!r} is not like 'mon-fri 9-20'"
            raise ValueError(message)
        days = range(DAYS.index(first), DAYS.index(last) + 1)
        if not days:
            message = f"Hours: in {period!r}, the week starts on Monday"
            raise ValueError(message)
        hours |= {(day, hour) for day in days for hour in range(start, end)}
    return hours


def dates(text: str) -> set[date]:
    """Days such as `2026-12-25`, or `2027-08-01/2027-08-31`."""
    found: set[date] = set()
    for part in text.replace(",", " ").split():
        first, _, last = part.partition("/")
        start, end = date.fromisoformat(first), date.fromisoformat(last or first)
        found |= {start + timedelta(days) for days in range((end - start).days + 1)}
    return found


def within(hours: Hours, now: datetime, holidays: Collection[date] = ()) -> bool:
    """A holiday is a Sunday."""
    return (len(DAYS) - 1 if now.date() in holidays else now.weekday(), now.hour) in hours


def engines(deployments: list[dict[str, Any]]) -> dict[str, set[str]]:
    """The engines of each model, with the names that they have in the metrics."""
    found: dict[str, set[str]] = {}
    for item in deployments:
        address = urlsplit(item["litellm_params"].get("api_base") or "").netloc
        name = item["model_info"].get("node") or address
        found.setdefault(item["model_name"], set()).add(name)
    return found


def busy(models: dict[str, set[str]], queues: dict[str, float]) -> set[str]:
    return {model for model, names in models.items() if all(queues.get(name) for name in names)}


def ordered(deployments: list[dict[str, Any]]) -> set[str]:
    """The models whose engines all attend the interactive requests before the ones of batches."""
    found = {item["model_name"] for item in deployments}
    for item in deployments:
        parameters = item["litellm_params"]
        provider = parameters.get("custom_llm_provider") or parameters["model"].partition("/")[0]
        if provider != "hosted_vllm":
            found.discard(item["model_name"])
    return found


def most(deployments: list[dict[str, Any]]) -> dict[str, int]:
    """The requests at the same time that each model allows, if all its engines have a limit."""
    found: dict[str, list[int]] = {}
    for item in deployments:
        allowed = item["litellm_params"].get("max_parallel_requests") or 0
        found.setdefault(item["model_name"], []).append(allowed)
    return {model: sum(each) for model, each in found.items() if all(each)}
