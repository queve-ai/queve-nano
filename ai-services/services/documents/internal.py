"""The calls back of queve to the documents (config/api/queve-hooks-v1.yaml), under /internal/documents/v1/hooks/
(receiver.py), and the requests of the experts served as models (/internal/documents/v1/openai/chat/completions:
served.py), which queve sends with a token of context of who asks."""

from . import receiver  # noqa: F401  (what it registers)
from .sdk import service
from .served import chat_completions

urlpatterns = service.hook_urls() + service.served_urls(chat_completions)
