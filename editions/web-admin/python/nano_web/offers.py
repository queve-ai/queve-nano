"""What of the AI services the consumers of a project can use.

Their owners choose it. The experts and the notebooks that somebody of the project has shared are
always for them, because whoever shared them has already decided it.
"""

from collections.abc import Iterable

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


def chosen(names: Iterable[str]) -> tuple[str, ...]:
    """Without the ones that do not exist, and always in the same order."""
    given = set(names)
    return tuple(name for name in OFFERS if name in given)


def allowed(names: Iterable[str]) -> list[str]:
    """What a consumer can use, by the names of the services."""
    return [*ALWAYS, *(service for name in chosen(names) for service in OFFERS[name])]
