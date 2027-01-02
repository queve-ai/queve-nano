"""The addresses of a service alone (settings.py): its own (its urls.py and, if it has them, its internal routes in
internal.py: its calls back, the models it serves and its API for the others), and its pages with their static files,
which in queve are of the shell and the portal (pages.py)."""

import importlib.util

from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path

from queve_service.standalone import pages


def health(request):
    return HttpResponse("ok")


def _has(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


urlpatterns = [
    path("health", health, name="health"),
    *[path("", include(f"{app}.urls")) for app in settings.HOSTED_SERVICES if _has(f"{app}.urls")],
    *[path("", include(f"{app}.internal")) for app in settings.HOSTED_SERVICES if _has(f"{app}.internal")],
    *pages.urlpatterns(),
]
