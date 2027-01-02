"""Pages of the owners (docs/design/documents.md): new experts, the management of a collection and its documents, the
review of the conversion and the publication, which are the app on the public API; and the guide of the experts."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import redirect

from . import governance, storage
from .access import by_member
from .models import Collection
from .texts import t


def require_service(project, service: str = governance.EXPERTS) -> None:
    """New assistants and new documents: only in a project that offers the service of the
    assistants (projects/catalog.py), or the notebooks for those of a notebook. What is already
    published stays where it is."""
    reason = governance.refusal(project, service)
    if reason:
        raise PermissionDenied(reason)


def service_of(collection: Collection) -> str:
    """The service with which new documents come to a collection: that of its kind (the notebooks, the experts)."""
    from .access import rules

    return rules(collection).service or governance.EXPERTS


class LimitReached(PermissionDenied):
    """A member at their limit of experts (the API answers it with 409, limit_reached)."""


def require_creation(user, project) -> None:
    """Creating an assistant: who can create in the service (governance.can_create), and a
    member within their limit of assistants (settings.DOCUMENTS_MEMBER_MAX_EXPERTS)."""
    if not governance.can_view(user, project):
        raise Http404
    if not governance.can_create(user, project, governance.EXPERTS):
        raise PermissionDenied(governance.creation_refusal(project, governance.EXPERTS)
                               if not governance.can_manage(user, project)
                               else governance.refusal(project, governance.EXPERTS))
    if by_member(user, project) and Collection.objects.experts().filter(
            project_id=governance.project_id(project), created_by=user.username).count() >= settings.DOCUMENTS_MEMBER_MAX_EXPERTS:
        raise LimitReached(t("You already have {0} experts in this project, the maximum for each member. Delete one to "
                             "create another.", settings.DOCUMENTS_MEMBER_MAX_EXPERTS))


# The part of the guide of the owners about the experts (docs/lead-guide.md, its block "<!-- feature: documents -->"),
# in the web of the guides (scripts/build-guides.py): its heading.
GUIDE = "/help/lead.html#9-los-expertos"


def guide(request):
    """/help/experts, «Guide of the experts»: their part of the guide of the owners, in the web of the guides."""
    return redirect(GUIDE)


def file_response(key: str, name: str, inline: bool):
    """A file of the library (its key in the store) as the answer of a view."""
    try:
        response = storage.response(key, filename=name, attachment=not inline)
    except (storage.NotFound, ValueError):
        raise Http404 from None
    response["X-Content-Type-Options"] = "nosniff"
    if name.lower().endswith((".html", ".htm", ".svg")):
        # Uploaded HTML or SVG must never run in the origin of the service.
        response["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'"
    return response


def counts(collection: Collection) -> dict:
    return collection.documents.aggregate(published=Count("pk", filter=Q(current_version__isnull=False)))
