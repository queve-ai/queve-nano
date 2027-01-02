"""manage.py restore_check (docs/design/backups.md, 5): what a restored copy has, and that the original of every
version of a document is there, with its checksum."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from documents import storage

from .conftest import publish_markdown


def check() -> str:
    out = StringIO()
    call_command("restore_check", stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_a_copy_with_every_original_passes(world, collection, gateway):
    publish_markdown(world.lead, collection, "Tema 1", "# Tema 1\n\nTexto.")
    out = check()
    assert "Projects: 2 (2 active)" in out
    assert "versions with an original: 1, 0 missing, 0 different" in out


@pytest.mark.django_db
def test_a_missing_or_changed_original_fails(world, collection, gateway):
    first = publish_markdown(world.lead, collection, "Tema 1", "# Tema 1\n\nTexto.").current_version
    second = publish_markdown(world.lead, collection, "Tema 2", "# Tema 2\n\nOtro.").current_version
    from documents.sdk import service

    project = collection.project_id
    service.files.raw.delete(f"projects/{project}/{first.original_path}")   # behind the catalog, as a restoration might
    service.files.raw.put(f"projects/{project}/{second.original_path}", "otro contenido")
    with pytest.raises(CommandError, match="without their original"):
        call_command("restore_check", stdout=StringIO())
    out = StringIO()
    with pytest.raises(CommandError):
        call_command("restore_check", stdout=out)
    assert f"missing: {first.original_path}" in out.getvalue()
    assert f"different: {second.original_path}" in out.getvalue()


@pytest.mark.django_db
def test_an_original_whose_key_was_destroyed_cannot_be_read_and_is_not_a_failure(world, collection, gateway):
    """A copy restored with the keys of its last copy (docs/design/backups.md, 3): what a project deleted after the
    copy had is there, but it cannot be read."""
    from datakeys import keys

    publish_markdown(world.lead, collection, "Tema 1", "# Tema 1\n\nTexto.")
    keys.destroy(collection.project_id)
    from documents.sdk import service

    service.connection.keys.forget(project=collection.project_id)     # as the event of the deletion does
    assert "versions with an original: 1, 0 missing, 0 different, 1 with their key destroyed" in check()


@pytest.mark.django_db
def test_the_files_of_the_library_are_in_their_own_bucket_with_the_owner_of_their_key(world, collection, gateway):
    """By the SDK (service.files): in the bucket of the service, under the prefix of the project of their collection,
    sealed with the key of the data of the project or, of a personal one, of its author."""
    from queve_common.sealing import key_of

    from documents.models import Collection
    from documents.sdk import service

    personal = Collection.objects.create(project=world.project, name="Mis notas", created_by=world.lead.username)
    shared = publish_markdown(world.lead, collection, "Tema 1", "# Tema 1\n\nTexto.").current_version
    mine = publish_markdown(world.lead, personal, "Tema 2", "# Tema 2\n\nOtro.").current_version
    raw, project = service.files.raw, world.project.slug
    sealed = lambda version: key_of(raw.get(f"projects/{project}/{version.original_path}")[:64])  # noqa: E731
    assert sealed(shared) == service.connection.keys.for_owner(project)[0]
    assert sealed(mine) == service.connection.keys.for_owner(project, world.lead.username)[0] != sealed(shared)
    assert storage.exists(shared.original_path)


@pytest.mark.django_db
def test_in_the_process_of_the_governance_it_answers_itself(world, collection, gateway, settings, objects_store):
    """scripts/restore.sh runs it in the portal with every app (QUEVE_ALL_APPS), in a restored Compose project that runs
    neither the services host nor portal-internal: no connection of the SDK is given there, and the role of the web
    does not serve /internal/. It reads the originals with the keys of the data of this same process and the store of
    objects of its settings."""
    from queve_service import web

    publish_markdown(world.lead, collection, "Tema 1", "# Tema 1\n\nTexto.")
    settings.OBJECTS_URL = str(objects_store / "services")     # where the connection of the tests keeps them
    settings.PORTAL_ROLE = "web"
    web.use("documents", None)
    assert "versions with an original: 1, 0 missing, 0 different, 0 with their key destroyed" in check()
