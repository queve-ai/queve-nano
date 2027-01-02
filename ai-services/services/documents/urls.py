"""The pages of the collections, always under their project (docs/design/addresses.md): the experts,
/p/<project>/experts/<id>/ (the model Collection, called "assistant" in the code), the notebooks,
/p/<project>/notebooks/<id>/, «My documents», /p/<project>/documents/, and those of the team, under its team/. Using a
collection and managing it go under the same word, the management behind manage/; its documents behind docs/,
so that their addresses, which come from their titles, never clash with ask, search or embed. The old
addresses of the experts, under /assistants/, lead to the new ones for good (views_project.moved)."""

from django.urls import include, path, re_path
from django.views.decorators.clickjacking import xframe_options_exempt

from . import api_jobs, metrics, pages, views_chat, views_manage, views_project, views_public, views_shell
from .access import Kind
from .apitools import api_feature_required, feature_required
from .models import Collection
from .sdk import service

# <project:…> and <id:…> in its routes (queve_service.addresses; in the portal, those of the Governance).
service.converters()
# Off (FEATURE_DOCUMENTS, FEATURE_DOCUMENTS_PUBLIC, FEATURE_DOCUMENT_PROCESSOR): the pages answer 404.
page = feature_required("documents")
public_page = feature_required("documents", "documents_public")
mine_page = feature_required("documents", "document_processor")
chat_page = feature_required("documents", "chat_processor")
notebook_page = feature_required("documents", "notebooks")
B = "p/<project:project>/documents/"


def own(view, kind: str = Kind.EXPERT, decorate=page):
    """An own page of a collection under its project (pages.py): it answers only for a collection of `kind` of that
    project, otherwise any collection could be shown under the name of an official project, and a notebook opened as an
    expert (404, never a redirection)."""
    def of_project(request, *args, project: str, slug: str = "", **kwargs):
        if slug and not Collection.objects.filter(slug=slug, project_id=project, kind=kind).exists():
            from django.http import Http404

            raise Http404
        return view(request, *args, slug=slug, kind=kind, **kwargs) if slug else view(request, *args, kind=kind,
                                                                                         **kwargs)
    of_project.__name__ = view.__name__
    return service.page(project="project")(decorate(of_project))


def collection_urls(prefix: str, kind: str, name: str = "documents", decorate=page) -> list:
    """The pages that every kind of collection has under its own prefix (docs/design/addresses.md, 4): the
    collection, its documents, and its management with a document and the review of its versions, all the same own
    page (pages.py). Without an identifier in the prefix («My documents»: each person has one), the collection of the
    person, which its component asks for. `name`: the start of the names of its routes; `decorate`, the features they
    need. A kind adds its own pages beside them."""
    mine = "<id:slug>" not in prefix
    show = pages.mine if mine else pages.collection
    m = prefix + "manage/"
    d = m + "docs/<slug:doc>/"
    return [
        path(prefix, own(show, kind, decorate), name=f"{name}_public_collection"),
        path(prefix + "docs/<slug:doc>", own(show if mine else pages.document, kind, decorate),
             name=f"{name}_public_document"),
        path(m, own(show, kind, decorate), name=f"{name}_collection"),
        path(d, own(show, kind, decorate), name=f"{name}_document"),
        path(d + "v/<int:number>/review", own(show, kind, decorate), name=f"{name}_review"),
    ]


A = "p/<project:project>/experts/<id:slug>/"
M = A + "manage/"

urlpatterns = [
    # The guide of the experts: their part of the guide of the owners, in the web of the guides
    path("help/experts", page(views_manage.guide), name="documents_guide"),
    # The experts and the notebooks of a project are pages of the shell ([[page]] of the manifest), with the expert by
    # default of the project in their component; the administration of every expert (/admin/experts/), of the portal.
    path("p/<project:project>/experts/new", own(pages.new_expert), name="documents_collection_new"),
    # Using an expert: for its members and, if it is public, for anyone; managing it, the app on the public API
    *collection_urls(A, Kind.EXPERT),
    # The notebooks of each person in the project (docs/design/notebooks.md, 5)
    *collection_urls("p/<project:project>/notebooks/<id:slug>/", Kind.NOTEBOOK, "notebooks", notebook_page),
    # «My documents» of each person in the project (docs/design/documents.md, 2.5)
    *collection_urls("p/<project:project>/documents/", Kind.MY_DOCUMENTS, "my_documents", mine_page),
    # Those of the team: each document has an address that any owner or editor can give to another.
    *collection_urls("p/<project:project>/documents/team/", Kind.TEAM_DOCUMENTS, "team_documents", mine_page),
    # The window of the chat (views_chat.py), with the token of context of the person: its configuration answers also
    # with the feature off (that it is off).
    path(B + "chat/config", views_chat.chat_config, name="documents_chat_config"),
    path(B + "chat/analyze", chat_page(views_chat.chat_analyze), name="documents_chat_analyze"),
    path(B + "chat/process", chat_page(views_chat.chat_process), name="documents_chat_process"),
    path(B + "chat/batches/<str:job_id>", chat_page(views_chat.chat_batch), name="documents_chat_batch"),
    path(B + "chat/docs/<int:doc_id>", chat_page(views_chat.chat_document), name="documents_chat_document"),
    path(B + "chat/cite", chat_page(views_chat.chat_cite), name="documents_chat_cite"),
    # What only an expert has: embedding it in other webs (embed.py), its settings and what is public
    path(A + "embed", xframe_options_exempt(own(pages.embedded, Kind.EXPERT, public_page)), name="documents_embed"),
    path(A + "widget.js", public_page(views_public.widget_js), name="documents_widget"),
    path(M + "settings", own(pages.collection), name="documents_collection_edit"),
    path(M + "public", own(pages.collection), name="documents_collection_public"),
    # The addresses of before the experts (until 27/11/2026), in pages, links and webs that embed one
    re_path(r"^p/(?P<project>[^/]+)/assistants(?P<rest>/.*|\.json)?$", page(views_project.moved)),
    re_path(r"^(?P<area>admin|help)/assistants(?P<rest>/?)$", page(views_project.moved)),
    # The batches of the AI service «Documents», in its own API (api_jobs.py): what a batch would be (its analysis, its
    # cost and its room), for the app of «My documents» and the API, and the documents of a batch; with the jobs off,
    # 404 in JSON.
    path("api/queve/v1/batches/estimate", api_feature_required("jobs")(api_jobs.batch_estimate),
         name="api_batch_estimate"),
    path("api/queve/v1/batches/<str:job_id>/documents", api_feature_required("jobs")(api_jobs.batch_documents),
         name="api_batch_documents"),
    path("api/queve/v1/batches/<str:job_id>/documents/<int:n>/result",
         api_feature_required("jobs")(api_jobs.batch_document_result), name="api_batch_document_result"),
    # The minimal shell of the SDK, a page of tests (views_shell.py)
    path(views_shell.PATH.lstrip("/"), views_shell.shell, name="documents_sdk_shell"),
    # The public API (docs/design/documents.md, 11): its routes answer 404 in JSON with the feature off
    path("", include("documents.api.urls")),
    # Metrics for Prometheus (inside the Docker network only)
    path("internal/documents/metrics", metrics.view, name="documents_metrics"),
]
