"""Files go with their rows: a version deleted (with its document, its collection or its
project, by the retention of the portal) takes its folder in the store of objects with it. And the column of the
vectors, with the setting that says their length."""

import logging

from django.db.models.signals import post_delete, post_migrate
from django.dispatch import receiver

from . import db, search, storage
from .models import Collection, DocumentVersion


@receiver(post_delete, sender=DocumentVersion)
def version_files(sender, instance: DocumentVersion, **kwargs):
    for relative in (instance.original_path, instance.source_path):
        if relative and "/" in relative:
            storage.remove(relative.rsplit("/", 1)[0])


@receiver(post_delete, sender=Collection)
def collection_files(sender, instance: Collection, **kwargs):
    storage.remove(f"c{instance.pk}", instance.project_id)


@receiver(post_migrate, dispatch_uid="documents-vectors")
def vectors(app_config, using, **kwargs):
    """The column of the vectors, for those of the model that is set, while there is none to lose; if there are, it is an order
    (management/commands/documents_vectors.py)."""
    if app_config.name == "documents" and using == db.alias() and (left := search.fit_dimensions()) < 0:
        logging.getLogger("documents.vectors").error(
            "DOCUMENTS_EMBEDDING_DIMENSIONS has changed and %s fragments have vectors of %s numbers: nothing new is indexed until "
            "`documents_vectors --empty` removes them", -left, search.dimensions())
