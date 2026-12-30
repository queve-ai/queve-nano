"""Options of the nodes."""

import os
from dataclasses import dataclass, field

from nano import settings
from nano.settings import with_profile


@dataclass(frozen=True)
class Settings(settings.Settings):
    # In the tests, the managed nodes cannot reach the loopback of the machine.
    nodes_url: str = field(
        default_factory=lambda: os.environ.get("NODES_URL") or os.environ["BASE_URL"]
    )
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
    # The recipes of this site are known. The others too, after a warning.
    recipes: str = field(
        default_factory=lambda: (
            (os.environ.get("RECIPES_URL") or "https://queve-ai.github.io/engines-models").rstrip(
                "/"
            )
            + "/"
        )
    )
    guard_image: str = field(default_factory=lambda: os.environ.get("GUARD_IMAGE", ""))
    agent_image: str = field(default_factory=lambda: os.environ.get("AGENT_IMAGE", ""))
