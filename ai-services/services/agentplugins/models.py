"""The agent plugins of each project (docs/design/skills.md and connectors.md): its skills and its MCP servers, the resources of
low level that the services of high level use (the chat, the experts, the agents), in the forms of the open standard
Agent Plugins (plugins.py).

A skill is a procedure for a task (steps, criteria, format) that the chat of the project applies when it is asked for,
or when the request fits its description. Those of a project are created by its owners and exist only in it: they are
not shared or copied between projects. Those of the platform are in platform.py; a project keeps here the ones it does
not offer.

An MCP server is an external service that the agents of the project may call, inside the domains that the
administration allows. «MCP server» in the interface (decided on 28/11/2026).

The services that use them ask them as an Agent Plugin (plugins.py, internal.py): the chat copies them to LibreChat and
keeps what it made of each one (services/chat/models.py, ChatCopy); nothing of that is here.
"""

from __future__ import annotations

from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from queve_service.ids import PersonId, ProjectId

from .texts import later

name_validator = RegexValidator(
    r"^[a-z0-9][a-z0-9-]{0,58}[a-z0-9]$",
    later("Only lowercase letters, numbers and hyphens, between 2 and 60 characters, without a hyphen at the start or at the end."))


class Skill(models.Model):
    # The project, by its identifier: the skills are in the database of agentplugins (portal/config/databases.py).
    project_id = ProjectId(verbose_name="project")
    name = models.CharField(
        later("name"), max_length=60, validators=[name_validator],
        help_text=later("Short and without spaces, such as correct-algorithm: it is the one written in the chat."))
    title = models.CharField(later("title"), max_length=120)
    description = models.CharField(
        later("description"), max_length=400,
        help_text=later("What it is for and when to use it (and when not). People read it and also the model, which "
                        "uses it to decide whether to apply it."))
    instructions = models.TextField(
        later("instructions"), max_length=8000,
        help_text=later("The procedure: the steps, the criteria and the format of the answer. The model reads them only "
                        "when it uses the skill."))
    only_when_asked = models.BooleanField(
        later("the chat uses it only when it is asked for"), default=False,
        help_text=later("If not, the chat also uses it by itself when what is asked fits its description."))
    created_by = PersonId(blank=True, default="", editable=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name"]
        unique_together = [("project_id", "name")]
        verbose_name = "skill"
        verbose_name_plural = "skills"

    def __str__(self) -> str:
        return self.name

    platform = False


class PlatformSkillOff(models.Model):
    """A skill of the platform that a project does not offer (a new project offers them all)."""

    project_id = ProjectId()
    name = models.CharField(max_length=60)

    class Meta:
        unique_together = [("project_id", "name")]
        verbose_name = "skill of the platform not offered"
        verbose_name_plural = "skills of the platform not offered"


SLUG_LENGTH = 40
slug_validator = RegexValidator(
    r"^[a-z0-9][a-z0-9-]{0,38}[a-z0-9]$",
    later("Only lowercase letters, numbers and hyphens, between 2 and 40 characters, without a hyphen at the start or at the end."))


def propose_slug(project, name: str, exclude=None) -> str:
    """A short name for a server of the project, from its name, not used by another one of it."""
    base = slugify(name)[:SLUG_LENGTH].strip("-") or "servidor"
    base = base if len(base) > 1 else f"{base}-mcp"
    taken = set(McpServer.objects.filter(project_id=getattr(project, "slug", project)).exclude(pk=exclude)
                .values_list("slug", flat=True))
    slug, n = base, 2
    while slug in taken:
        suffix = f"-{n}"
        slug, n = base[:SLUG_LENGTH - len(suffix)].rstrip("-") + suffix, n + 1
    return slug


class McpServer(models.Model):
    class Auth(models.TextChoices):
        NONE = "none", later("None")
        KEY = "key", later("A shared key")

    # The project, by its identifier: the servers are in the database of agentplugins (portal/config/databases.py).
    project_id = ProjectId(verbose_name="project")
    name = models.CharField(later("name"), max_length=60,
                            help_text=later("What the members will see in the chat, such as «Library catalogue»."))
    # How the API names it (the chat of the project by API, docs/backlog/public-api.md, 6: +mcp:<slug>).
    slug = models.CharField(later("short name"), max_length=SLUG_LENGTH, blank=True, validators=[slug_validator],
                            help_text=later("To turn it on from the API (+mcp:<short name>), such as «catalogue». If you "
                                            "leave it empty, one is proposed from the name."))
    description = models.CharField(
        later("description"), max_length=400,
        help_text=later("What it is for. The members read it and also the model, which uses it to decide when to use it."))
    # Checked by the form (forms.McpServerForm.clean_url), not by URLValidator, which refuses the
    # hosts without a dot of the internal network (the test connector of cpu and sim).
    url = models.CharField("address", max_length=300,
                          help_text="The address of the server (MCP, by HTTP). Only of the domains that the "
                                    "administration allows.")
    auth = models.CharField(later("authentication"), max_length=10, choices=Auth.choices, default=Auth.NONE)
    # The shared key, when there is one: given only to the services that call the server for the members
    # (plugins.KEY_CONSUMERS: the chat, which keeps it encrypted in LibreChat), never in the plugin.
    key = models.CharField("key", max_length=500, blank=True)
    created_by = PersonId(blank=True, default="", editable=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name"]
        unique_together = [("project_id", "name"), ("project_id", "slug")]
        verbose_name = "MCP server"
        verbose_name_plural = "MCP servers"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = propose_slug(self.project_id, self.name, exclude=self.pk)
        super().save(*args, **kwargs)

    @property
    def domain(self) -> str:
        from urllib.parse import urlparse

        return urlparse(self.url).hostname or ""
