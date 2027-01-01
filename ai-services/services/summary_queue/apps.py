from django.apps import AppConfig


class SummaryQueueConfig(AppConfig):
    name = "summary_queue"
    verbose_name = "Summarize by API, with a queue"

    def ready(self):
        # Its service, its route and its type of job (service.py).
        from . import service  # noqa: F401
