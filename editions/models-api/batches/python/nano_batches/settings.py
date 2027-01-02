"""Options of the batches."""

import os
from dataclasses import dataclass, field

from nano import settings
from nano.settings import number


@dataclass(frozen=True)
class Settings(settings.Settings):
    service_token: str = field(default_factory=lambda: os.environ["NANO_SERVICE_TOKEN"])
    batch_token: str = field(default_factory=lambda: os.environ["NANO_BATCH_TOKEN"])
    batch_pause_hours: str = field(default_factory=lambda: os.environ.get("BATCH_PAUSE_HOURS", ""))
    metrics_url: str = "http://prometheus:9090"
    max_requests: int = field(default_factory=lambda: number("BATCH_MAX_REQUESTS", 50_000))
    max_bytes: int = field(default_factory=lambda: number("BATCH_MAX_MEGABYTES", 100) * 1_000_000)
    retention_days: int = field(default_factory=lambda: number("BATCH_RETENTION_DAYS", 7))
    # How long a batch waits when its budget is exhausted, before trying again.
    budget_wait: int = field(default_factory=lambda: number("BATCH_BUDGET_WAIT", 300))
