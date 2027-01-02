"""The address of its route in the API of queve (service.py), which queve adds by itself when the service is
installed."""

from django.urls import path

from . import service

urlpatterns = [
    path("api/queve/v1/summary_queue", service.summary_view, name="api_summary_queue"),
]
