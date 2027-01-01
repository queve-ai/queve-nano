"""The visual double of the shell of queve (docs/service-development-guide.md, 7.1; docs/design/software-architecture.md,
2.9): the real shell (frontend/src/shell and the style of queve), built as static files that go with this SDK
and its version, around the page of a service alone, with what it asks of the API answered with fixed example data.
So a service alone looks as it will in queve, and its screenshots come out the same on every run
(scripts/service-dev.sh shots).

With STANDALONE_SHELL, the folder of the build (scripts/service-dev.sh builds it in ~/.cache/queve/service-dev/, never
in the repository), the standalone mode serves at the address of each [[page]] the page of the shell instead of the plain
page (standalone.py), and:

    /static/assistant/…, /static/portal.css, /static/page-bar.css, /site/…, /branding/…   the static files of the build
    GET  /api/queve/v1/shell                     the pages of the service, as queve gives them (web/shell.py)
    GET  /api/queve/v1/me/frame                  the header of the person (web/frame.py), fixed
    GET  /api/queve/v1/projects/{project}/head   the header of the project and its tabs (projects/api/member.py), fixed
    POST /api/queve/v1/me/context-token          the token of the standalone mode (STANDALONE_TOKEN)

The person of the screenshot, by the cookie queve_double_person: «owner» (by default) or «member», who sees fewer tabs
(PERSONS). Only the frame changes with it: the API of the service still answers as to the owner of the project alone.
The shape of these answers, against that of the real ones: portal/tests/test_shell_double.py."""

from __future__ import annotations

import functools
import json
import zlib
from importlib import metadata
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import Http404, HttpResponse, JsonResponse
from django.urls import path
from django.utils.html import escape
from django.views.decorators.csrf import csrf_exempt
from django.views.static import serve

from queve_common.texts import Texts, language

from queve_service.capabilities import said

t = Texts(Path(__file__).resolve().parents[1])


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


API = "api/queve/v1/"
COOKIE = "queve_double_person"
# The service as queve names it without the image of an institution (env/common.env).
SERVICE = {"name": later("AI service"), "tagline": later("Artificial intelligence with open models"), "release": None}
# The project of the screenshots: that of the demo of the guides (scripts/media/scenes.py), with the address of the
# project of the standalone mode, which its API takes.
PROJECT = {"name": later("Computer Networks: practicals"), "summary": later("Laboratory practicals with AI assistants."),
           "status": "active", "status_label": later("Active")}
# The colors of the projects (portal/web/templatetags/portal.py, project_color).
COLORS = ("#2563eb", "#c026d3", "#0d9488", "#ea580c", "#7c3aed", "#16a34a", "#db2777", "#0284c7", "#ca8a04", "#4f46e5")
# The tabs of a project, with their icons (portal/projects/pages.py, tabs; portal/templates/_icon_name.html).
TABS = {"services": (later("AI services"), "", "chat"), "usage": (later("Usage"), "usage", "uso"), "api": ("API", "api", "api"),
        "members": (later("Members"), "members/", "miembros"), "manage": (later("Management"), "manage/", "gestion"),
        "about": (later("About the project"), "about", "info")}
# The people of the demo of the guides (scripts/media/demo-users.sh): their name, their role and the tabs they see.
PERSONS = {
    "owner": {"name": "Ada Martin", "initials": "AM", "role": later("Owner"),
              "tabs": ("services", "usage", "api", "members", "manage", "about")},
    "member": {"name": "Pablo Sanz", "initials": "PS", "role": later("Member"), "tabs": ("services", "usage", "api", "about")},
}
# The menu of the header of a person without the administration, in a queve without other services (web/frame.py).
MENU = (("/", later("Projects"), "proyecto"), ("/usage", later("Usage"), "uso"), ("/calendar", later("Calendar"), "calendario"),
        ("/help/", later("Docs"), "docs"))

PAGE = """<!doctype html>
<html lang="{lang}">
<head>
  <title>{title} · {service}</title>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="/branding/icon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/site/site.css">
  <link rel="stylesheet" href="/static/portal.css">
  <script src="/site/theme.js"></script>
  <link rel="stylesheet" href="/static/page-bar.css">
  <script type="module" src="{script}"></script>
</head>
<body>
<div id="queve-app" data-csrf="standalone" data-service="{service}" data-time-zone="{time_zone}" data-staff=""
     data-email-domains=""></div>
</body>
</html>
"""


def folder() -> Path | None:
    """The folder of the build of the shell, or None without the double."""
    given = getattr(settings, "STANDALONE_SHELL", "")
    return Path(given) if given else None


