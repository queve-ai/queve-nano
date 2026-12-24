"""Options of the services, from the environment. The Compose files have the defaults."""

import os
from dataclasses import dataclass, field


def number(name: str, default: int) -> int:
    return int(os.environ.get(name) or default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ["DATABASE_URL"])
    gateway_url: str = field(
        default_factory=lambda: os.environ.get("GATEWAY_URL", "http://litellm:4000")
    )
    encryption_key: str = field(default_factory=lambda: os.environ["NANO_ENCRYPTION_KEY"])
    batch_token: str = field(default_factory=lambda: os.environ["NANO_BATCH_TOKEN"])
    parallel: int = field(default_factory=lambda: number("BATCH_PARALLEL", 4))
    max_requests: int = field(default_factory=lambda: number("BATCH_MAX_REQUESTS", 50_000))
    max_bytes: int = field(default_factory=lambda: number("BATCH_MAX_MEGABYTES", 100) * 1_000_000)
    retention_days: int = field(default_factory=lambda: number("BATCH_RETENTION_DAYS", 7))
    # How long a batch waits when its budget is exhausted, before trying again.
    budget_wait: int = field(default_factory=lambda: number("BATCH_BUDGET_WAIT", 300))
