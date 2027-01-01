"""The API of the pages of the general services of media in a project (api.py; docs/design/addresses.md): their pages,
/p/<project>/images and the others, are of the shell of queve, declared in the manifest of the app ([[page]])."""

from django.urls import path

from . import api

urlpatterns = [
    # What was made at once, before "media/<kind>".
    path("api/queve/v1/media/result/<str:token>", api.result_view, name="api_media_result"),
    path("api/queve/v1/media/<str:kind>", api.kind_view, name="api_media"),
]
