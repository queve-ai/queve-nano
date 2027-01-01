"""The own pages of the collections (capability own-pages@1; docs/design/documents.md, 3.4): at every address of an
expert, a notebook or «My documents», under its project, the service serves the same page for everybody, without the
session (queve_service.pages): the component of its kind (<queve-expert>, <queve-notebook>, <queve-my-documents>,
frontend/src/app/elements.tsx), which asks the API for its bootstrap with the token of context of the person
(GET collections/{c}/app; without a collection, GET projects/{p}/app: a new expert, «My documents») and paints what
that person may do. So the page says nothing of who looks at it: its title and what it carries for whoever reads it
without JavaScript (the search engines) are those of what is public, or none. The files go by the API, with links
signed for the person (the original, the PDF, the images of a text).

An expert inside another web (embed) is its own page with `frame`, only inside the webs that it authorises
(Content-Security-Policy: frame-ancestors; embed.py)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404
from django.utils.html import escape
from queve_service import pages

from . import assets, embed, textproc
from .access import Identity, can_use
from .models import Collection, Document
from .texts import later, t

TAGS = {Collection.Kind.EXPERT: "queve-expert", Collection.Kind.NOTEBOOK: "queve-notebook",
        Collection.Kind.MY_DOCUMENTS: "queve-my-documents", Collection.Kind.TEAM_DOCUMENTS: "queve-my-documents"}
NAMES = {Collection.Kind.EXPERT: later("Expert"), Collection.Kind.NOTEBOOK: later("Notebook"),
         Collection.Kind.MY_DOCUMENTS: later("My documents"), Collection.Kind.TEAM_DOCUMENTS: later("Documents of the team")}


def page(kind: str, title: str, attributes: dict, *, fallback: str = "", frame: bool = False,
         headers: dict | None = None) -> pages.Page:
    script, styles = assets.entry()
    # The colour of action of the institution, after the app (config/branding/colors.css).
    name = getattr(settings, "SERVICE_DISPLAY_NAME", "queve")      # that of queve, installed; alone, «queve»
    return pages.Page(element=TAGS[kind], script=script, styles=(*styles, "/branding/colors.css"),
                      title=f"{title} · {name}", attributes=attributes, fallback=fallback,
                      frame=frame, headers=headers or {})


def _public(collection: Collection) -> bool:
    """Whether anybody uses it: only then the page says its name."""
    return can_use(Identity(), collection)


def _collection(slug: str, kind: str) -> Collection:
    collection = Collection.objects.filter(slug=slug, kind=kind).first()
    if collection is None:
        raise Http404
    return collection


def collection(request, slug: str, kind: str, **_):
    """The collection, its management and its documents in it: the app reads its path."""
    found = _collection(slug, kind)
    title = found.name if _public(found) else t(NAMES[kind])
    return page(kind, title, {"collection": found.slug})


def document(request, slug: str, doc: str, kind: str, **_):
    """A document of the collection: a public one carries its text, for the search engines and without JavaScript."""
    found = _collection(slug, kind)
    item = Document.objects.select_related("current_version").filter(collection=found, slug=doc).first()
    if item is None or item.current_version is None:
        return page(kind, t(NAMES[kind]), {"collection": found.slug})
    if not (_public(found) and item.is_public):
        return page(kind, t(NAMES[kind]), {"collection": found.slug})
    api = f"/api/queve/v1/collections/{found.slug}/documents/{item.pk}/assets"
    from urllib.parse import quote

    text = textproc.render(item.current_version.text, asset_url=lambda src: f"{api}?name={quote(src, safe='/')}")
    return page(kind, item.title, {"collection": found.slug},
                fallback=f"<h1>{escape(item.title)}</h1><article>{text}</article>")


def mine(request, kind: str = Collection.Kind.MY_DOCUMENTS, **_):
    """«My documents» of the person in the project: its component asks for it (GET projects/{p}/app). Those of the team, in the
    same component: the page is the same for everybody, also for who will not see them."""
    return page(kind, t(NAMES[kind]), {})


def new_expert(request, **_):
    """A new expert: for who may create one in the project (GET projects/{p}/app?page=new)."""
    return page(Collection.Kind.EXPERT, t("New expert"), {"page": "new"})


def embedded(request, slug: str, **_):
    """The expert inside the webs that it authorises (docs/design/documents.md, 7)."""
    found = embed.embeddable(slug)
    if found is None:
        raise Http404
    return page(Collection.Kind.EXPERT, found.name, {"collection": found.slug, "embed": "1"}, frame=True,
                headers={"Content-Security-Policy": embed.frame_ancestors(found)})
