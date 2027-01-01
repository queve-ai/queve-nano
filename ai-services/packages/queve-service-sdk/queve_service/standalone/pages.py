"""The pages of a service alone (scripts/service-dev.sh run, test and shots; docs/service-development-guide.md, 7.1),
without queve: what the shell of queve and the portal give them in queve. A page of the service ([[page]] with a script
of its static files) is its element in a plain page, with STANDALONE_TOKEN as its token of context, or inside the real
shell of queve with STANDALONE_SHELL (shell_double.py); and its static files, those of its build (STANDALONE_STATIC) and
those of its folder. What the page asks of queve, the double of the SDK answers it (queve_service.double), with the
project of STANDALONE_PROJECT and the person of STANDALONE_PERSON. Never for a deployment with people."""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.http import Http404, HttpResponse
from django.urls import path
from django.utils.html import escape
from django.views.static import serve
from queve_common.texts import Texts, language

from queve_service.capabilities import said

t = Texts(Path(__file__).resolve().parents[1])

# The name of the project of the service alone (that of the double: queve_service.double).
NAME = "Standalone project"


# -- The pages of the services alone ------------------------------------------------------------------------------

PAGE = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><title>{title} · {alone}</title></head>
<body><main id="page"></main>
<script type="module">
import {script};
const element = document.createElement({element});
for (const [name, value] of Object.entries({attributes})) element.setAttribute(name, value);
const token = {token};
element.context = {{project: {project}, theme: "light", language: "{lang}", apiBase: "/api/queve/v1",
                    getToken: async () => token, navigate: (url) => window.location.assign(url)}};
document.getElementById("page").replaceChildren(element);
</script></body></html>
"""


def _js(value) -> str:
    """A value of Python as JavaScript inside a <script>."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _page(request, spec, slug, **params):
    """The element of a page of the service (as the shell of queve mounts it, with the parameters of its address as
    attributes) in a plain page, with the token of the standalone mode as its token of context."""
    if slug != settings.STANDALONE_PROJECT:
        raise Http404
    from . import shell_double

    if shell_double.folder() is not None:
        return shell_double.page(request, spec, slug)        # the real shell around it, with example data
    return HttpResponse(PAGE.format(
        lang=language(), alone=escape(t("queve (standalone service)")), title=escape(said(spec.app, spec.title)),
        script=_js(f"/static/{spec.script}"), element=_js(spec.element),
        attributes=_js({**dict(spec.attributes), **params}), token=_js(settings.STANDALONE_TOKEN),
        project=_js({"id": slug, "address": slug, "name": t(NAME)})))


def _static(request, name: str, app: str):
    """A file among the static files of a service: those of the build of its page (STANDALONE_STATIC: static/<app>/
    there), and those of its folder (static/<app>/), as the portal joins them in its image."""
    if settings.STANDALONE_STATIC:
        built = Path(settings.STANDALONE_STATIC)
        asked = (built / app / name).resolve()
        if asked.is_relative_to((built / app).resolve()) and asked.is_file():
            return serve(request, f"{app}/{name}", document_root=str(built))
    return serve(request, f"{app}/{name}", document_root=str(Path(apps.get_app_config(app).path) / "static"))


@dataclass(frozen=True)
class Page:
    """A [[page]] of the manifest of a service with a script of its static files (in queve, config/manifests.py)."""

    app: str
    path: str
    element: str
    script: str
    title: str = ""
    name: str = ""
    attributes: dict = field(default_factory=dict, hash=False)
    # Of the shell around it (shell_double.py): the tab of the project, "bar" for the whole window, and its help.
    tab: str = ""
    frame: str = ""
    help: str = ""


def pages(app: str) -> list[Page]:
    """The pages of a service with a script, from its manifest (queve-service.toml, in its folder): those with `entry`
    are of the construction of the shell of queve, not of the service alone; and those of the administration
    (scope = "admin"), of the administration of queve."""
    manifest = Path(apps.get_app_config(app).path) / "queve-service.toml"
    if not manifest.exists():
        return []
    found = tomllib.loads(manifest.read_text(encoding="utf-8")).get("page", [])
    return [Page(app, p["path"], p["element"], p["script"], p.get("title", ""), p.get("name", ""),
                 dict(p.get("attributes", {})), p.get("tab", ""), p.get("frame", ""), p.get("help", ""))
            for p in found if p.get("script") and p.get("scope", "project") == "project"]


def urlpatterns() -> list:
    """The pages of the services that run alone, and their static files: what the shell of queve and the portal give
    them in queve (docs/service-development-guide.md, 3)."""
    routes = []
    found = [spec for app in settings.HOSTED_SERVICES for spec in pages(app)]
    # Registered in a queve (linked.py), its pages are of the shell of that queve, and only their files are asked here.
    for spec in () if settings.STANDALONE_LINKED else found:
        address = "/".join(f"<str:{part[1:-1]}>" if part.startswith("{") else part
                           for part in spec.path.strip("/").split("/")) + ("/" if spec.path.endswith("/") else "")
        routes.append(path(f"p/<str:slug>/{address}", _page, {"spec": spec}, name=spec.name or None))
    for app in sorted({spec.app for spec in found}):
        routes.append(path(f"static/{app}/<path:name>", _static, {"app": app}))
    if settings.STANDALONE_LINKED:
        return routes
    from . import shell_double

    return routes + shell_double.urlpatterns(found)      # with STANDALONE_SHELL, the shell around them
