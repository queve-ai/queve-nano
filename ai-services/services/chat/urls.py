"""The chat (docs/design/addresses.md, 6): what the page of the chat of a project asks, in the API of management
(api.py), for <queve-chat>. The page itself is of the shell ([[page]] of its manifest), behind who may use the chat
(identity/views.py, which also has /chat/, to the chat of the last project); LibreChat is at /p/<id>/chat/app/ (the
proxy); its OpenID provider, under /oauth/chat/, is in identity/urls.py. In the services host, as in the portal."""

from django.urls import path

from . import api

urlpatterns = [
    path("api/queve/v1/projects/<str:ref>/chat", api.chat_view, name="api_project_chat"),
    path("api/queve/v1/projects/<str:ref>/chat/ready", api.ready_view, name="api_project_chat_ready"),
]
