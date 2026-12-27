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
    identity_url: str = field(
        default_factory=lambda: os.environ.get("IDENTITY_URL", "http://keycloak:8080/auth")
    )
    identity_secret: str = field(default_factory=lambda: os.environ["NANO_CLIENT_SECRET"])
    # Where people open the platform, without a slash at the end.
    base_url: str = field(default_factory=lambda: os.environ["BASE_URL"])
    # In the tests, the managed nodes cannot reach the loopback of the machine.
    nodes_url: str = field(
        default_factory=lambda: os.environ.get("NODES_URL") or os.environ["BASE_URL"]
    )
    personal_budget: float = field(
        default_factory=lambda: float(os.environ.get("PERSONAL_BUDGET") or 5)
    )
    personal_period: str = field(
        default_factory=lambda: os.environ.get("PERSONAL_BUDGET_PERIOD") or "7d"
    )
    # Empty without the chat: then nobody has a key for it.
    chat_secret: str = field(default_factory=lambda: with_profile("chat", "CHAT_PERSON_SECRET"))
    # Empty: all of them.
    email_domains: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            os.environ.get("ALLOWED_EMAIL_DOMAINS", "").lower().replace(",", " ").split()
        )
    )
    people_seconds: int = field(default_factory=lambda: number("PEOPLE_CHECK_SECONDS", 300))
    encryption_key: str = field(default_factory=lambda: os.environ["NANO_ENCRYPTION_KEY"])
    batch_token: str = field(default_factory=lambda: os.environ["NANO_BATCH_TOKEN"])
    parallel: int = field(default_factory=lambda: number("BATCH_PARALLEL", 4))
    batch_pause_hours: str = field(default_factory=lambda: os.environ.get("BATCH_PAUSE_HOURS", ""))
    timezone: str = field(default_factory=lambda: os.environ.get("TIMEZONE") or "UTC")
    holidays: str = field(default_factory=lambda: os.environ.get("HOLIDAYS", ""))
    metrics_url: str = "http://prometheus:9090"
    max_requests: int = field(default_factory=lambda: number("BATCH_MAX_REQUESTS", 50_000))
    max_bytes: int = field(default_factory=lambda: number("BATCH_MAX_MEGABYTES", 100) * 1_000_000)
    retention_days: int = field(default_factory=lambda: number("BATCH_RETENTION_DAYS", 7))
    # The tunnel of the nodes: its service, its image, and where its files are written.
    tunnel_host: str = "tunnel"
    tunnel_image: str = field(default_factory=lambda: os.environ.get("TUNNEL_IMAGE", ""))
    tunnel_directory: str = "/tunnel"
    # Komodo, only if it manages nodes: its service, and the image of its agent.
    komodo_url: str = "http://komodo:9120"
    komodo_password: str = field(
        default_factory=lambda: with_profile("managed-nodes", "KOMODO_ADMIN_PASSWORD")
    )
    komodo_key: str = field(default_factory=lambda: os.environ.get("KOMODO_PRIVATE_KEY", ""))
    guard_image: str = field(default_factory=lambda: os.environ.get("GUARD_IMAGE", ""))
    agent_image: str = field(default_factory=lambda: os.environ.get("AGENT_IMAGE", ""))
    # How long a batch waits when its budget is exhausted, before trying again.
    budget_wait: int = field(default_factory=lambda: number("BATCH_BUDGET_WAIT", 300))

    @property
    def issuer(self) -> str:
        """Keycloak, as browsers see it."""
        return f"{self.base_url}/auth/realms/nano"
