"""The database of LibreChat (MongoDB), as the portal reads and writes it (docs/design/software-architecture.md, 2.5;
docs/design/skills.md, 3).

- Which user of the chat has which subject, and the sessions of a user, which the portal ends so that they cannot
  be renewed.
- The technical users that the portal creates there (LibreChat has no API to create users), and the user of an
  identity that uses the chat by API before entering it.
- What LibreChat has of the copy of the projects (snapshot), read in a few queries, without its API.

The users of the identities are those that LibreChat created with the OpenID provider of the portal (issuer()).
A credential the browser already holds stays valid until it expires (CHAT_SESSION_EXPIRY): there is no way to cut
it earlier without changing LibreChat.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass

from bson import ObjectId
from bson.errors import InvalidId
from django.conf import settings
from pymongo import MongoClient

from chat import conf

# LibreChat v0.8.9 deletes a skill by marking it (renamed to __deleted__<id>, with deletingAt) and finishes the deletion
# later (skillDeletion of config/chat/librechat.yaml): every read of its collection skills leaves the marked ones out,
# as LibreChat does (docs/design/skills.md, 5).
LIVE = {"deletingAt": {"$exists": False}}


def database():
    """The database of LibreChat, as its user (docs/design/software-architecture.md, 2.5)."""
    user = ({"username": conf.DB_USER, "password": conf.db_password(), "authSource": "LibreChat"}
            if conf.db_password() else {})
    client = MongoClient(conf.mongo_uri(), serverSelectionTimeoutMS=5000, **user)
    return client, client.get_default_database()


def issuer() -> str:
    """The OpenID provider of LibreChat (OPENID_ISSUER in compose.yaml): the portal, at /oauth/chat (its issuer() of
    identity/oidc.py, which a test compares with this one)."""
    return f"{getattr(settings, "PUBLIC_URL", "")}/oauth/chat"


def _ours(extra: dict) -> dict:
    """Users that this provider created (not those of an earlier provider)."""
    return {"provider": "openid", "openidIssuer": issuer(), **extra}


def user_of(subject: str) -> dict | None:
    client, db = database()
    with client:
        return db.users.find_one(_ours({"openidId": subject}), {"username": 1, "email": 1})


def end_sessions(subject: str) -> int:
    client, db = database()
    with client:
        user = db.users.find_one(_ours({"openidId": subject}), {"_id": 1})
        return db.sessions.delete_many({"user": user["_id"]}).deleted_count if user else 0


# -- Technical users and the users of the identities ------------------------------------------------------

def tech_user(username: str, role: str) -> dict:
    """A technical user of LibreChat, created in its database if it is not there. With the terms of
    use accepted: since LibreChat v0.8.9 the server refuses every change of a user who has not
    accepted them (interface.termsOfService.modalAcceptance), and a technical user never sees the
    modal."""
    client, db = database()
    with client:
        user = db.users.find_one({"username": username})
        now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        if user is None:
            db.users.insert_one({"name": username, "username": username, "email": f"{username}@chat.invalid",
                                 "emailVerified": True, "provider": "local", "role": role,
                                 "termsAccepted": True, "termsAcceptedAt": now, "createdAt": now, "updatedAt": now})
            user = db.users.find_one({"username": username})
        else:
            changes = {}
            if user.get("role") != role:
                changes["role"] = role
            if user.get("termsAccepted") is not True:
                changes.update({"termsAccepted": True, "termsAcceptedAt": now})
            if changes:
                db.users.update_one({"_id": user["_id"]}, {"$set": changes})
                user.update(changes)
        return user


def existing_user(username: str) -> dict | None:
    client, db = database()
    with client:
        return db.users.find_one({"username": username})


def chat_users(subjects: list[str]) -> dict[str, dict]:
    """The users of LibreChat of these identities (by their subject), those that exist."""
    if not subjects:
        return {}
    client, db = database()
    with client:
        return {u["openidId"]: u for u in db.users.find(_ours({"openidId": {"$in": subjects}}),
                                                         {"openidId": 1, "role": 1, "username": 1, "email": 1})}


def identity_user(subject: str, profile: dict) -> tuple[dict, bool]:
    """The user of LibreChat of an identity, and whether it was created now: as LibreChat creates it at its
    first entry (provider openid, its subject, the claims of the identity in `profile`), when the person uses the
    chat of the project by API without having entered it (chat/served.py); with the terms of the chat taken as
    accepted, also in the one that exists (decided on 29/11/2026)."""
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    query = _ours({"openidId": subject})
    client, db = database()
    with client:
        user = db.users.find_one(query)
        if user is None:
            db.users.insert_one({**query, **profile, "emailVerified": True, "role": "USER", "termsAccepted": True,
                                 "termsAcceptedAt": now, "createdAt": now, "updatedAt": now})
            return db.users.find_one(query), True
        if user.get("termsAccepted") is not True:
            db.users.update_one({"_id": user["_id"]}, {"$set": {"termsAccepted": True, "termsAcceptedAt": now}})
        return user, False


# -- Skills ----------------------------------------------------------------------------------------------

def own_skills(user_id) -> int:
    """How many skills a user of the chat has created (the personal ones of a member)."""
    client, db = database()
    with client:
        return db.skills.count_documents({"author": user_id, **LIVE})


def personal_skills(user_id) -> dict[str, str]:
    """The skills that a user of the chat has created: name -> their identifier in LibreChat."""
    client, db = database()
    with client:
        return {s["name"]: str(s["_id"]) for s in db.skills.find({"author": user_id, **LIVE}, {"name": 1})}


def skill_exists(skill_id: str) -> bool:
    """Whether LibreChat has that skill (not marked as deleted). False for what is not an identifier,
    without asking: also a value that is not text (ObjectId refuses it with TypeError). None makes a new identifier,
    which LibreChat cannot have."""
    try:
        oid = ObjectId(skill_id)
    except (InvalidId, TypeError):
        return False
    client, db = database()
    with client:
        found = db.skills.find_one({"_id": oid}, {"deletingAt": 1})
    return found is not None and "deletingAt" not in found


# -- What LibreChat has ------------------------------------------------------------------------------------

@dataclass
class Snapshot:
    users: dict[str, str]       # subject of an identity -> its user of LibreChat
    groups: dict[str, set[str]]   # group -> its members (users of LibreChat, as in memberIds)
    skills: set[str]
    servers: set[str]           # the MCP servers (their documents)
    agents: set[str]            # agent_…
    at_limit: set[str]          # users of LibreChat with `limit` skills of their own or more


def _oids(values) -> list:
    found = []
    for value in values:
        try:
            found.append(ObjectId(value))
        except (InvalidId, TypeError):
            pass
    return found


def snapshot(subjects, groups, skills, servers, agents, limit: int) -> Snapshot:
    """What LibreChat has of these identities (by their subject), groups (with their members), skills, MCP servers (their documents) and
    agents, read from its database in a few queries; and which of those users have `limit` skills of their own or
    more."""
    client, db = database()
    with client:
        users = {u["openidId"]: str(u["_id"]) for u in db.users.find(
            _ours({"openidId": {"$in": sorted(subjects)}}), {"openidId": 1})}
        counts = db.skills.aggregate([{"$match": {"author": {"$in": _oids(users.values())}, **LIVE}},
                                      {"$group": {"_id": "$author", "n": {"$sum": 1}}}])
        return Snapshot(
            users=users,
            groups={str(g["_id"]): {str(m) for m in g.get("memberIds") or []}
                    for g in db.groups.find({"_id": {"$in": _oids(groups)}}, {"_id": 1, "memberIds": 1})},
            skills={str(s["_id"]) for s in db.skills.find({"_id": {"$in": _oids(skills)}, **LIVE}, {"_id": 1})},
            servers={str(s["_id"]) for s in db.mcpservers.find({"_id": {"$in": _oids(servers)}}, {"_id": 1})},
            agents={a["id"] for a in db.agents.find({"id": {"$in": sorted(agents)}}, {"id": 1})},
            at_limit={str(c["_id"]) for c in counts if c["n"] >= limit})


# -- The purge of the chat (chat/purge.py) ----------------------------------------------------------------

def purge_candidates(cutoff) -> tuple[list[dict], list[dict], dict[str, dict]]:
    """What the purge deletes: the conversations not updated since `cutoff` (conversationId, user); the files not
    updated since then that no other conversation and no agent references (never an avatar: file_id, filepath,
    user), where the files cited by the messages of the old conversations count as unreferenced, as in
    scripts/admin/purge-old-chats.sh; and their owners (_id, username, email), those that exist."""
    client, db = database()
    with client:
        old = list(db.conversations.find({"updatedAt": {"$lt": cutoff}}, {"conversationId": 1, "user": 1}))
        used = set(db.messages.distinct("files.file_id",
                                        {"conversationId": {"$nin": [c["conversationId"] for c in old]}}))
        for agent in db.agents.find({}, {"tool_resources": 1}):
            for resource in (agent.get("tool_resources") or {}).values():
                used.update((resource or {}).get("file_ids") or [])
        files = [f for f in db.files.find({"updatedAt": {"$lt": cutoff}, "context": {"$ne": "avatar"}},
                                          {"file_id": 1, "filepath": 1, "user": 1})
                 if f.get("file_id") not in used]
        ids = _oids({str(x.get("user")) for x in old + files})
        owners = {str(u["_id"]): u for u in db.users.find({"_id": {"$in": ids}}, {"username": 1, "email": 1})}
    return old, files, owners


def delete_conversations(ids: list[str]) -> int:
    """Conversations whose user is gone (nobody can ask LibreChat for them), with their messages, shared links and
    tool calls."""
    if not ids:
        return 0
    query = {"conversationId": {"$in": ids}}
    client, db = database()
    with client:
        for collection in ("messages", "sharedlinks", "toolcalls"):
            db[collection].delete_many(query)
        return db.conversations.delete_many(query).deleted_count


def existing_files(file_ids) -> set[str]:
    """Which of these files are still there."""
    if not file_ids:
        return set()
    client, db = database()
    with client:
        return {f["file_id"] for f in db.files.find({"file_id": {"$in": list(file_ids)}}, {"file_id": 1})}


def delete_transactions(cutoff) -> int:
    """The transactions (the tokens of each answer, by person and conversation) before `cutoff`."""
    client, db = database()
    with client:
        return db.transactions.delete_many({"createdAt": {"$lt": cutoff}}).deleted_count


def delete_permission_log(cutoff) -> int:
    """The entries of the register of permissions (auditlogs) before `cutoff`: in each chain, those before the first
    one that stays (by its sequence), as LibreChat's own purge does (purgeAuditLogEntries), so that the chain left has
    no holes."""
    deleted = 0
    client, db = database()
    with client:
        for key in db.auditlogs.distinct("chainKey"):
            first = db.auditlogs.find_one({"chainKey": key, "createdAt": {"$gte": cutoff}}, {"seq": 1},
                                          sort=[("seq", 1)])
            query = {"chainKey": key, "seq": {"$lt": first["seq"]}} if first else {"chainKey": key}
            deleted += db.auditlogs.delete_many(query).deleted_count
    return deleted


def delete_skill_tombstones(finished_before, now) -> int:
    """The tombstones of the deleted skills (skilldeletions) finished before `finished_before`; one in progress (with
    a claim that has not expired) is never touched."""
    client, db = database()
    with client:
        return db.skilldeletions.delete_many({
            "completedAt": {"$lt": finished_before},
            "$or": [{"claimExpiresAt": {"$exists": False}}, {"claimExpiresAt": {"$lte": now}}]}).deleted_count
