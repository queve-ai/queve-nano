from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "documents"
    verbose_name = "Documents"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # What queve asks the documents, by the calls back of the SDK (receiver.py): its events, its types of job,
        # the expert of the probes, its check and its signal, its cards, its periodic task, the experts served as
        # models and what is personal of who does not use queve in a year. Its files, in its bucket of the SDK
        # (storage.py); the files of its versions and collections go with them (signals.py).
        from . import receiver, signals  # noqa: F401


def member_left(person, project) -> None:
    """A person leaves a project: their personal assistants in it, and their conversations, private notes and private
    materials in its notebooks of the project, are deleted RETENTION_LEFT_MEMBER_DAYS later (retention.py), unless they
    come back."""
    from django.utils import timezone

    from . import governance
    from .models import Collection, Conversation, Material, Note

    project = governance.project_id(project)
    now, who, of_project = timezone.now(), governance.subject(person), {"collection__project_id": project}
    Collection.objects.filter(project_id=project, scope="personal", created_by=who,
                              author_left_at__isnull=True).update(author_left_at=now)
    Conversation.objects.filter(**of_project, person=who, left_at__isnull=True).update(left_at=now)
    Note.objects.filter(**of_project, created_by=who, private=True, left_at__isnull=True).update(left_at=now)
    Material.objects.filter(**of_project, created_by=who, private=True, left_at__isnull=True).update(left_at=now)


def member_back(person: str, project: str) -> None:
    """Back in the project (an active membership again; its subject and the identifier of the project): their personal
    assistants, conversations, notes and materials stay."""
    from .models import Collection, Conversation, Material, Note

    of_project = {"collection__project_id": project}
    Collection.objects.filter(project_id=project, created_by=person, author_left_at__isnull=False).update(
        author_left_at=None)
    Conversation.objects.filter(**of_project, person=person, left_at__isnull=False).update(left_at=None)
    Note.objects.filter(**of_project, created_by=person, left_at__isnull=False).update(left_at=None)
    Material.objects.filter(**of_project, created_by=person, left_at__isnull=False).update(left_at=None)


def delete_project_data(project) -> None:
    """The project (a Project, or its identifier) is deleted: its collections go, with their documents, fragments and
    files (signals.py). The log of questions stays, without content."""
    from . import governance
    from .models import Collection

    for collection in Collection.objects.filter(project_id=governance.project_id(project)):
        collection.delete()
