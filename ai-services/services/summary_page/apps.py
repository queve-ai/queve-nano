from django.apps import AppConfig


class SummaryPageConfig(AppConfig):
    name = "summary_page"
    verbose_name = "Summarize"

    def ready(self):
        # Its service, its route, its type of job and its button (service.py).
        from . import service  # noqa: F401
