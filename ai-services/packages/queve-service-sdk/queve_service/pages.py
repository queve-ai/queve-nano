"""The own pages of a service of the SDK (capability own-pages@1; docs/service-development-guide.md, 13.9): the pages
that are not of the shell of queve (a [[page]] of its manifest), such as the page of a collection at its own address or
the frame of an expert inside another web. **The same page for everybody:** the session of the web never reaches a
service (the proxy takes the cookies out of its routes, and here too), so the page says nothing of who looks at it and
asks queve nothing; its script mounts the component of the service with its context, and the component asks the API
for the rest with the token of context of the person.

    @service.page()                                     # its address names the project: `project` ("ref" by default)
    def collection_page(request, ref, id):
        return pages.Page(element="queve-expert", script="documents/app.js", title="Experto",
                          attributes={"collection": id}, fallback=public_text)

**What the page carries** (`render`): the element of the component and its attributes, the project of its address, the
script that defines the element and mounts it (`startOwnPage` of @queve/ui-kit/own-page) and, for whoever reads it
without JavaScript (the search engines), `fallback`: HTML that the service writes the same for everybody (what is
public), which the component replaces. **How the component gets its token of context** (the script, in the browser):
in queve, with the session of the portal (POST /api/queve/v1/me/context-token, the CSRF token of its cookie); nobody
(401), without it. **Inside another web** (`frame=True`), the frame has no session: the person enters in a window of
queve (/frame-login, of the portal), which hands the frame a grant that it exchanges for its tokens of context
(POST me/context-token with `grant`) while it lasts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import wraps

from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.utils.html import escape
from django.views.decorators.csrf import csrf_exempt
from queve_common.texts import language

CAPABILITY = "own-pages@1"
# The node where the script mounts the component (frontend/ui-kit/src/ownPage.ts, NODE).
NODE = "queve-own-page"
API = "/api/queve/v1"


@dataclass
class Page:
    """What an own page shows: its component and its attributes, the script that defines it (a static file of the
    service, or an address), its title and what it carries for whoever reads it without JavaScript; `frame`, inside
    another web; `styles`, its sheets; `headers`, those of its answer (the Content-Security-Policy of a frame)."""

    element: str
    script: str
    title: str
    attributes: dict = field(default_factory=dict)
    fallback: str = ""
    frame: bool = False
    styles: tuple[str, ...] = ()
    headers: dict = field(default_factory=dict)
    status: int = 200
    language: str = field(default_factory=language)


def _static(path: str) -> str:
    if path.startswith(("/", "https://", "http://")):
        return path
    from django.templatetags.static import static

    return static(path)


# What the platform has of the optional parts of the contract (capabilities.PLATFORM), for the pages of the services: None in queve,
# which has them all.
_platform: list[str] | None = None


def on_a_platform_with(capabilities) -> None:
    global _platform
    _platform = sorted(capabilities)


def render(page: Page, project: str, service: str) -> HttpResponse:
    """The HTML of the page, the same for everybody: nothing of who looks at it."""
    from django.conf import settings

    data = {"element": page.element, "project": project, "service": service, "api": API,
            "csrf-cookie": getattr(settings, "CSRF_COOKIE_NAME", "csrftoken"), "attributes": json.dumps(page.attributes)}
    if page.frame:
        data["frame"] = "1"
    # Where the tokens of context are of one service each (platform-adapter/container/); those of queve are of the project.
    if getattr(settings, "CONTEXT_TOKEN_OF_SERVICE", False):
        data["token-service"] = service
    if _platform is not None:
        data["capabilities"] = json.dumps(_platform)
    node = " ".join(f'data-{name}="{escape(value)}"' for name, value in data.items())
    styles = "".join(f'<link rel="stylesheet" href="{escape(_static(s))}">' for s in page.styles)
    html = (f'<!DOCTYPE html>\n<html lang="{escape(page.language)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(page.title)}</title>{styles}'
            f'<script type="module" src="{escape(_static(page.script))}"></script></head>'
            f'<body><div id="{NODE}" {node}>{page.fallback}</div></body></html>\n')
    response = HttpResponse(html, status=page.status, content_type="text/html; charset=utf-8")
    # The same for everybody, and asked again each time (what is public may change): never a cookie.
    response["Cache-Control"] = "no-cache"
    for name, value in page.headers.items():
        response[name] = value
    return response


def page(service: str, manifest, *, project: str = "ref"):
    """An own page of the service (the module docstring): the view returns a Page (or its own answer, such as a 404)
    and gets the request without its session; its address names the project by its parameter `project`. `manifest`,
    a function that gives the manifest of the service (Service.manifest)."""
    def wrap(view):
        @csrf_exempt
        @wraps(view)
        def inner(request, *args, **kwargs):
            from .capabilities import Capabilities
            from .web import without_session

            if not Capabilities(manifest()).has(CAPABILITY):
                raise ImproperlyConfigured(f"{service}: an own page needs the capability {CAPABILITY} in its manifest "
                                           f'(capabilities = ["{CAPABILITY}"])')
            without_session(request)
            if request.method not in ("GET", "HEAD"):
                response = HttpResponse(status=405)
                response["Allow"] = "GET, HEAD"
                return response
            found = view(request, *args, **kwargs)
            if not isinstance(found, Page):
                return found
            return render(found, str(kwargs.get(project, "")), service)
        return inner
    return wrap

