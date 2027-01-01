"""The script and the styles of the app of the collections in their own pages (pages.py): the entry src/main.tsx of the
build of frontend/ (`vite build`), which the portal serves among the static files of the service, under "documents/".
Its manifest says which files the entry loads, with the names that Vite gives them (they carry their hash): the chunks
that the entry loads later import it by its own name, and two names (that of the manifest of Django) would be two copies
of React. The other module of the build, page.js, is the `script` of the [[page]] of the manifest of the service."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings

ENTRY = "src/main.tsx"
FOLDER = "documents/"
# Without a build (the tests), the name that it would have.
FALLBACK = FOLDER + "app.js"


@lru_cache(maxsize=4)
def _read(path: str, mtime: float) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _roots() -> list[Path]:
    """Where the build may be: outside the repository, that of a portal run from the tree (SERVICE_PAGES_DIST) or that
    of the service alone (STANDALONE_STATIC), and in the image, with the folder of the service (portal/Dockerfile)."""
    given = [getattr(settings, name, "") for name in ("SERVICE_PAGES_DIST", "STANDALONE_STATIC")]
    return [*(Path(root) for root in given if root), Path(__file__).resolve().parent / "static"]


def _manifest() -> dict:
    """Read again when the build changes (in portal-dev, `vite build --watch` rewrites it while the portal runs)."""
    for root in _roots():
        path = root / FOLDER / "manifest.json"
        try:
            return _read(str(path), path.stat().st_mtime)
        except OSError:
            continue
    return {}


def entry(name: str = ENTRY) -> tuple[str, tuple[str, ...]]:
    """(the script, its styles) of an entry of the build, as addresses."""
    found = _manifest().get(name)
    if not found:
        return settings.STATIC_URL + FALLBACK, ()
    base = settings.STATIC_URL + FOLDER
    return base + found["file"], tuple(base + css for css in found.get("css", []))
