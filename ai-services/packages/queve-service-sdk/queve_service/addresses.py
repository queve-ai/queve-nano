"""The addresses of the projects in the routes of a service (docs/design/addresses.md): <project:…>, the identifier of a
project or one of its names, and <id:…>, an identifier (of a project, or of what shares their space: an expert). The
view receives the identifier; reverse() writes the main form of the project (its address: its name, if it has one).

    service.converters()      registers them for the routes of the service (its urls.py, before its patterns)

In the portal, the Governance registers its own first (portal/projects/addresses.py, with its database), and these are
not registered; in the services host and in a service alone, these, which ask the public API as the process of the
service (GET /projects/{project}: what its credential reads; the double, alone). Registered once: the first to be
registered keeps them."""

from __future__ import annotations

import re
import threading
import time

from django.urls.converters import get_converters, register_converter

ID_PATTERN = "[0-9][0-9a-hjkmnp-tv-z]{9}"
# A name: a letter first; lower case letters, digits and hyphens; 3 to 50 characters.
NAME_PATTERN = "[a-z][a-z0-9-]{1,48}[a-z0-9]"
ID_RE = re.compile(rf"^{ID_PATTERN}$")

# What queve said of each reference, for a while (a page reverses many addresses of the same project).
TTL = 30
_known: dict[str, tuple[float, str | None, str | None]] = {}
_lock = threading.Lock()
# The service whose process asks queve (the first that registers them).
_service = ""


def _find(ref: str) -> tuple[str | None, str | None]:
    """(its identifier, its main form) of the project of `ref`, or (None, None)."""
    with _lock:
        found = _known.get(ref)
    if found is None or found[0] < time.monotonic():
        from . import web
        from .errors import QueveError

        try:
            project = web.connection(_service).api().project(ref)
        except QueveError:
            project = None
        slug = project.id if project else None
        found = (time.monotonic() + TTL, slug, project.ref if project else None)
        with _lock:
            _known[ref] = found
    return found[1], found[2]


def forget() -> None:
    with _lock:
        _known.clear()


class ProjectConverter:
    regex = f"(?:{ID_PATTERN}|{NAME_PATTERN})"

    def to_python(self, value: str) -> str:
        if ID_RE.match(value):
            return value
        slug, _ = _find(value)
        if slug is None:
            raise ValueError(value)     # no route matches: 404
        return slug

    def to_url(self, value) -> str:
        if not isinstance(value, str):
            return getattr(value, "address", "") or value.id
        _, principal = _find(value)
        return principal or value


class IdConverter:
    regex = ID_PATTERN

    def to_python(self, value: str) -> str:
        return value

    def to_url(self, value) -> str:
        return value if isinstance(value, str) else value.id


def register(service: str) -> None:
    """These converters for the routes of `service`, unless the process has its own (the portal)."""
    global _service
    known = get_converters()
    if "project" not in known:
        _service = service
        register_converter(ProjectConverter, "project")
    if "id" not in known:
        register_converter(IdConverter, "id")
