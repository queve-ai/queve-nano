from django.apps import AppConfig


class AgentPluginsConfig(AppConfig):
    """The skills and the MCP servers of each project (docs/design/skills.md and connectors.md): two services of the
    catalog of the projects («Skills» and «MCP servers»), with one feature for both, in one app on the SDK
    (sdk.py): what queve asks it (its events, what is left of a project, its cards in the pages of the projects) it
    answers by its calls back, which its code registers there and its manifest names; it registers nothing in queve."""

    name = "agentplugins"
    verbose_name = "Skills and MCP servers"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # What its receiver answers (its calls back), registered when the module is imported.
        from . import sdk  # noqa: F401
