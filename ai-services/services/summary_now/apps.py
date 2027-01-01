from django.apps import AppConfig


class SummaryNowConfig(AppConfig):
    name = "summary_now"
    verbose_name = "Summarize by API"

    def ready(self):
        # Its service and its route (service.py).
        from . import service  # noqa: F401
