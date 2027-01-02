"""What a restored backup has (scripts/restore.sh rehearse; docs/design/backups.md, 5): the projects by status and the
people (the command of the Governance restore_census, called by its name), and the documents, and whether the original
of every version is in the store of objects with its checksum. It fails if one is missing or different: the
restoration left documents that cannot be downloaded. One whose key of the data was destroyed (its project or its
person were deleted after the copy: the keys are restored from their last copy, docs/design/backups.md, 3) cannot be
read, as it should: it is counted, not a failure."""

from __future__ import annotations

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from documents import storage
from documents.models import Document, DocumentVersion, sha256_file


def connect_here() -> None:
    """In the process of the Governance (scripts/restore.sh runs this command in the portal with every app,
    QUEVE_ALL_APPS, in a restored Compose project that runs neither the services host nor portal-internal), nobody
    gives the documents a connection of the SDK: one answered by this same process (the keys of the data of the
    restored Governance, by its internal API, which the role of the web would not serve here) with the store of objects
    of its settings. In the services host, and in the tests, the one they have."""
    from django.conf import settings
    from django.core.exceptions import ImproperlyConfigured
    from queve_service import web

    try:
        web.connection("documents")
        return
    except ImproperlyConfigured:
        pass
    import httpx
    from queve_common import objects
    from queve_service.capabilities import manifest_of
    from queve_service.connection import Connection

    settings.PORTAL_ROLE = ""
    here = Connection("http://portal-internal:8000", "http://door:8000/v1", settings.PROCESS_TOKEN, "documents",
                      manifest=manifest_of("documents"), transport=httpx.MockTransport(web.local))
    here.objects = objects.connect(settings.OBJECTS_URL, getattr(settings, "OBJECTS_ACCESS_KEY", ""),
                                   getattr(settings, "OBJECTS_SECRET_KEY", ""), getattr(settings, "OBJECTS_REGION", "garage"))
    web.use("documents", here)


class Command(BaseCommand):
    help = "What a restored backup has, and whether the originals of its documents are there (docs/design/backups.md)"

    def handle(self, *args, **options):
        connect_here()
        call_command("restore_census", stdout=self.stdout)
        versions = DocumentVersion.objects.exclude(original_path="").only("original_path", "original_sha256")
        missing, different, erased = [], [], []
        for version in versions.iterator():
            if not storage.exists(version.original_path):
                missing.append(version.original_path)
                continue
            try:
                if version.original_sha256 and \
                        sha256_file(storage.open_file(version.original_path)) != version.original_sha256:
                    different.append(version.original_path)
            except storage.Erased:
                erased.append(version.original_path)
            except storage.Unreadable:
                different.append(version.original_path)
        self.stdout.write(f"Documents: {Document.objects.count()}; versions with an original: {versions.count()}, "
                          f"{len(missing)} missing, {len(different)} different, {len(erased)} with their key "
                          f"destroyed")
        for name, paths in (("missing", missing), ("different", different)):
            for relative in paths[:10]:
                self.stdout.write(f"  {name}: {relative}")
        if missing or different:
            raise CommandError("the restored copy has documents without their original (above)")
