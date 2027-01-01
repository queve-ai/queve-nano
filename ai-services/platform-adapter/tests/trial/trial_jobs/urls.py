from django.urls import path

from . import service

urlpatterns = [path("api/queve/v1/trial_jobs/files/<str:file_id>", service.file_view), path("api/queve/v1/trial_jobs/gather", service.gather_view)]
