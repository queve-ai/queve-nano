from django.apps import AppConfig


class ServicesContainerConfig(AppConfig):
    name = "services_container"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # With a setting wrong, or the data of another secret, the process does not start.
        from . import platform

        platform.start()
