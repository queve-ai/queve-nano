"""Periodic task of the skills (projects/tasks.py): the skills of every project that has them, put
in LibreChat as they should be (librechat.py). It repairs what a page could not do because the
chat did not answer, and adds to the group of each project the identities that entered its chat
for the first time.

Only the projects that changed (librechat.fingerprint, from what LibreChat has, read once from its
database), those with an error and, every CHAT_SYNC_REPAIR_HOURS, the rest: syncing every project in
every run asked LibreChat a dozen things for each one, and took longer than the interval with a few
hundred projects. The roles of queve, once. What agentplugins and queve have of every project (its plugin, its
identities), also asked once for all of them (plugins.of_many, access.identities_of): one request for each project
took minutes with some hundreds.
The other tasks of the portal wait for this one, and so does whoever runs them by hand, so a pass copies projects only
for SECONDS, and the next ones go on: a version that changes the fingerprint, or a feature turned on, changes every
project at once, and those copied in the same pass are due for their repair in the same one. In this order: those that
an event, an error or their first copy left pending; those that changed, the last copied first (the ones in use); and
the repairs, the oldest first."""

from __future__ import annotations

import logging
import time

from queve_common import passes

log = logging.getLogger("chat.tasks")

# How long a pass copies projects (no copy is started after these). Each one takes a third of a second: some 180 a pass.
SECONDS = 60
clock = time.monotonic


def run() -> dict:
    from django.utils import timezone

    from . import access, librechat, plugins, sdk

    if not plugins.on():
        return {"projects": 0}
    projects = sorted(sdk.active_projects(), key=lambda p: p.id)
    try:
        librechat.ensure_roles()
        identities = access.identities_of(projects)
        snap = librechat.snapshot(projects, identities)
        found = plugins.of_many(projects)
    except Exception as e:  # noqa: BLE001 - the chat (its API or its database) or agentplugins does not answer
        log.warning("the chat or agentplugins does not answer: no project synced (%s)", e)
        return {"projects": 0, "failed": len(projects)}
    now = timezone.now()
    unchanged = failed = 0
    pending, stale, due = [], [], []
    for project in projects:
        state = librechat.state_of(project)
        if not state.fingerprint or state.error or state.synced_at is None:
            pending.append(project)
        elif librechat.changed(project, snap, found[project.id], identities[project.id]):
            stale.append((state.synced_at, project))
        elif librechat.repair_due(project, now):
            due.append((state.synced_at, project))
        else:
            unchanged += 1
    stale.sort(key=lambda s: s[0], reverse=True)
    due.sort(key=lambda s: s[0])
    todo = [*pending, *(p for _, p in stale), *(p for _, p in due)]
    end = clock() + SECONDS
    waiting = 0

    def sync(project) -> bool:
        nonlocal failed, waiting
        if clock() >= end:
            waiting += 1
            return False
        if librechat.sync_project(project, roles=False, plugin=found[project.id]):
            return True
        failed += 1
        return False

    done = passes.each(todo, sync, "the chat of project", name=lambda project: project.id)
    if waiting:
        log.info("%s projects of the chat wait for the next pass", waiting)
    return {"projects": done, "unchanged": unchanged, "failed": failed, **({"waiting": waiting} if waiting else {})}
