"""The internal routes of the chat (the proxy never lets /internal/ through), on the SDK:

    /internal/chat/v1/hooks/…                     its calls back of queve (hooks.py; config/api/queve-hooks-v1.yaml)
    POST /internal/chat/v1/openai/chat/completions
                                                  the chat of a project by API (served-models@1, served.py), which queve
                                                  sends with a token of context of who asks
    GET  /internal/chat/v1/api/last?person=<subject>
                                                  its API for queve: the last project whose chat the person entered
                                                  (access.last), where /chat/ leads them (identity/views.py, chat_home,
                                                  by projects/service_calls.py, ask): {"project": "<id>"}
"""

from . import access, served
from .sdk import service


@service.peer_route("last", callers=("queve",))
def last(request, call):
    person = request.GET.get("person", "")
    return {"project": access.last(person) if person else ""}


urlpatterns = [
    *service.hook_urls(),
    *service.served_urls(served.complete),
    *service.peer_urls(),
]
