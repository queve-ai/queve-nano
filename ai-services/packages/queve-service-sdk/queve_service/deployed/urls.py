"""The addresses of the services deployed apart: their API (`of_services("urls")`) and, for a platform in another process, their
internal routes."""

import importlib.util

from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path


def health(request):
    return HttpResponse("ok")


def of_services(module: str) -> list:
    return [path("", include(f"{app}.{module}")) for app in settings.HOSTED_SERVICES
            if importlib.util.find_spec(f"{app}.{module}") is not None]


urlpatterns = [path("health", health, name="health"), *of_services("urls"), *of_services("internal")]
