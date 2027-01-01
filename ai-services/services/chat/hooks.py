"""What queve asks the chat by its calls back (config/api/queve-hooks-v1.yaml; the receiver of the SDK, sdk.py), which
its manifest names:

- **the events** ([[consumer]]): the sessions of the chat and the group of each project in LibreChat follow the members
  and the project (docs/design/skills.md, 3.3), its data of a project that is deleted go, and the copy of the skills
  and the MCP servers of agentplugins (plugins.py) is marked stale, or deleted at once in LibreChat;
- **its periodic tasks** ([[periodic]]): the agents of the chat by API that nobody uses, the copy of every project in
  LibreChat and the purge of the chat;
- **what it adds to the pages** (contributions = ["service-buttons"]): its button in «AI services», with its models and
  what the chat of the project carries;
- **the personal data of an inactive person** (hooks = ["inactive-person"]): their users of the chat;
- **the models that it serves** (served-models@1): the chat of each project by API (served.py).

Each event, twice without effect.
"""

from __future__ import annotations

from . import access
from .sdk import receiver, service
from .texts import t

# What changes whether a member can use the chat of the project, and their place in its group: a change of the
# membership, or of the project for every member.
MEMBER_EVENTS = ("member.added", "member.activated", "member.suspended", "member.role-changed")
PROJECT_EVENTS = ("offer.changed", "project.closed", "project.reopened", "project.approved")
# What the project offers changed: who is in its group may change for every member (docs/design/skills.md, 3.3).
EAGER_EVENTS = ("offer.changed",)
# The events of agentplugins after which the copy of the project in LibreChat is made again (services/agentplugins,
# its manifest): lazily, when it is used.
PLUGIN_EVENTS = ("skill.changed", "mcp-server.changed")


@receiver.event(*MEMBER_EVENTS)
def member_changed(event) -> None:
    if event.project and event.subject:
        membership_changed(event.project, event.subject, suspended=event.type == "member.suspended")
        group_membership_changed(event.project, event.subject, event.type)


@receiver.event(*PROJECT_EVENTS)
def project_changed(event) -> None:
    """For every identity of the chat of the project (who never entered it has none: nothing to do for them)."""
    for who in access.identities(event.project) if event.project else ():
        membership_changed(event.project, who.subject, who)
        group_membership_changed(event.project, who.subject, event.type, who)


@receiver.event("member.removed")
def member_out(event) -> None:
    if event.project and event.subject:
        member_removed(event.subject, event.project)
        group_member_removed(event.subject, event.project)


@receiver.event("person.deleted")
def person_deleted(event) -> None:
    """The account of a person went, and their identities of the chat with it. By the retention, their users of the chat went
    before (inactive_person). By the administration of Django, not: here, those that the chat knows itself, the ones with a
    key of the agents API. Then what it keeps of the person."""
    from chat.integration import api

    from .models import AgentsKey, LastChat

    if not event.subject:
        return
    for key in AgentsKey.objects.filter(person=event.subject):
        api.delete_user(key.subject)            # it does not answer: queve gives the event again
        key.delete()
    LastChat.objects.filter(person=event.subject).delete()


def end_sessions(who) -> None:
    """The sessions of an identity in the chat end now, so that they are not renewed: the chat does it itself, in its
    database (chat/integration/mongo.py)."""
    from chat.integration import mongo

    mongo.end_sessions(who.identity)


def forget(who) -> None:
    """An identity of the chat goes, after its user of the chat with everything it has there, and its key of the
    agents API: if the chat does not answer, the identity stays, and nothing is left in the chat without an owner
    (tried again later)."""
    from chat.integration import api

    from .models import AgentsKey

    api.delete_user(who.identity)
    AgentsKey.objects.filter(subject=who.identity).delete()
    service.identities.delete(who)


def membership_changed(project, person, who=None, suspended: bool = False) -> None:
    """A membership or its project changed: if the chat of the project can no longer be used with it (suspended,
    project closed), its sessions of the chat end; also with `suspended`, whatever its state says now, because queve says so too
    when the account of the person is turned off, and then the membership stays as it was. Back in the project (an active membership again), their chat stays
    (queve keeps when they left: identity/lifecycle.py)."""
    who = who or access.identity(project, person)
    if who is not None and (suspended or not access.may_use(project, person)):
        end_sessions(who)


def member_removed(person, project) -> None:
    """Out of the project: the sessions of its chat end at once, and their user of the chat goes
    RETENTION_LEFT_MEMBER_DAYS after they left (queve keeps when: identity/lifecycle.py; purge.left_members), as their
    personal experts and notebooks."""
    who = access.identity(project, person)
    if who is not None:
        end_sessions(who)


def _skills_on() -> bool:
    from . import plugins

    return plugins.on()


