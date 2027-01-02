"""The addresses of its routes in the API of queve (service.py), which queve adds by itself when the service is
installed."""

from django.urls import path

from . import service

urlpatterns = [
    path("api/queve/v1/summary_page", service.summary_view, name="api_summary_page"),
    path("api/queve/v1/summary_page/models", service.models_view, name="api_summary_page_models"),
]
