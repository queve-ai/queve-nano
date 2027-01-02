"""The chat per project (docs/design/custom-services.md, 4.5).

LibreChat has no projects. For the chat, each pair of person and project is a different user: queve is the OpenID
provider of the chat and gives it one identity per pair (federated-identity@1), so that the history, the files and the
preferences of the chat are separate in each project without changing LibreChat. Keycloak still authenticates the
person (to queve).

    sdk.py        the service on the SDK, and what it reads of queve as its process
    hooks.py      what queve asks it by its calls back: its events, its tasks, what it adds to the pages, the personal
                  data of an inactive person and the models that it serves
    api.py        what the page of the chat of a project asks (the page is of the shell: its manifest, [[page]])
    agents.py     the agents of LibreChat of the chat of a project by API, and served.py, that chat
    internal.py   its calls back, the route of the models it serves and its API for queve: the last project whose
                  chat a person entered

The identities (which user of the chat is which person in which project), the OpenID provider of the chat and who may
open the page of the chat of a project are in queve (identity/). The chat runs in the services host
(docs/design/software-architecture.md, 2.16), or in the portal that runs every service (the tests).
"""
from django.apps import AppConfig


class ChatConfig(AppConfig):
    name = "chat"
    verbose_name = "Chat of each project"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # What queve asks it, registered in the receiver of the SDK (its manifest names them).
        from . import hooks  # noqa: F401