@functools.cache
def build(where: str) -> dict:
    """What the build says of itself (shell.json): the version of the SDK it goes with and the script of the shell. A
    build of another version of the SDK is refused: the shell and the SDK change together."""
    try:
        found = json.loads((Path(where) / "shell.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ImproperlyConfigured(f"STANDALONE_SHELL={where}: no build of the shell there ({e})") from e
    mine = metadata.version("queve-service-sdk")
    if found.get("sdk") != mine:
        raise ImproperlyConfigured(f"STANDALONE_SHELL={where}: a build for the SDK {found.get('sdk')}, and this is "
                                   f"{mine}: build it again (scripts/service-dev.sh run)")
    return found


def person(request) -> dict:
    return PERSONS.get(request.COOKIES.get(COOKIE, ""), PERSONS["owner"])


def page(request, spec, slug: str) -> HttpResponse:
    """The page of the shell at the address of a [[page]] of the service (web/templates/web/shell.html)."""
    return HttpResponse(PAGE.format(lang=language(), title=escape(said(spec.app, spec.title)), service=escape(t(SERVICE["name"])),
                                    script=escape(build(str(folder()))["script"]), time_zone=escape(settings.TIME_ZONE)))


def pattern(spec) -> str:
    """The address of a page under its project, as the shell writes it (web/shell.py, pattern)."""
    return "/p/:project/" + "/".join(f":{part[1:-1]}" if part.startswith("{") else part
                                     for part in spec.path.strip("/").split("/")) + ("/" if spec.path.endswith("/") else "")


def shell_view(request, pages):
    return JsonResponse({"pages": [
        {"service": spec.app, "path": pattern(spec), "title": said(spec.app, spec.title), "element": spec.element,
         "script": f"/static/{spec.script}", "styles": [], **({"tab": spec.tab} if spec.tab else {}),
         **({"attributes": dict(spec.attributes)} if spec.attributes else {}),
         **({"frame": spec.frame} if spec.frame else {}), **({"help": spec.help} if spec.help else {})}
        for spec in pages], "notices": [], "browser_errors": None, "report_url": None})


def frame(request) -> dict:
    who = person(request)
    return {"service": {**SERVICE, "name": t(SERVICE["name"]), "tagline": t(SERVICE["tagline"])},
            "person": {"name": who["name"], "initials": who["initials"], "staff": False, "reader": False,
                       "logout": "/"},
            "menu": [{"url": url, "label": t(label), "icon": icon, "badge": 0, "badge_label": ""}
                     for url, label, icon in MENU],
            "notices": [], "messages": []}


def frame_view(request):
    return JsonResponse(frame(request))


def head(request, ref: str) -> dict:
    who = person(request)
    slug = settings.STANDALONE_PROJECT
    return {"project": {"id": slug, **PROJECT, **{k: t(PROJECT[k]) for k in ("name", "summary", "status_label")}, "address": None, "color": COLORS[zlib.crc32(slug.encode()) % len(COLORS)]},
            "role": t(who["role"]),
            "tabs": [{"id": tab, "label": t(TABS[tab][0]), "url": f"/p/{slug}/{TABS[tab][1]}", "badge": 0,
                      "badge_label": "", "icon": TABS[tab][2]} for tab in who["tabs"]]}


def head_view(request, ref: str):
    if ref != settings.STANDALONE_PROJECT:
        return JsonResponse({"error": {"message": t("That project does not exist."), "code": "not_found"}}, status=404)
    return JsonResponse(head(request, ref))


@csrf_exempt
def context_token_view(request):
    if request.method != "POST":
        return JsonResponse({"error": {"message": t("Only POST."), "code": "method_not_allowed"}}, status=405)
    # The token of the standalone mode does not expire: a fixed hour of expiry, as the answer of queve says it.
    return JsonResponse({"token": settings.STANDALONE_TOKEN, "token_type": "Bearer", "expires_in": 3600,
                         "expires_at": "2099-01-01T00:00:00Z"})


def _static(request, name: str, under: str):
    where = (folder() / under).resolve()
    asked = (where / name).resolve()
    if not asked.is_relative_to(where) or not asked.is_file():
        raise Http404
    return serve(request, name, document_root=where)


def urlpatterns(pages) -> list:
    """The routes of the double, with the pages of the service (standalone.Page), or none without STANDALONE_SHELL."""
    if folder() is None:
        return []
    build(str(folder()))
    return [
        path(API + "shell", shell_view, {"pages": pages}),
        path(API + "me/frame", frame_view),
        path(API + "me/context-token", context_token_view),
        path(API + "projects/<str:ref>/head", head_view),
        path("static/assistant/<path:name>", _static, {"under": "static/assistant"}),
        path("static/<str:name>", _static, {"under": "static"}),
        path("site/<path:name>", _static, {"under": "site"}),
        path("branding/<path:name>", _static, {"under": "branding"}),
    ]
