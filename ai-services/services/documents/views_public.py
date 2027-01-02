"""The widget of an expert for external webs (docs/design/documents.md, 7): a script that puts an iframe of its embedded
page (pages.embedded), only for the experts that their webs may embed (embed.py)."""

from __future__ import annotations

import json

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from . import embed
from .texts import t


@require_GET
def widget_js(request, slug: str, **_):
    collection = embed.embeddable(slug)
    if collection is None:
        raise Http404
    # Published with the identifiers, which never change (docs/design/addresses.md).
    src = f"{getattr(settings, 'PUBLIC_URL', '')}/p/{collection.project_id}/experts/{collection.slug}/embed"
    script = render(request, "documents/widget.js", {"src": json.dumps(src), "ask": json.dumps(t("Ask the expert")),
                                                      "title": json.dumps(t("Chat of {0}", collection.name))},
                    content_type="application/javascript; charset=utf-8")
    script["Cache-Control"] = "public, max-age=300"
    return script
