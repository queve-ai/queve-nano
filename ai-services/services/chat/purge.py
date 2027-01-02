"""The purge of the chat (docs/design/legal-requirements.md, 7; docs/operations-guide.md, 12.2): what LibreChat keeps
of the conversations without activity for CHAT_RETENTION_DAYS (90), as the terms of use of the chat say. A periodic
task of the chat (`chat-purge`, hooks.py), once a day: if it does not run or fails, the check of the periodic tasks says so
(health/checks.py, `tasks`).

- **The conversations** not updated in the period, with their messages, shared links and tool calls. LibreChat deletes
  each one itself (DELETE /api/convos, as its owner), with what v0.8.9 keeps around a conversation (checkpoints, the
  generations of its agents). Those of a user that no longer exists, here, as scripts/admin/purge-old-chats.sh does.
- **The uploaded files** not used in the period that no remaining message and no agent references (never an avatar):
  LibreChat deletes them itself (DELETE /api/files, as their owner), with the stored file and their vectors.
- **The transactions** (the tokens of each answer, by person and conversation) older than the period.
- **The register of permissions** (`auditlogs`: who was given what, the groups and their members) older than the
  period, as LibreChat's own purge does (purgeAuditLogEntries): a prefix of each chain, so that what remains is
  contiguous. The record of the purge goes to the audit of the portal.
- **The tombstones of the deleted skills** (`skilldeletions`: the identifier, the author and the dates), finished
  RETENTION_LOGS_DAYS ago, as the technical logs. LibreChat checks a finished one again every hour; one in progress
  is never touched.

Besides, on every pass: **the chat of who left a project** RETENTION_LEFT_MEMBER_DAYS ago (30) and did not come back
(the `left_at` of its identity, which queve keeps): their user of the chat, with everything it has there
(hooks.forget).

What it leaves to scripts/admin/purge-old-chats.sh, by hand: the files of the uploads volume without a record (failed
or temporary uploads), which the portal cannot reach.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from queve_common import passes

from chat.integration import api, mongo

from . import conf

log = logging.getLogger("chat.purge")
# The calls to LibreChat in one pass: what is left goes in the next pass (PORTAL_TASK_INTERVAL later).
MAX_CALLS = 300
FILES_PER_CALL = 50


def purge(now=None, days: int | None = None) -> dict:
    """One pass of the purge. `done` is False when the calls of a pass did not reach for everything."""
    now = now or timezone.now()
    days = conf.retention_days() if days is None else days
    cutoff = now - timedelta(days=days)
    counts = {"conversations": 0, "files": 0, "transactions": 0, "permissions": 0, "skill_tombstones": 0,
              "failed": 0, "done": True}
    old, files, owners = mongo.purge_candidates(cutoff)
    calls, orphans = 0, []
    # The files first, while the messages that cite them are there: their conversations are being purged, so they
    # count as unused (purge_candidates), as in the script; then the conversations.
    by_owner = defaultdict(list)
    for f in files:
        if str(f.get("user")) in owners and f.get("filepath"):
            by_owner[str(f["user"])].append({"file_id": f["file_id"], "filepath": f["filepath"]})
    asked = set()
    for owner_id, items in by_owner.items():
        for start in range(0, len(items), FILES_PER_CALL):
            if calls >= MAX_CALLS:
                counts["done"] = False
                break
            calls += 1
            chunk = items[start:start + FILES_PER_CALL]
            try:
                deleted = api.delete_files(owners[owner_id], chunk)
            except Exception as e:  # noqa: BLE001 - counted: the task fails and is tried again
                counts["failed"] += len(chunk)
                log.warning("%s files of the chat were not deleted: %s", len(chunk), e)
                continue
            # What LibreChat says it deleted; what it did not (failed, or left aside) is a failure.
            counts["files"] += len(deleted & {f["file_id"] for f in chunk})
            counts["failed"] += len({f["file_id"] for f in chunk} - deleted)
            asked |= deleted
    for conversation in old:
        owner = owners.get(str(conversation.get("user")))
        if owner is None:
            orphans.append(conversation["conversationId"])
            continue
        if calls >= MAX_CALLS:
            counts["done"] = False
            break
        calls += 1
        try:
            api.delete_conversation(owner, conversation["conversationId"])
            counts["conversations"] += 1
        except Exception as e:  # noqa: BLE001 - counted: the task fails and is tried again
            counts["failed"] += 1
            log.warning("the conversation %s was not deleted: %s", conversation["conversationId"], e)
    counts["conversations"] += mongo.delete_conversations(orphans)
    # What LibreChat said it deleted and is still there is a failure too (the next pass asks again).
    left = mongo.existing_files(asked)
    if left:
        log.warning("%s files of the chat are still there after LibreChat deleted them", len(left))
        counts["files"] -= len(left)
        counts["failed"] += len(left)
    counts["transactions"] = mongo.delete_transactions(cutoff)
    counts["permissions"] = mongo.delete_permission_log(cutoff)
    counts["skill_tombstones"] = mongo.delete_skill_tombstones(now - timedelta(days=getattr(settings, "RETENTION_LOGS_DAYS", 30)), now)
    return counts


def left_members(now=None) -> int:
    """The users of the chat of who left their project RETENTION_LEFT_MEMBER_DAYS ago. If the chat does not answer,
    the identity stays (hooks.forget) and the task fails: tried again in the next pass."""
    from django.db import transaction

    from . import access
    from .hooks import forget
    from .models import AgentsKey
    from .sdk import service

    now = now or timezone.now()

    def leave(who) -> bool:
        with transaction.atomic(using=AgentsKey.objects.db):
            forget(who)
        service.connection.audit("chat.left-member", who.project, project=who.project)
        return True

    left = access.identities(left_before=now - timedelta(days=getattr(settings, "RETENTION_LEFT_MEMBER_DAYS", 30)))
    return passes.each(left, leave, "who left the project", name=lambda who: who.project, ends=(api.ChatDown,))


def delete_personal(person) -> int:
    """The users of the chat of a person (their subject) in every project, with everything they have there
    (projects/inactivity.py: who does not use queve in a year; hooks.py)."""
    from django.db import transaction

    from . import access
    from .hooks import forget
    from .models import AgentsKey

    deleted = 0
    for who in access.identities(person=person):
        with transaction.atomic(using=AgentsKey.objects.db):
            forget(who)
        deleted += 1
    return deleted


def run(now=None) -> dict | None:
    """The periodic task: on every pass, the chat of who left their project; the first pass of each day that ends
    well purges, and the passes after it that day, nothing more. A pass that fails (the chat does not answer) or does
    not reach for everything is tried again in the next one."""
    from .models import Purge
    from .sdk import service

    now = now or timezone.now()
    left_members(now)
    day = timezone.localdate(now)
    if Purge.objects.filter(day=day, done=True).exists():
        return None
    counts = purge(now)
    if counts["failed"]:
        raise RuntimeError(f"the purge of the chat left {counts['failed']} things without deleting")
    done = counts.pop("done")
    Purge.objects.update_or_create(day=day, defaults={"done": done, "counts": counts, "at": now})
    if any(counts.values()):
        service.connection.audit("chat.purge", "chat", **counts)
        log.info("purge of the chat: %s", counts)
    return counts
