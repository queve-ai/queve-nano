"""An expert inside another web (docs/design/documents.md, 7): its own page with `frame` (pages.embed), only for an
expert whose public documents the administration approved, with the webs that may frame it (Content-Security-Policy:
frame-ancestors) and, embedded with an account, «Sign in with your account»: the page gives its component `login`, which
opens a window of queve (/frame-login, of the portal) that hands the frame a grant, and the frame asks its tokens of
context with it (@queve/ui-kit/own-page). The frame never has a session: it lives in another web."""

from __future__ import annotations

from .models import Collection


def can_embed_with_account(collection: Collection) -> bool:
    return collection.embed_members and not collection.is_personal and collection.public_approved


def embeddable(slug: str) -> Collection | None:
    """An expert that its webs can embed: with what is public approved, or embeddable with an account
    (docs/design/documents.md, 7.3); None otherwise."""
    from .access import Identity, can_use

    collection = Collection.objects.filter(slug=slug, public_approved=True).first()
    if collection is None or not collection.is_available or not collection.origins():
        return None
    if not (can_use(Identity(), collection) or can_embed_with_account(collection)):
        return None
    return collection


def frame_ancestors(collection: Collection) -> str:
    """The webs that can frame the expert, and queve itself (the preview of the management)."""
    return "frame-ancestors 'self' " + " ".join(collection.origins())
