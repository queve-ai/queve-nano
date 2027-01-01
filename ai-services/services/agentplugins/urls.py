"""The routes of the API of management of the skills and the MCP servers of a project (api.py, mcp_api.py; docs/design/
custom-services.md, 4.15). Its pages (/p/<project>/skills/… and /p/<project>/connectors/…) are of the shell of queve,
from its manifest ([[page]]; docs/design/addresses.md)."""

from django.urls import path

from . import api, mcp_api

SKILLS = "api/queve/v1/projects/<str:ref>/skills"
SERVERS = "api/queve/v1/projects/<str:ref>/connectors"

urlpatterns = [
    # "platform" before "<str:name>".
    path(SKILLS, api.skills_view, name="api_project_skills"),
    path(SKILLS + "/platform", api.skills_platform_view, name="api_project_skills_platform"),
    path(SKILLS + "/<str:name>", api.skill_view, name="api_project_skill"),
    path(SERVERS, mcp_api.connectors_view, name="api_project_connectors"),
    path(SERVERS + "/<int:connector_id>", mcp_api.connector_view, name="api_project_connector"),
]
