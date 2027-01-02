from django.apps import AppConfig


class MediaConfig(AppConfig):
    """The general services of media (docs/design/custom-services.md, 4.13.4): images, speech, transcription, video
    and music, made at once (the images and the speech, through the models of queve) or deferred (their types of job,
    which queve leads by their hooks), on the SDK (queve_service): the same code in queve and alone."""

    name = "media"
    verbose_name = "Media"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from . import service  # noqa: F401 - registers its calls back (service.receiver)
