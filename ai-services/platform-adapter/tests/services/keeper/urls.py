from django.urls import path

from . import service

urlpatterns = [path("api/queve/v1/projects/<str:ref>/notes", service.notes), path("api/queve/v1/projects/<str:ref>/reads", service.reads)]
