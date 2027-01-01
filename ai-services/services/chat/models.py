"""What the chat keeps of its copy of each project in LibreChat (docs/design/skills.md, 3): its group, what is shared
with it, the skills of the platform and the agents of the chat by API (docs/design/custom-services.md, 4.16). The
identities of the chat are in the Governance (identity/models.py)."""

from django.db import models

from queve_service.fields import SealedTextField
from queve_service.ids import PersonId, ProjectId


class Purge(models.Model):
    """A day of the purge of the chat (purge.py): done once it has deleted everything old, with what it deleted."""

    day = models.DateField("day", unique=True)
    done = models.BooleanField("done", default=False)
    at = models.DateTimeField("last pass")
    counts = models.JSONField("deleted", default=dict)

    class Meta:
        ordering = ["-day"]
        verbose_name = "purge of the chat"
        verbose_name_plural = "purges of the chat"

    def __str__(self) -> str:
        return f"{self.day}"


class ChatAgent(models.Model):
    """An agent of LibreChat of a project for a combination of the chat by API (agents.py): its model, the
    skills of its catalogue and its MCP servers. Its technical author creates it the first time someone asks
    for that combination, shares it with the group of the project, keeps it as the project changes and deletes
    it when nobody has used it for a while (CHAT_AGENTS_IDLE_DAYS)."""

    # The project, by its identifier: the chat keeps its own in the database of the chat (config/databases.py).
    project_id = ProjectId(verbose_name="project")
    # What is active, in order (agents.Combination.key): «model=…;skills=…;mcp=…».
    combination = models.CharField("combination", max_length=500)
    chat_id = models.CharField("agent in the chat", max_length=60)       # agent_…, its model in the agents API
    chat_oid = models.CharField(max_length=40)                            # its document, for its permissions
    chat_hash = models.CharField(max_length=64)                           # what was copied
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField("last use")

    class Meta:
        unique_together = [("project_id", "combination")]
        verbose_name = "agent of the chat"
        verbose_name_plural = "agents of the chat"

    def __str__(self) -> str:
        return f"{self.project_id}: {self.combination}"


class ProjectChat(models.Model):
    """What the copy of a project is in LibreChat (chat/librechat.py): the group of the identities of its
    members, and what is shared with it."""

    project_id = ProjectId(unique=True)
    group_id = models.CharField(max_length=40, blank=True)
    skills_shared = models.BooleanField(default=False)      # those of the project, shared with the group
    connectors_shared = models.BooleanField(default=False)  # its MCP servers (chat/connectors.py), too
    # The skills of the platform shared with the group: their identifiers in LibreChat (their names until 02/12/2026).
    platform_shared = models.JSONField(default=list, blank=True)
    synced_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)
    # The fingerprint of what the last sync left (librechat.fingerprint): the periodic task syncs again only the
    # projects whose fingerprint changed, and the rest every CHAT_SYNC_REPAIR_HOURS.
    fingerprint = models.CharField(max_length=64, blank=True)

    class Meta:
        verbose_name = "skills in the chat"
        verbose_name_plural = "skills in the chat"


class PlatformChatSkill(models.Model):
    """The copy in LibreChat of a skill of the platform (services/agentplugins/platform.py), by its technical author."""

    name = models.CharField(max_length=60, unique=True)
    chat_id = models.CharField(max_length=40)
    chat_hash = models.CharField(max_length=64)


class ChatCopy(models.Model):
    """The copy in LibreChat of a skill or an MCP server of a project (chat/librechat.py, chat/connectors.py): which
    one there and with what content. The skills and the servers are of agentplugins, which knows nothing of the chat
    (chat/plugins.py): the chat keeps here what it made of each one, by its identifier in the plugin of the project."""

    class Kind(models.TextChoices):
        SKILL = "skill", "skill"
        SERVER = "mcp-server", "MCP server"

    # The project, by its identifier: in the database of the chat (config/databases.py).
    project_id = ProjectId(verbose_name="project")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    item = models.CharField("in agentplugins", max_length=40)              # p:<n> of a skill; the number of a server
    chat_id = models.CharField(max_length=40, blank=True)                  # its identifier there (a server: its document)
    chat_name = models.CharField(max_length=120, blank=True)               # a server: its name there
    chat_hash = models.CharField(max_length=64, blank=True)                # what was copied

    class Meta:
        unique_together = [("project_id", "kind", "item")]
        verbose_name = "copy in the chat"
        verbose_name_plural = "copies in the chat"

    def __str__(self) -> str:
        return f"{self.project_id}: {self.kind} {self.item}"


class LastChat(models.Model):
    """The last project whose chat a person entered: where /chat/ leads them (identity/views.py, chat_home, which asks
    internal.py). The chat keeps it, by the subject of the person; until 10/12/2026 it was a column of the user of the Governance (accounts, last_chat_project),
    and the chat, a service, does not write the Governance (docs/design/software-architecture.md, 2.11)."""

    person = PersonId(verbose_name="person", unique=True)
    project_id = ProjectId(verbose_name="project")
    at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "last chat"
        verbose_name_plural = "last chats"

    def __str__(self) -> str:
        return f"{self.person}: {self.project_id}"


class AgentsKey(models.Model):
    """The key of the agents API of LibreChat of a user of the chat (an identity of a person in a project), which the
    chat creates the first time the person uses the chat of the project by the API of queve (served.py) and uses on
    their behalf. LibreChat shows it only once, and keeps its hash. It goes with the identity (apps.forget).
    Encrypted with the key of the data of the person in the project (queve_service.fields, in the process): empty if it cannot be read,
    and the chat makes another one. Until 10/12/2026 it was in the identity of the Governance (agents_key), and the
    chat, a service, does not write the Governance (docs/design/software-architecture.md, 2.11)."""

    subject = models.CharField("identity", max_length=40, unique=True)     # the subject of the identity
    project_id = ProjectId(verbose_name="project")
    person = PersonId(verbose_name="person")
    key = SealedTextField(max_length=500, blank=True)
    key_id = models.CharField(max_length=40, blank=True)

    class Meta:
        verbose_name = "key of the chat by API"
        verbose_name_plural = "keys of the chat by API"

    def __str__(self) -> str:
        return f"{self.person} in {self.project_id}"

    def data_owner(self) -> tuple[str, str]:
        return (self.project_id, self.person)
