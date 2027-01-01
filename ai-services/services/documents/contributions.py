"""What the documents library adds to the common pages of the portal (projects/contributions.py): the
cards of the experts and of the notebooks, custom services, in the tab "Servicios IA" of each project that offers
them, and what they hold in "Management" (docs/design/custom-services.md, 4.13.2)."""

from __future__ import annotations

from .texts import t

# They read the collections: in the services host, they run there, and the Governance asks for them (projects/contributions.py).
IN_HOST = True


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def custom_cards(project, user, manage) -> list[dict]:
    """The cards of the experts and of the notebooks: what the person can use and whether they can create.
    `usable` and `can_create` decide whether a member sees it (governance.can_create)."""
    from . import governance

    project = governance.as_project(project)
    return _experts(project, user) + _notebooks(project, user)


def _experts(project, user) -> list[dict]:
    from django.urls import reverse

    from . import governance
    from .access import Identity, usable_collections
    from .models import Collection, Scope

    if not governance.offers(project, governance.EXPERTS):
        return []
    # What the person uses in this project, asked about it only (Identity.within).
    usable = usable_collections(Identity(user, within=project.id)).filter(project_id=project.id).count() \
        if user.is_authenticated else 0
    of_project = Collection.objects.experts().filter(project_id=project.id, scope=Scope.PROJECT).count()
    mine = Collection.objects.experts().filter(project_id=project.id, scope=Scope.PERSONAL,
                                               created_by=user.username).count() \
        if user.is_authenticated else 0
    parts = [plural(of_project, t("of the project"), t("of the project"))] if of_project else []
    if mine:
        parts.append(plural(mine, t("yours"), t("of yours")))
    return [{"id": governance.EXPERTS, "title": t("Experts"), "url": f"/p/{project.id}/experts/",
             "usable": usable, "can_create": governance.can_create(user, project, governance.EXPERTS),
             "created": of_project + mine, "summary": ", ".join(parts), "nothing": of_project == 0,
             "member_summary": plural(usable, t("expert"), t("experts")) if usable else "",
             "new_url": reverse("documents_collection_new", args=[project.id]),
             "new_label": t("Create an expert"), "empty": t("The members will not see it until you create an expert"), "manage_url": f"/p/{project.id}/experts/"}]


def _notebooks(project, user) -> list[dict]:
    """The card of the notebooks: those of the project that the person uses and their own (nobody sees the personal
    notebooks of the others), and whether they can create one (docs/design/notebooks.md, 5 and 11)."""

    from . import governance, notebooks

    if not notebooks.available() or not governance.offers(project, governance.NOTEBOOKS) or not user.is_authenticated:
        return []
    found = notebooks.usable(user, project)
    of_project = sum(1 for c in found if not c.is_personal)
    mine = len(found) - of_project
    creates = notebooks.can_create(user, project)
    parts = [plural(of_project, t("of the project"), t("of the project"))] if of_project else []
    if mine:
        parts.append(plural(mine, t("yours"), t("of yours")))
    return [{"id": governance.NOTEBOOKS, "title": t("Notebooks"), "url": f"/p/{project.id}/notebooks/",
             "usable": len(found), "can_create": creates, "created": len(found),
             # Nothing that the members need: each one can make their own, if they may, or use those of the project.
             "summary": ", ".join(parts), "nothing": False,
             "member_summary": plural(len(found), t("notebook"), t("notebooks")) if found else "",
             "new_url": f"/p/{project.id}/notebooks/", "new_label": t("Create a notebook"),
             "empty": t("Each person has their own, and an owner shares those of the project"),
             "manage_url": f"/p/{project.id}/notebooks/"}]
