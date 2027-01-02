"""The skills of each project as native skills of LibreChat (docs/design/skills.md, 3).

agentplugins is their source of truth (the chat asks it for them: plugins.py); this module copies them to LibreChat and
keeps them there, lazily: when a person enters the chat of the project (api.ready_view), when the chat by API answers
(served.py) and in the periodic task (tasks.py). The events of agentplugins only mark the project to be synced again
(apps.py, plugins_changed), and delete at once in LibreChat what is deleted:

- **A group of LibreChat per project,** with the users of the chat of its active members (the
  identities of identity/identities.py, one per person and project) while the project is open and offers
  the skills. What is shared with the group is seen only in the chat of that project.
- **A technical author per project** (a user of LibreChat who never enters the chat), who creates
  its skills and shares them with its group as readers. One author per project, because a name is
  unique per author; and not an owner, whose skills would go with them. The skills of the platform
  have their own author, and are shared with the groups of the projects that offer them.
- **The members who may create their own** (catalog.members_create, and the owners) get a role of
  LibreChat that lets them create skills without sharing them, while they are under the limit of
  each member (settings.MEMBER_MAX_SKILLS); the rest, the role USER, which only uses them.

How it gets to LibreChat: with the adapter (chat/integration/), through its administration API
(groups and roles) and its normal API (skills and their permissions), with credentials of those users
signed with the secret of the chat; the technical users are written in its MongoDB. A group only
takes users that exist in LibreChat, so an identity joins its group after its first entry in the
chat (the page of the chat and the periodic task call sync_members).

Every function is idempotent: sync_project puts a project as it should be, and the periodic task
of the portal calls it for every project, so a failed call is repaired later.
"""

from __future__ import annotations

import hashlib
import json
import logging

from django.conf import settings

from chat.integration import api, mongo

from . import access, conf, plugins
from .texts import t

log = logging.getLogger("chat.librechat")

PLATFORM_AUTHOR = "queve-skills-platform"
AUTHOR_ROLE = "QUEVE_SKILLS"            # the technical authors: create and share
CREATOR_ROLE = "QUEVE_SKILL_CREATOR"    # the members who create their own: create, not share


def max_skills() -> int:
    """The skills that each member may make in the chat (MEMBER_MAX_SKILLS of queve; 10 alone)."""
    return int(getattr(settings, "MEMBER_MAX_SKILLS", 10))


def author_name(project) -> str:
    """The technical author of a project in LibreChat (a project or its identifier)."""
    return f"queve-skills-{access.slug(project)}"


# -- Roles ---------------------------------------------------------------------------------------

def ensure_roles() -> None:
    """The two roles of queve: those of USER (which the configuration of the chat sets at each
    start) plus creating skills; the authors also share them."""
    a = api.admin()
    _, user = api.call(a, "GET", "/api/admin/roles/USER")
    base = dict(user["role"]["permissions"])
    author = {"SKILLS": {"USE": True, "CREATE": True, "SHARE": True, "SHARE_PUBLIC": False},
              # The connectors of the project (chat/connectors.py) are MCP servers of its author.
              "MCP_SERVERS": {**base.get("MCP_SERVERS", {}), "USE": True, "CREATE": True, "SHARE": True,
                              "SHARE_PUBLIC": False},
              # The agents of the chat of the project by API (chat/agents.py), shared with its group to be
              # used remotely.
              "AGENTS": {**base.get("AGENTS", {}), "USE": True, "CREATE": True, "SHARE": True, "SHARE_PUBLIC": False},
              "REMOTE_AGENTS": {**base.get("REMOTE_AGENTS", {}), "USE": True, "CREATE": True, "SHARE": True,
                                "SHARE_PUBLIC": False}}
    creator = {"SKILLS": {"USE": True, "CREATE": True, "SHARE": False, "SHARE_PUBLIC": False}}
    for name, own in ((AUTHOR_ROLE, author), (CREATOR_ROLE, creator)):
        permissions = {**base, **own}
        status, found = api.call(a, "GET", f"/api/admin/roles/{name}", ok=(200, 404))
        if status == 404:
            api.call(a, "POST", "/api/admin/roles", ok=(201,), json={"name": name, "permissions": permissions})
        elif {k: v for k, v in found["role"].get("permissions", {}).items() if k in permissions} != permissions:
            api.call(a, "PATCH", f"/api/admin/roles/{name}/permissions", json={"permissions": permissions})