def group_membership_changed(project, person, type_: str = "", who=None) -> None:
    """A membership changed (or its project): its user of the chat in the group of the project or not, and its role
    (docs/design/skills.md, 3.3). Lazily (docs/design/software-architecture.md, 2.11): who gains access (added,
    activated, the project reopened, a new role) joins the group when they enter the chat (api.ready_view), the chat by
    API answers for them (served.py) or the periodic task passes (tasks.py: their place in the group is in the
    fingerprint), because many members never enter; who loses it (suspended, the project closed) leaves it now, as
    their sessions end now (membership_changed), and so does every member when the offer changes."""
    from . import librechat

    if not _skills_on():
        return
    who = who or access.identity(project, person)
    if who is None:
        return                              # never entered the chat: they have no user there yet
    if type_ in EAGER_EVENTS or not access.may_use(project, person):
        librechat.safely(librechat.sync_member, person, project)


def group_member_removed(person, project) -> None:
    from . import librechat

    if _skills_on():
        librechat.safely(librechat.sync_member, person, project)


@receiver.event(*PLUGIN_EVENTS)
def plugins_changed(event) -> None:
    """skill.changed, mcp-server.changed: the copy of the project in LibreChat is stale, and it is made again when a
    person enters its chat, the chat by API answers or the periodic task passes (librechat.sync_if_stale). Twice, the
    same."""
    from .models import ProjectChat

    ProjectChat.objects.filter(project_id=event.project).update(fingerprint="")


@receiver.event("skill.deleted")
def skill_deleted(event) -> None:
    """skill.deleted: its copy in LibreChat goes now (a chat that does not answer fails it, and the event comes again
    later); and the project is stale, for the agents of the chat by API that had it. Twice, nothing more."""
    from . import librechat

    if event.project:
        librechat.remove_skill(event.project, str(event.data.get("skill", "")))
    plugins_changed(event)


@receiver.event("mcp-server.deleted")
def server_deleted(event) -> None:
    """mcp-server.deleted: as skill_deleted, for an MCP server."""
    from . import connectors

    if event.project:
        connectors.remove(event.project, str(event.data.get("server", "")))
    plugins_changed(event)


def delete_project_data(project) -> None:
    """The project is deleted: in LibreChat its agents, and then its group and its technical author, with its skills
    and its MCP servers (librechat.delete_project); and the users of its chat, with their conversations and files.
    The rows of the chat go always, whatever there is in LibreChat; repeated, it deletes nothing more."""
    from chat.integration import mongo

    from . import librechat
    from .models import ChatAgent, ChatCopy, ProjectChat

    slug = access.slug(project)
    if _skills_on() or mongo.existing_user(librechat.author_name(slug)) is not None:
        librechat.delete_project(slug)
    for who in access.identities(slug):
        forget(who)
    ChatAgent.objects.filter(project_id=slug).delete()
    ProjectChat.objects.filter(project_id=slug).delete()
    ChatCopy.objects.filter(project_id=slug).delete()


@receiver.event("project.deleting")
def project_deleting(event) -> None:
    """project.deleting: its data of the project go (delete_project_data), and it says so (projects/deletion.py)."""
    if event.project:
        delete_project_data(event.project)
        service.confirm_deletion(event.project, event.id)


@receiver.remaining
def remaining(project_id: str) -> int:
    """What is left of a project, for the final check of its deletion (projects/deletion.py), where the chat runs apart
    (the services host): its rows that delete_project_data deletes."""
    from .models import AgentsKey, ChatAgent, ChatCopy, ProjectChat

    return sum(m.objects.filter(project_id=project_id).count() for m in (ChatAgent, ProjectChat, ChatCopy, AgentsKey))


# -- Its periodic tasks, what it adds to the pages and the personal data of a person ------------------------------

@receiver.periodic("chat-agents")
def agents_cleanup():
    from . import agents

    return agents.cleanup()


@receiver.periodic("skills")
def skills_task():
    from . import tasks

    return tasks.run()


@receiver.periodic("chat-purge")
def purge_task():
    from . import purge

    return purge.run()


# The service of the catalog of the web search (gpu-services/web-search, in this manifest): the chat carries it.
WEB_SEARCH = "web-search"


@receiver.contribution("service-buttons")
def service_buttons(project_id: str, subject: str, manage: bool) -> list[dict]:
    """The button of the chat in «AI services», if the project offers it (docs/design/custom-services.md, 4.2.3:
    by its contribution, as the other services): its models, what it carries («7 skills», «1 MCP server») and
    its web search. It names its page (shell_chat), and queve writes its address in its main form, by the name of the
    project if it has one (docs/design/addresses.md, 6)."""
    from . import carried

    found = access.info(project_id)
    if found is None or not found.offers(access.CHAT):
        return []
    note = " · ".join([", ".join(found.effective.chat_models) or t("no models"), *carried.chat_extras(found)])
    if found.offers(WEB_SEARCH):
        note += " · " + t("with web search")
    return [{"id": "chat", "title": "Chat", "page": "shell_chat", "note": note}]


@receiver.inactive_person
def inactive_person(subject: str) -> int:
    """The users of the chat of who does not use queve in a year (projects/inactivity.py)."""
    from . import purge

    return purge.delete_personal(subject)


@receiver.served_models
def served_models(project_id: str, subject: str, model: str):
    """The models of the chat of a project by API (served.py): those that it serves to the project (with a person, to
    them), or whether that person may ask `model`."""
    from . import served

    found = access.info(project_id)
    if found is None:
        return False if model else []
    if model:
        return served.serves(found, subject, model)
    return served.models_of(found, subject or None)
