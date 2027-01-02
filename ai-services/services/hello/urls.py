"""The addresses of the service: its route of the API of queve (service.py), which queve adds by itself when the service
is installed (config/urls.py). Its page is of the shell of queve: its [[page]] in queve-service.toml, with its module
among its static files (static/hello/page.js)."""

from django.urls import path

from . import service

urlpatterns = [
    path("api/queve/v1/projects/<str:ref>/hello", service.greetings_view, name="api_project_hello"),
]
