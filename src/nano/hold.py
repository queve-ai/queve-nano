"""When the batches wait: at peak hours, and while the engines of their model have a queue."""

import re
from datetime import datetime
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
            message = f"BATCH_PAUSE_HOURS: {period!r} is not like 'mon-fri 9-20'"
            raise ValueError(message)
        days = range(DAYS.index(first), DAYS.index(last) + 1)
        if not days:
            message = f"BATCH_PAUSE_HOURS: in {period!r}, the week starts on Monday"
            raise ValueError(message)
        hours |= {(day, hour) for day in days for hour in range(start, end)}
    return hours


def paused(hours: Hours, now: datetime) -> bool:
    return (now.weekday(), now.hour) in hours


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
