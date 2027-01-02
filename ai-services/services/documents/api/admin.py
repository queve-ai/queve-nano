"""The experts of every project, for the administration, in the API of management (docs/design/documents.md, 11.5):
the page «Experts» of the administration (/admin/experts/), which the shell paints (frontend/src/shell/pages/
AdminExpertsPage.tsx; docs/design/software-architecture.md, 2.9), with the session of the administration only: its
rows carry the e-mails of the people who created the personal ones.

    GET admin/experts   the experts, by pages (paginate), and those whose public documents wait for the approval

Approving or withdrawing what is public is POST experts/{expert}/public of the API of the experts (api/manage.py), which
the page calls with the token of context of the project of the expert."""

from __future__ import annotations

from django.db.models import Count, Q
from ..apitools import ok, paginate, require_feature

from .. import governance, ingest
from ..apitools import ApiError
from ..sdk import service
from ..models import Collection, Visibility
from ..texts import t


def _row(c: Collection) -> dict:
    project = c.project
    return {"id": c.slug, "name": c.name, "url": c.get_absolute_url(), "manage": f"{c.get_absolute_url()}manage/",
            "project": {"id": project.id, "address": project.ref, "name": project.name,
                        "url": f"/p/{project.ref}/"},
            "personal": c.is_personal, "author": c.author.email if c.is_personal and c.author else "",
            "documents": c.n, "published": c.published,
            "public": {"wanted": not c.is_personal and c.default_visibility == Visibility.PUBLIC,
                       "approved": c.public_approved}}


# No scope: a token of context of no project has none (it is the administration, which the view checks).
@service.route(project="", GET=None)
def experts_view(request, ctx):
    if ctx.via == "anonymous":
        raise ApiError(401, t("The context token of the administrators is missing."), "missing_token")
    if ctx.person is None or not ctx.person.is_staff:
        raise ApiError(403, t("Only the administrators can see the experts of all the projects."), "forbidden",
                       type="permission_error")
    if ctx.via != "context":
        raise ApiError(403, t("The list of the experts of all the projects is of the web, with the context token of the "
                              "administrators: it has the email addresses of the people."), "forbidden", type="permission_error")
    require_feature("documents")
    ingest.sync_versions()
    qs = (Collection.objects.experts()
          .annotate(n=Count("documents"), published=Count("documents", filter=Q(documents__current_version__isnull=False))))
    page = paginate(qs, request.GET, default=200)
    pending = governance.by_project_name(governance.attach_projects(
        qs.filter(public_requested=True, public_approved=False)), "name")
    items = governance.attach_projects(page.items)
    return ok({**page.body([_row(c) for c in items]), "pending": [_row(c) for c in pending[:200]]})
