"""The internal routes of agentplugins: its calls back of queve (sdk.py; config/api/queve-hooks-v1.yaml), under
/internal/agentplugins/v1/hooks/, and its API for the other services (peers.py; docs/design/skills.md, 3.6), under
/internal/agentplugins/v1/api/: the skills and the MCP servers of each project as an Agent Plugin (plugins.py), which the
chat asks with service.peer("agentplugins")."""

# Its API for the other services: peers.py registers its routes.
from . import peers  # noqa: F401
from .sdk import service

urlpatterns = [*service.hook_urls(), *service.peer_urls()]
