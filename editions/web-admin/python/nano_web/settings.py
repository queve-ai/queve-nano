"""Options of the pages and the people."""

import json
import os
from dataclasses import dataclass, field

from nano import settings
from nano.settings import number


def services() -> dict[str, str]:
    """The ones of this platform that are installed, which each module adds, and their address."""
    written = [text for name, text in os.environ.items() if name.startswith("PLATFORM_SERVICE_")]
    return {service["name"]: service["url"] for service in map(json.loads, written)}


@dataclass(frozen=True)
class Settings(settings.Settings):
    identity_url: str = field(
        default_factory=lambda: os.environ.get("IDENTITY_URL", "http://keycloak:8080/auth")
    )
    batches_url: str = "http://batches:8000"
    identity_secret: str = field(default_factory=lambda: os.environ["NANO_CLIENT_SECRET"])
    # Where people open the platform, without a slash at the end.
    base_url: str = field(default_factory=lambda: os.environ["BASE_URL"])
    personal_budget: float = field(
        default_factory=lambda: float(os.environ.get("PERSONAL_BUDGET") or 5)
    )
    personal_period: str = field(
        default_factory=lambda: os.environ.get("PERSONAL_BUDGET_PERIOD") or "7d"
    )
    # The module of the chat adds it. Empty: nobody has a key for it.
    chat_secret: str = field(default_factory=lambda: os.environ.get("CHAT_PERSON_SECRET", ""))
    # They are not registered as the other applications, and nobody is asked if they accept them.
    services: dict[str, str] = field(default_factory=services)
    # Empty: all of them.
    email_domains: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            os.environ.get("ALLOWED_EMAIL_DOMAINS", "").lower().replace(",", " ").split()
        )
    )
    people_seconds: int = field(default_factory=lambda: number("PEOPLE_CHECK_SECONDS", 300))

    @property
    def issuer(self) -> str:
        """Keycloak, as browsers see it."""
        return f"{self.base_url}/auth/realms/nano"
