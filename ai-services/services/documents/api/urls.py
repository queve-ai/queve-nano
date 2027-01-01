"""The routes of the API of the experts and of the collections (docs/design/documents.md, 11), under
/api/queve/v1/ and its alias /v1/ (config/proxy/Caddyfile). The same views answer under experts/{e}, only for
the experts, and under collections/{c}, for any kind of collection (11.1); what is only of an expert (what is
public, the list, creating one and the default of a project) is only under experts. The collections by their
identifier, the projects by their identifier or their name, and the documents by their number: their addresses
are chosen by their owners and could clash with batch, order and copy."""

from django.urls import path

from . import admin, manage, notebooks, use

P = "api/queve/v1/"
N = P + "notebooks/<str:notebook>"


def collection_routes(family: str, param: str, name: str) -> list:
    """The routes of a collection under `family`/<`param`>/, with the names `name`_…; the views receive the
    collection as `expert` (base.endpoint)."""
    c = f"{P}{family}/<str:{param}>"
    d = c + "/documents/<int:document>/"
    v = d + "versions/<int:number>"
    return [
        path(c, manage.expert_view, name=name),
        path(c + "/documents", manage.documents_view, name=f"{name}_documents"),
        path(c + "/documents/batch", manage.batch_view, name=f"{name}_documents_batch"),
        path(c + "/documents/order", manage.order_view, name=f"{name}_documents_order"),
        path(c + "/documents/copy", manage.copy_view, name=f"{name}_documents_copy"),
        path(c + "/documents/<int:document>", manage.document_view, name=f"{name}_document"),
        path(d + "pdf", use.pdf_view, name=f"{name}_document_pdf"),
        path(d + "original", use.original_view, name=f"{name}_document_original"),
        path(d + "assets", use.assets_view, name=f"{name}_document_assets"),
        path(d + "chunks/<int:chunk>", use.chunk_view, name=f"{name}_document_chunk"),
        path(d + "elements/<str:element>", use.element_view, name=f"{name}_document_element"),
        path(d + "versions", manage.versions_view, name=f"{name}_document_versions"),
        path(v, manage.version_view, name=f"{name}_document_version"),
        path(v + "/preview", manage.preview_view, name=f"{name}_document_version_preview"),
        path(v + "/publish", manage.publish_view, name=f"{name}_document_version_publish"),
        path(v + "/original", manage.version_file_view, name=f"{name}_document_version_original"),
        path(v + "/pdf", manage.version_file_view, {"what": "pdf"}, name=f"{name}_document_version_pdf"),
        path(v + "/assets", manage.version_file_view, {"what": "assets"}, name=f"{name}_document_version_assets"),
        path(c + "/search", use.search_view, name=f"{name}_search"),
        path(c + "/ask", use.ask_view, name=f"{name}_ask"),
    ]


urlpatterns = [
    path(P + "experts", use.experts_view, name="api_experts"),
    # The experts of every project, for the page of the administration (admin.py): only with its session.
    path(P + "admin/experts", admin.experts_view, name="api_admin_experts"),
    *collection_routes("experts", "expert", "api_expert"),
    path(P + "experts/<str:expert>/repeals", manage.repeals_view, name="api_expert_repeals"),
    path(P + "experts/<str:expert>/conversations", notebooks.expert_conversations_view, name="api_expert_conversations"),
    path(P + "experts/<str:expert>/conversations/<str:key>", notebooks.expert_conversation_view, name="api_expert_conversation"),
    path(P + "experts/<str:expert>/public", manage.public_view, name="api_expert_public"),
    path(P + "projects/<str:ref>/experts", manage.project_experts_view, name="api_project_experts"),
    path(P + "projects/<str:ref>/experts/default", manage.project_default_view, name="api_project_experts_default"),
    *collection_routes("collections", "collection", "api_collection"),
    # The bootstrap of the app of a collection, for a shell that mounts it with a token of context (use.app_view).
    path(P + "collections/<str:collection>/app", use.app_view, name="api_collection_app"),
    path(P + "projects/<str:ref>/app", use.project_app_view, name="api_project_app"),
    # The notebooks, personal and of the project (docs/design/notebooks.md, 10): their sources, under collections/{c}.
    path(P + "projects/<str:ref>/notebooks", notebooks.project_notebooks_view, name="api_project_notebooks"),
    path(N, notebooks.notebook_view, name="api_notebook"),
    path(N + "/sharing", notebooks.sharing_view, name="api_notebook_sharing"),
    path(N + "/conversations", notebooks.conversations_view, name="api_notebook_conversations"),
    path(N + "/conversations/<str:key>", notebooks.conversation_view, name="api_notebook_conversation"),
    path(N + "/notes", notebooks.notes_view, name="api_notebook_notes"),
    path(N + "/notes/<int:number>", notebooks.note_view, name="api_notebook_note"),
    path(N + "/notes/<int:number>/source", notebooks.note_source_view, name="api_notebook_note_source"),
    path(N + "/materials", notebooks.materials_view, name="api_notebook_materials"),
    path(N + "/materials/<int:number>", notebooks.material_view, name="api_notebook_material"),
    path(N + "/materials/<int:number>/audio", notebooks.material_audio_view, name="api_notebook_material_audio"),
    path(N + "/materials/<int:number>/source", notebooks.material_source_view, name="api_notebook_material_source"),
]
