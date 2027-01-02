"""The minimal shell of the SDK (docs/design/software-architecture.md, 2.5), for now a page of tests: /sdk/shell/ loads
the components of the collections (frontend/src/app/elements.tsx) and the shell of @queve/ui-kit
(frontend/ui-kit/src/shell.ts), which gets the token of context of the person with the OAuth of queve (identity/oauth.py,
the client "queve-shell", CLIENT) and mounts a component with it, outside the pages of queve. Only where the tools of the tests are (ALLOW_TEST_TOOLS); elsewhere, 404."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from . import assets
from .texts import language, t

CLIENT = "queve-shell"
PATH = "/sdk/shell/"


@require_GET
def shell(request):
    if not getattr(settings, "ALLOW_TEST_TOOLS", False):
        raise Http404
    script, styles = assets.entry()
    context = {"client": CLIENT, "authorize": "/oauth/authorize", "token": "/oauth/token", "script": script,
               "styles": styles, "service_name": getattr(settings, "SERVICE_DISPLAY_NAME", "queve"),
               "language": language(), "shell": t("Minimal shell"), "loading": t("Loading…")}
    return render(request, "documents/shell.html", context)
