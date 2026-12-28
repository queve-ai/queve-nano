"""Options of the services, from the environment. The Compose files have the defaults."""

import os
from dataclasses import dataclass, field


def number(name: str, default: int) -> int:
    return int(os.environ.get(name) or default)


def with_profile(profile: str, name: str) -> str:
    """Empty without that part of the platform."""
    chosen = profile in os.environ.get("PROFILES", "").split(",")
    return os.environ[name] if chosen else ""


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ["DATABASE_URL"])
    gateway_url: str = field(
        default_factory=lambda: os.environ.get("GATEWAY_URL", "http://litellm:4000")
    )
    gateway_workers: int = field(default_factory=lambda: number("GATEWAY_WORKERS", 1))
    gateway_key: str = field(default_factory=lambda: os.environ["LITELLM_MASTER_KEY"])
    encryption_key: str = field(default_factory=lambda: os.environ["NANO_ENCRYPTION_KEY"])
    timezone: str = field(default_factory=lambda: os.environ.get("TIMEZONE") or "UTC")
    holidays: str = field(default_factory=lambda: os.environ.get("HOLIDAYS", ""))
