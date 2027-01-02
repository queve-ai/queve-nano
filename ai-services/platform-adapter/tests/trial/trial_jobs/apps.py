from django.apps import AppConfig


class TrialJobsConfig(AppConfig):
    name = "trial_jobs"

    def ready(self):
        from . import service  # noqa: F401