def set_role(user: dict, creator: bool) -> None:
    """The role of a user of the chat: CREATOR_ROLE, or back to USER."""
    if creator and user.get("role") != CREATOR_ROLE:
        api.call(api.admin(), "POST", f"/api/admin/roles/{CREATOR_ROLE}/members", json={"userId": str(user["_id"])})
    elif not creator and user.get("role") == CREATOR_ROLE:
        api.call(api.admin(), "DELETE", f"/api/admin/roles/{CREATOR_ROLE}/members/{user['_id']}")


# -- Skills --------------------------------------------------------------------------------------

def digest(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


# -- Groups --------------------------------------------------------------------------------------

def ensure_group(state) -> str:
    """The group of the project, created if it is not there (or was deleted in LibreChat). Nothing is shared with a
    new group: what the state says was shared, with the old one, is shared again (docs/design/skills.md, 3.3)."""
    a = api.admin()
    if state.group_id:
        status, _ = api.call(a, "GET", f"/api/admin/groups/{state.group_id}", ok=(200, 404))
        if status == 200:
            return state.group_id
    _, created = api.call(a, "POST", "/api/admin/groups", ok=(201,),
                      json={"name": f"queve {state.project_id}", "source": "local",
                            "description": t("The identities of the chat of the project {0}", state.project_id)})
    state.group_id = created["group"]["_id"]
    state.skills_shared = state.connectors_shared = False
    state.platform_shared = []
    state.save(update_fields=["group_id", "skills_shared", "connectors_shared", "platform_shared"])
    return state.group_id


# -- A project -----------------------------------------------------------------------------------

def state_of(project):
    from .models import ProjectChat

    return ProjectChat.objects.get_or_create(project_id=access.slug(project))[0]


def being_deleted(project) -> bool:
    """Whether the deletion of the project has started (projects/deletion.py), read now (the public API, as the
    process): its copy in LibreChat is no longer synced, and what a sync begun before leaves goes (sync_project)."""
    from . import sdk

    found = sdk.project(access.slug(project))
    return found is None or found.is_deleting


def customises_chat(project) -> bool:
    """Whether the project offers a custom service that customises the chat (the skills, the
    connectors), or its chat by API, whose agents are shared with the group (chat/agents.py): then its
    group has its members, and each service is shared with it or not."""
    found = access.info(project)
    return found is not None and (bool(access.in_chat(found)) or (found.offers(access.CHAT)
                                                          and found.offers(access.CHAT, api=True)))


def wanted(project) -> list:
    """The identities of the active members of an open project that customises its chat, with their role."""
    from . import sdk

    found = access.info(project)
    if found is None or not (found.is_active and customises_chat(found)):
        return []
    identities = access.identities(found.id)
    roles = {m["subject"]: m["role"] for m in sdk.members(found.id)} if identities else {}
    return [(identity, roles[identity.subject]) for identity in identities if identity.subject in roles]


def sync_members(project, state=None) -> None:
    """The group of the project has the users of the chat of its active members, and each one the
    role that lets them create their own skills or not."""
    state = state or state_of(project)
    group = ensure_group(state)
    identities = wanted(project)
    users = mongo.chat_users([i.identity for i, _ in identities])
    want = {str(users[i.identity]["_id"]) for i, _ in identities if i.identity in users}
    have = api.group_members(group)
    a = api.admin()
    for user_id in want - have:
        api.call(a, "POST", f"/api/admin/groups/{group}/members", json={"userId": user_id})
    for user_id in have - want:
        api.call(a, "DELETE", f"/api/admin/groups/{group}/members/{user_id}", ok=(200, 404))
    skills = skills_offered(project)
    members_create = skills and access.SKILLS in access.info(project).effective.members_create
    for identity, role in identities:
        user = users.get(identity.identity)
        if user is None:
            continue
        creator = (skills and role == access.OWNER) or (
            members_create and mongo.own_skills(user["_id"]) < max_skills())
        set_role(user, creator)


def sync_member(person, project) -> None:
    """One person in one project: their user of the chat in the group of the project or out of it,
    with the role that corresponds to them. After entering the chat (the user of the chat exists
    from then on) and after any change of their membership."""
    from . import sdk

    identity = access.identity(project, person)
    if identity is None or being_deleted(project):
        return
    found = mongo.chat_users([identity.identity]).get(identity.identity)
    if found is None:
        return
    state = state_of(project)
    group = ensure_group(state)
    m = sdk.member(access.slug(project), access.subject(person))
    m = m if m is not None and m.get("status") == "active" else None
    member = m is not None and any(i.identity == identity.identity for i, _ in wanted(project))
    user_id = str(found["_id"])
    have = user_id in api.group_members(group)
    if member and not have:
        api.call(api.admin(), "POST", f"/api/admin/groups/{group}/members", json={"userId": user_id})
    elif not member and have:
        api.call(api.admin(), "DELETE", f"/api/admin/groups/{group}/members/{user_id}", ok=(200, 404))
    skills = skills_offered(project)
    creator = member and skills and (m["role"] == access.OWNER or (
        access.SKILLS in access.info(project).effective.members_create
        and mongo.own_skills(found["_id"]) < max_skills()))
    set_role(found, creator)


def skills_offered(project) -> bool:
    """Whether the project offers the skills in its chat (the Governance says it; agentplugins installed)."""
    if not plugins.on():
        return False
    found = access.info(project)
    return found is not None and found.offers(access.SKILLS)


def skill_payload(skill: plugins.Skill) -> dict:
    return api.payload(skill.name, skill.title, skill.description, skill.instructions, skill.only_when_asked)


def sync_skills(project, state=None, plugin: plugins.Plugin | None = None) -> None:
    """The skills of the project, created and updated by its author and shared with its group
    while the project offers them; and those of the platform that it offers, shared with its group
    (the others, not)."""
    state = state or state_of(project)
    group = ensure_group(state)
    author = mongo.tech_user(author_name(project), AUTHOR_ROLE)
    plugin = plugin or plugins.of(project)
    offered = skills_offered(project)
    skills = plugin.own
    copies = plugins.copies(project, plugins.SKILL)
    on = set(plugin.platform_on) if offered else set()
    # What LibreChat has: a skill deleted there is made again, although it did not change in the portal, also one
    # of the platform (docs/design/skills.md, 3.3).
    looked = bool(skills or on or state.platform_shared)
    there = snapshot([project]).skills if looked else set()
    for skill in skills:
        data = skill_payload(skill)
        copy = copies.get(skill.id)
        chat_id, chat_hash = (copy.chat_id, copy.chat_hash) if copy else ("", "")
        missing = bool(chat_id) and chat_id not in there
        if chat_id and chat_hash == digest(data) and offered == state.skills_shared and not missing:
            continue
        chat_id = api.put_skill(author, chat_id, data) \
            if chat_hash != digest(data) or not chat_id or missing else chat_id
        api.share(author, chat_id, add=[group] if offered else [], remove=[] if offered else [group])
        plugins.copied(project, plugins.SKILL, skill.id, chat_id, digest(data))
    # A copy of a skill that agentplugins no longer has (its event skill.deleted did it, unless it went otherwise).
    for item in set(copies) - {s.id for s in skills}:
        remove_skill(project, item)
    if state.skills_shared != offered:
        state.skills_shared = offered
        state.save(update_fields=["skills_shared"])
    # Those of the platform, by their identifiers in LibreChat: one made again is shared again.
    platform = sync_platform(there if looked else None)
    want = {platform["ids"][name] for name in on}
    shared = set(state.platform_shared)
    for chat_id in want - shared:
        api.share(platform["author"], chat_id, add=[group])
    for chat_id in shared - want:
        if chat_id in there:            # one that LibreChat no longer has is shared with nobody
            api.share(platform["author"], chat_id, remove=[group])
    state.platform_shared = sorted(want)
    state.save(update_fields=["platform_shared"])


def sync_platform(there: set[str] | None = None) -> dict:
    """The skills of the platform, by their author: created or updated when their text changes, and made again when
    LibreChat no longer has them (`there`: the identifiers of the skills that it has, from snapshot; None, not
    looked at)."""
    from .models import PlatformChatSkill

    author = mongo.tech_user(PLATFORM_AUTHOR, AUTHOR_ROLE)
    ids = {}
    for skill in plugins.platform():
        data = api.payload(skill.name, skill.title, skill.description, skill.instructions)
        row = PlatformChatSkill.objects.filter(name=skill.name).first()
        missing = row is not None and there is not None and row.chat_id not in there
        if row is None or row.chat_hash != digest(data) or missing:
            chat_id = api.put_skill(author, row.chat_id if row else "", data)
            PlatformChatSkill.objects.update_or_create(name=skill.name, defaults={"chat_id": chat_id,
                                                                                  "chat_hash": digest(data)})
            ids[skill.name] = chat_id
        else:
            ids[skill.name] = row.chat_id
    return {"author": author, "ids": ids}


def sync_project(project, roles: bool = True, plugin: plugins.Plugin | None = None) -> bool:
    """Put the skills (and the other services that customise the chat) of a project in LibreChat as
    they should be, and keep the fingerprint of what it left. False (and the error kept) if the chat did
    not answer: the periodic task tries again. `roles`: the roles of queve too (the periodic task does
    them once for every project). `plugin`: what agentplugins has of it, if already asked (the periodic task asks
    for every project at once). A project being deleted is not synced."""
    from django.utils import timezone

    if being_deleted(project):
        return True
    state = state_of(project)
    try:
        if roles:
            ensure_roles()
        plugin = plugin or plugins.of(project)
        sync_skills(project, state, plugin)
        # The MCP servers before the agents of the chat by API, which use them as this pass leaves them: a server
        # made again has another name (docs/design/skills.md, 3.3).
        from . import agents, connectors

        connectors.sync_connectors(project, state, plugin)
        agents.sync(project, state)
        sync_members(project, state)
    except (api.SyncError, plugins.Unavailable, plugins.Refused) as e:
        log.warning("skills of %s not synced with the chat: %s", access.slug(project), e)
        state.error = str(e)[:300]
        state.save(update_fields=["error"])
        return False
    try:
        state.fingerprint = fingerprint(project, snapshot([project]), plugin)
    except Exception as e:  # noqa: BLE001 - without it, the periodic task syncs it again
        log.warning("fingerprint of the chat of %s not kept: %s", access.slug(project), e)
        state.fingerprint = ""
    state.error, state.synced_at = "", timezone.now()
    state.save(update_fields=["error", "synced_at", "fingerprint"])
    # Its deletion started during the sync (the periodic task took it open): the chat may have deleted its copy
    # already, and this one would stop the deletion (docs/design/skills.md, 3.3). It goes now; if the chat does not
    # answer, what is left goes when the deletion is repeated (projects/deletion.py).
    if being_deleted(project) and safely(delete_project, project):
        from . import sdk

        # If every service had answered, it finishes now.
        sdk.service.connection.confirm_deletion(access.slug(project), check=True)
    return True


# -- What changed: the periodic task syncs only those projects ---------------------------------------------
# Syncing a project asks LibreChat a dozen things even when nothing changed, and the periodic task did it for
# every open project every PORTAL_TASK_INTERVAL. Now it reads once what LibreChat has (snapshot, from its
# database, without its API) and syncs only the projects whose fingerprint is not the one their last sync left,
# those with an error, and the rest every CHAT_SYNC_REPAIR_HOURS, which repairs what was changed by hand in
# LibreChat that the fingerprint does not see.

def _wanted_ids(projects, identities: dict[str, list] | None = None) -> dict[str, set[str]]:
    from .models import ChatAgent, PlatformChatSkill, ProjectChat

    identities = identities if identities is not None else access.identities_of(projects)
    return {
        "subjects": {i.identity for p in projects for i in identities[access.slug(p)]},
        "groups": set(ProjectChat.objects.filter(project_id__in=[access.slug(p) for p in projects]).exclude(group_id="")
                      .values_list("group_id", flat=True)),
        "skills": (plugins.chat_ids(projects, plugins.SKILL)
                   | set(PlatformChatSkill.objects.values_list("chat_id", flat=True))),
        "servers": plugins.chat_ids(projects, plugins.SERVER),
        "agents": set(ChatAgent.objects.filter(project_id__in=[access.slug(p) for p in projects]).values_list("chat_id", flat=True)),
    }


def snapshot(projects, identities: dict[str, list] | None = None) -> mongo.Snapshot:
    """What LibreChat has of these projects, read from its database in a few queries. `identities`: those of the
    projects, if already asked (access.identities_of)."""
    ids = _wanted_ids(projects, identities)
    return mongo.snapshot(ids["subjects"], ids["groups"], ids["skills"], ids["servers"], ids["agents"],
                          max_skills())


def fingerprint(project, snap: mongo.Snapshot, plugin: plugins.Plugin | None = None,
                identities: list | None = None) -> str:
    """What a sync of the project depends on, from the portal, from agentplugins (`plugin`, asked if not given) and
    from `snap`: if it does not change, a sync would change nothing. And only that: what no sync uses (the models of a
    project without agents, another service that it offers) changes in every project at once with a new version, and
    would copy them all again in one pass. `identities`, those of the project, asked if not given."""
    from . import sdk, served
    from .models import ChatAgent, PlatformChatSkill

    project = access.info(project)
    state = state_of(project)
    identities = identities if identities is not None else access.identities(project.id)
    subjects = {i.subject: i.identity for i in identities}
    agents = list(ChatAgent.objects.filter(project_id=project.id).order_by("pk"))
    platform = dict(PlatformChatSkill.objects.values_list("name", "chat_id"))
    plugin = plugin or plugins.of(project)
    skills, servers = plugins.copies(project, plugins.SKILL), plugins.copies(project, plugins.SERVER)

    in_group = snap.groups.get(state.group_id, set())

    def user(subject):
        # Whether their user of LibreChat exists, has reached the limit of skills and is in the group of the project:
        # who joins it lazily (apps.py), or was taken out of it by hand, changes the fingerprint.
        found = snap.users.get(subject)
        return [bool(found), found in snap.at_limit, found in in_group] if found else [False, False, False]

    data = {
        # What the project offers, as the Governance says it (its offer and what the administration allows).
        "project": [project.status, sorted(access.in_chat(project)), customises_chat(project),
                    access.SKILLS in project.effective.members_create, plugins.on()],
        "group": [state.group_id, state.group_id in snap.groups],
        "skills": [[s.id, digest(skill_payload(s)), *_copy(skills.get(s.id), snap.skills)]
                   for s in sorted(plugin.own, key=lambda s: s.pk)],
        "platform": [[n, platform.get(n, "") in snap.skills] for n in plugin.platform_on],
        "connectors": [[c.pk, c.revision, *_copy(servers.get(str(c.pk)), snap.servers)]
                       for c in sorted(plugin.servers, key=lambda c: c.pk)],
        "agents": [[a.combination, a.chat_hash, a.chat_id in snap.agents] for a in agents],
        # Only an agent carries a model to LibreChat, and needs the chat by API.
        "agents_offer": [sorted(project.effective.chat_models), served.offered(project)] if agents else [],
        # The members with an identity: who never entered the chat has no user there, and a sync does nothing for
        # them. A project that nobody entered costs no request.
        "members": [[m["subject"], m["role"], m["status"], *user(subjects[m["subject"]])]
                    for m in (sdk.members(project.id) if subjects else ()) if m["subject"] in subjects],
        "limit": max_skills(),
    }
    # A skill of the platform made again in LibreChat by the copy of another project, and not yet shared with this
    # group (docs/design/skills.md, 3.3). Only then: the fingerprint of every other project stays as it was.
    if skills_offered(project):
        unshared = {platform.get(n, "") for n in plugin.platform_on} - set(state.platform_shared)
        if unshared:
            data["platform_unshared"] = sorted(unshared)
    return digest(data)


def _copy(copy, there: set[str]) -> list:
    """What the fingerprint keeps of a copy (models.ChatCopy): what it is there, and whether LibreChat still has it."""
    return [copy.chat_id, copy.chat_hash, copy.chat_name, copy.chat_id in there] if copy else ["", "", "", False]


def changed(project, snap: mongo.Snapshot, plugin: plugins.Plugin | None = None,
            identities: list | None = None) -> bool:
    """Whether the project has to be synced now: its fingerprint is not that of its last sync, or that sync failed.
    `plugin` and `identities`, what agentplugins and queve have of it, if already asked for every project
    (plugins.of_many, access.identities_of)."""
    state = state_of(project)
    return (not state.fingerprint or bool(state.error) or state.synced_at is None
            or state.fingerprint != fingerprint(project, snap, plugin, identities))


def repair_due(project, now) -> bool:
    """Whether the last sync of a project that did not change is older than CHAT_SYNC_REPAIR_HOURS."""
    from datetime import timedelta

    synced_at = state_of(project).synced_at
    return synced_at is None or synced_at <= now - timedelta(hours=conf.sync_repair_hours())


def up_to_date(project, snap: mongo.Snapshot, now) -> bool:
    """Whether the periodic task can leave the project: it did not change, and its last sync is recent."""
    return not repair_due(project, now) and not changed(project, snap)


def safely(function, *args) -> bool:
    """Call a function of this module from a page or a hook: if the chat does not answer, the page
    goes on and the periodic task repairs it later."""
    try:
        function(*args)
        return True
    except api.SyncError as e:
        log.warning("%s for the skills of the chat failed: %s", function.__name__, e)
        return False


def stale(project) -> bool:
    """Whether the copy of the project in LibreChat has to be made again before it is used: something of it changed
    (an event of agentplugins, plugins_changed of apps.py, left its fingerprint empty), or its last sync failed."""
    from .models import ProjectChat

    state = ProjectChat.objects.filter(project_id=access.slug(project)).first()
    return state is None or not state.fingerprint or bool(state.error)


def sync_if_stale(project) -> bool:
    """The copy of the project, made again now if it is stale (when a person enters its chat, or the chat by API
    answers): the lazy copy (docs/design/skills.md, 3.3). Whether it is up to date."""
    if not stale(project):
        return True
    return sync_project(project)


def remove_skill(project, item: str) -> None:
    """A skill of the project was deleted in agentplugins (its event skill.deleted): also in LibreChat, and its copy.
    SyncError if the chat does not answer (the event is delivered again later); again, nothing."""
    from .models import ChatCopy

    copy = ChatCopy.objects.filter(project_id=access.slug(project), kind=plugins.SKILL, item=item).first()
    if copy is None:
        return
    author = mongo.existing_user(author_name(project))
    if author is not None and copy.chat_id:
        api.delete_skill(author, copy.chat_id)
    copy.delete()


def delete_project(project) -> None:
    """The data of the project are deleted: its agents of the chat by API, and then its group and its author,
    with its skills and its MCP servers (the deletion of the account of LibreChat takes them and their
    permissions)."""
    from . import agents
    from .models import ProjectChat

    agents.delete_project(project)          # before its author (docs/design/skills.md, 3.3)
    state = ProjectChat.objects.filter(project_id=access.slug(project)).first()
    if state is not None and state.group_id:
        api.call(api.admin(), "DELETE", f"/api/admin/groups/{state.group_id}", ok=(200, 404))
    author = mongo.existing_user(author_name(project))
    if author is not None:
        api.call(author, "DELETE", "/api/user/delete")
    ProjectChat.objects.filter(project_id=access.slug(project)).delete()
