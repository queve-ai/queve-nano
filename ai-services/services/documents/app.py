"""The app of the assistants (docs/design/documents.md, 3.4): at every address of a collection the service serves the
same own page for everybody (pages.py), and its component asks the API for its bootstrap (GET collections/{c}/app,
boot) with the token of context of the person; the React app (frontend/) reads the path. Every rule is computed here,
once, and the app only paints it. queve says the notices of its incidents, where to report a problem and how the browser
sends its errors (GET shell, with the credential of the process)."""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.cache import cache
from django.utils.http import urlencode
from queve_service import QueveError, features

from .access import Identity, can_manage, can_use, has_restricted, kinds
from .models import Collection
from .texts import t

log = logging.getLogger(__name__)

# The form of the portal, while queve does not say where to report (it cannot be asked): as the page of a failure (500).
REPORT = "/report/"

# The functions that the app reads (boot.features): those of the manifest of the documents.
BOOT_FEATURES = ("documents", "documents_public", "document_processor", "jobs_documents", "chat_processor", "notebooks")


def project_ref(project) -> dict:
    """`id`: that of the API and of the token of context, which the page gives the component in its context."""
    return {"id": project.id, "address": project.ref, "name": project.name, "url": f"/p/{project.ref}/"}


def project_experts(who: Identity, lead: Collection) -> list[Collection]:
    """The experts of the project of `lead` that the identity can ask, to ask all of them at once
    (experts: "all" in the API): `lead` first, then by name."""
    others = (Collection.objects.filter(project_id=lead.project_id, kind__in=kinds(project_experts=True))
              .exclude(pk=lead.pk).order_by("name"))
    return [lead, *(c for c in others if c.has_documents and can_use(who, c))]


def assistant_data(collection: Collection, who: Identity | None = None) -> dict:
    """`who`: in queve, with it, how many other experts of the project it can ask (the switch of
    the side bar that asks all of them; inside another web, none)."""
    has_documents = collection.has_documents
    others = len(project_experts(who, collection)) - 1 if who is not None and has_documents else 0
    return {
        "otherExperts": others,
        "id": collection.slug, "name": collection.name, "description": collection.description,
        "project": project_ref(collection.project), "template": collection.template,
        "norms": has_documents and collection.template == Collection.Template.NORMS,
        "hasDocuments": has_documents, "answers": collection.answers, "chatOpen": collection.chat_open(), "personal": collection.is_personal,
        "contact": collection.contact or t("whoever maintains this expert"), "allowDownload": collection.allow_download,
        "conversationDays": settings.DOCUMENTS_CONVERSATION_DAYS,
    }


def viewer_data(page: str, who: Identity, collection: Collection | None = None) -> dict:
    """`page`: the address of the page, where the login of queve goes back."""
    user = who.user if not who.anonymous else None
    login = "/login/authenticate/?" + urlencode({"next": page})
    return {
        "anonymous": who.anonymous,
        "member": bool(collection) and not who.anonymous and collection.project_id in who.project_ids(),
        "manage": bool(collection) and not who.anonymous and can_manage(who.user, collection),
        "staff": bool(user and user.is_staff),
        "restrictedHidden": bool(collection) and who.anonymous and has_restricted(collection),
        "loginUrl": login,
        "name": (getattr(user, "display_name", "") or getattr(user, "email", "")) if user else "",
    }


def boot(*, who: Identity, collection: Collection | None = None, project=None, page: str = "assistant",
         mode: str = "page", team: Collection | None = None) -> dict:
    """`team`: the documents of the team, that the page of «My documents» shows with them to who manages a shared project."""
    project = collection.project if collection is not None else project
    base = collection.get_absolute_url() if collection is not None else f"/p/{project.ref}/experts/"
    data = assistant_data(collection, who if mode == "page" else None) if collection is not None else None
    return {
        "mode": mode, "csrf": "", "base": base, "page": page,
        # The collection with its kind, which chooses the root of the app (docs/design/documents.md, 3.9),
        # and the same by its name of before, while the app and the tests move to it.
        "collection": ({**data, "kind": collection.kind, **_mine(collection, team), **_notebook(collection, who)}
                       if data is not None else None),
        "assistant": data,
        "project": project_ref(project),
        "viewer": viewer_data(base + ("new" if page == "new" else ""), who, collection),
        "features": {name: features.enabled(name) for name in BOOT_FEATURES},
        # The page of the chat of the project, of the Governance (identity/urls.py): its address, also in the services
        # host, which does not have its route (docs/design/addresses.md).
        "chatUrl": f"/p/{project.ref}/chat/",
        "brand": {"name": str(getattr(settings, "SERVICE_DISPLAY_NAME", "queve")), "logo": "/branding/logo.svg",
                  "icon": "/branding/icon.svg"},
        # The SDK of the errors of the app, only with its DSN (docs/design/error-monitoring.md, 4.4).
        "errors": _errors_config(),
        "notices": _notices(),
        # «Report a problem»: null without a manager of the incidents, and the app paints no link.
        "reportUrl": _shell().get("report_url", REPORT),
    }


def _shell() -> dict:
    """What queve says around the pages of a service (GET shell): kept a minute, the same for everybody."""
    found = cache.get("documents.shell")
    if found is None:
        from .sdk import service

        try:
            given = service.api().get("/shell")
        except QueveError as e:
            log.warning("documents: queve does not say the notices of its pages (%s)", e)
            return {}
        found = {"notices": given.get("notices") or [], "browser_errors": given.get("browser_errors"),
                 "report_url": given.get("report_url", REPORT)}
        cache.set("documents.shell", found, 60)
    return found


def _notices() -> list[str]:
    """The visible notices of the incidents, as the band of the portal (docs/design/error-monitoring.md, 4.10)."""
    return list(_shell().get("notices") or [])


def _errors_config() -> dict | None:
    return _shell().get("browser_errors")


def _mine(collection: Collection, team: Collection | None = None) -> dict:
    """«My documents»: whether its project offers the AI service «Documents», to order batches there, and where those of the
    team are, if the person sees them."""
    if collection.kind != Collection.Kind.MY_DOCUMENTS:
        return {}
    from . import governance

    return {"batches": features.enabled("jobs_documents")
            and governance.offers(collection.project, governance.DOCUMENTS),
            **({"team": {"id": team.slug, "base": team.get_absolute_url()}} if team is not None else {})}


def _notebook(collection: Collection, who: Identity) -> dict:
    """A notebook (docs/design/notebooks.md, 5): its routes in the API, how many sources it can have, whether the audio
    overview is available, whether new sources can be added (the project offers «Notebooks»), whether it is of the
    project and whether the person sees its sources and «Studio» or only its chat (section 11)."""
    if collection.kind != Collection.Kind.NOTEBOOK:
        return {}
    from . import governance, notebooks

    project = collection.project
    return {"notebook": {"api": f"/api/queve/v1/notebooks/{collection.slug}",
                         "sourcesMax": settings.DOCUMENTS_NOTEBOOKS_SOURCES_MAX, "audio": notebooks.audio_available(project),
                         "canAdd": governance.offers(project, governance.NOTEBOOKS) and project.is_active,
                         "untitled": collection.name in notebooks.DEFAULT_NAMES, "shared": not collection.is_personal,
                         "studio": not who.anonymous and notebooks.studio(who.user, collection)}}
