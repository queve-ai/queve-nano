from django.apps import AppConfig


class HelloConfig(AppConfig):
    name = "hello"
    verbose_name = "Greetings"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # What it registers in its receiver of the calls back (service.py): its events, its hooks, its contributions
        # and its type of job; its manifest only names them.
        from . import service  # noqa: F401
