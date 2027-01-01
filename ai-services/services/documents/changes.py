"""The changes of the management of an expert (docs/design/documents.md, 3.6 and 11): those of the public
API (api/manage.py), which the app uses, and of the page of the administration. Their forms have validated
before; these apply the change, record it in the audit and ask for the approval of what is public."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from queve_service import features

from . import db, ingest, search
from .governance import record
from .models import Collection, Document, DocumentVersion, Visibility
from .texts import t

BATCH_ACTIONS = ("publish", "folder", "public", "restricted", "remove")


def request_public(collection: Collection) -> None:
    """Public needs the approval of the administration (section 4.2), and is only for the
    assistants of a project."""
    wants_public = not collection.is_personal and (
        collection.default_visibility == "public" or collection.embed_members or
        (collection.pk and collection.documents.filter(visibility="public").exists()))
    if wants_public and not collection.public_approved:
        collection.public_requested = True
    if collection.is_personal:
        collection.public_requested = False


# The expert

def create_expert(actor, project, form) -> Collection:
    """A new expert from a valid CollectionForm, with the conditions accepted now."""
    collection = form.save(commit=False)
    collection.project, collection.created_by = project, actor.username
    collection.terms_accepted_at = timezone.now()
    request_public(collection)
    collection.save()
    record(actor, "documents.collection.create", collection.slug, project=project.id)
    return collection


def save_settings(actor, form) -> Collection:
    """Its settings; with «API access», it is a model of the API at once (served.py), or stops being one."""
    collection = form.save(commit=False)
    request_public(collection)
    collection.save()
    record(actor, "documents.collection.update", collection.slug, fields=form.changed_data)
    return collection


def set_default(actor, collection: Collection, default: bool) -> None:
    """The expert by default of its project (or no longer)."""
    project = collection.project
    if default:
        if collection.is_personal:
            raise PermissionDenied(t("A personal expert cannot be the default one of the project."))
        with db.atomic():
            Collection.objects.filter(project_id=project.id, is_default=True).exclude(pk=collection.pk).update(is_default=False)
            collection.is_default = True
            collection.save(update_fields=["is_default"])
    elif collection.is_default:
        collection.is_default = False
        collection.save(update_fields=["is_default"])
    record(actor, "documents.collection.default", collection.slug, project=project.id, default=collection.is_default)


def decide_public(actor, collection: Collection, approve: bool) -> None:
    """The administration approves what is public of an expert (and its embedding with an account), or
    takes it back. Someone has read its documents: without published ones there is nothing to approve."""
    if approve and collection.is_personal:
        raise ingest.IngestError(t("A personal expert cannot be public: it has to be of the project."), "invalid_status")
    if approve and not collection.has_documents:
        raise ingest.IngestError(t("«{0}» has no published documents: an expert without documents cannot be made public.",
                                   collection.name), "invalid_status")
    collection.public_approved, collection.public_requested = approve, False
    collection.public_approved_at = timezone.now() if approve else None
    collection.save(update_fields=["public_approved", "public_requested", "public_approved_at"])
    record(actor, "documents.public." + ("approve" if approve else "revoke"), collection.slug)


def delete_expert(actor, collection: Collection) -> None:
    """The expert with its documents, its versions, its fragments and its files (signals.py); the
    project loses it as its default. The log of the questions stays, without content."""
    slug, project = collection.slug, collection.project
    collection.delete()
    record(actor, "documents.collection.delete", slug, project=project.id)


# Its documents

def upload(actor, collection: Collection, data: dict) -> Document:
    """A document from the cleaned data of a valid UploadForm."""
    document = ingest.create_document(actor, collection, data["file"], title=data["title"], slug=data["slug"],
                                      visibility=data.get("visibility", ""), source=data["source"])
    if data.get("folder"):
        document.folder = data["folder"]
        document.save(update_fields=["folder"])
    if document.visibility == Visibility.PUBLIC:
        request_public(collection)
        collection.save(update_fields=["public_requested"])
    return document


def new_version(actor, document: Document, data: dict) -> None:
    """A new version from the cleaned data of a valid ReplaceForm: a file, or the web again."""
    if data["url"]:
        ingest.import_url(actor, document.collection, data["url"], document=document)
    elif data["file"]:
        ingest.add_version(actor, document, data["file"], source=data["source"])
    else:
        raise ingest.IngestError(t("Choose a file or an address."))


def update_document(actor, form) -> Document:
    document = form.save()
    if document.visibility == Visibility.PUBLIC:
        request_public(document.collection)
        document.collection.save(update_fields=["public_requested"])
    record(actor, "documents.document.update", f"{document.collection.slug}/{document.slug}",
           fields=form.changed_data)
    return document


def decide_repeal(actor, one, repealed: bool) -> None:
    """What a person says of a norm that another one seems to repeal (repeals.py)."""
    document = one.document
    if repealed:
        document.in_force = False
    else:
        document.kept_in_force = [*document.kept_in_force, one.by.pk]
    document.save(update_fields=["in_force", "kept_in_force"])
    record(actor, "documents.document.repealed" if repealed else "documents.document.in_force", f"{document.collection.slug}/{document.slug}", by=one.by.slug)


def set_order(actor, collection: Collection, ids: list[int]) -> None:
    """The documents in this order; those not named keep theirs, and others' are ignored."""
    known = set(collection.documents.filter(pk__in=ids).values_list("pk", flat=True))
    with db.atomic():
        for position, pk in enumerate((i for i in ids if i in known), start=1):
            Document.objects.filter(pk=pk).update(position=position)
    record(actor, "documents.order", collection.slug)


def _batch_one(actor, collection: Collection, document: Document, action: str, folder: str = "") -> None:
    if action == "folder":
        Document.objects.filter(pk=document.pk).update(folder=folder)
        record(actor, "documents.document.update", f"{collection.slug}/{document.slug}", fields=["folder"])
    elif action == "publish":
        version = document.versions.filter(status=DocumentVersion.Status.REVIEW).order_by("-number").first()
        if version is None and settings.DOCUMENTS_EMBEDDING_MODEL and search.by_words_only(collection.documents.filter(pk=document.pk)).exists():
            version = document.current_version      # what search.lacking asks for
        if version is None:
            raise ingest.IngestError(t("It has no version waiting for review."), "invalid_status")
        ingest.publish(actor, version)
    elif action in ("public", "restricted"):
        if action == "public" and (collection.is_personal or not features.enabled("documents_public")):
            raise ingest.IngestError(t("This expert cannot have public documents."))
        Document.objects.filter(pk=document.pk).update(visibility=action)
        record(actor, "documents.document.update", f"{collection.slug}/{document.slug}", fields=["visibility"])
    elif action == "remove":
        ingest.remove_document(actor, document)
    else:
        raise ingest.IngestError(t("Unknown action."))


def batch(actor, collection: Collection, action: str, ids: list[int], folder: str = "") -> list[dict]:
    """Publish, make public or restricted, move to a folder (`folder`; empty, out of the folders) or
    remove several documents at once: the result of each one."""
    results = []
    for document in collection.documents.filter(pk__in=ids).select_related("collection"):
        try:
            _batch_one(actor, collection, document, action, folder)
            results.append({"id": document.pk, "ok": True})
        except ingest.IngestError as e:
            results.append({"id": document.pk, "ok": False, "error": e.message})
    if action == "public":
        collection.refresh_from_db()
        request_public(collection)
        collection.save(update_fields=["public_requested"])
    return results
