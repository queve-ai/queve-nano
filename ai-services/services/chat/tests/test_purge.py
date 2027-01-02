"""The purge of the chat (chat/purge.py; docs/operations-guide.md, 12.2), alone: what it chooses in the database of the
chat (here, in memory, with mongomock), what it asks LibreChat to delete as the owner (the fake of fakes.py) and what it
deletes itself; once a day, and again in the next pass if a pass fails; and the chat of who left a project, by the
federated identities of the double of queve. What LibreChat does with what it is asked is in tests/e2e/portal/
test_chat_purge.py; what queve runs of it, in test_in_queve_purge.py."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone as tz

import mongomock
import pytest
from bson import ObjectId
from django.utils import timezone

from chat import purge
from chat.models import Purge
from chat.integration import api, mongo

pytestmark = pytest.mark.django_db

NOW = datetime(2027, 3, 1, 3, 0, tzinfo=tz.utc)
# The call to LibreChat itself: the fake of fakes.py replaces it in every test.
ASK_LIBRECHAT = api.call
OLD, RECENT = NOW - timedelta(days=91), NOW - timedelta(days=89)


@pytest.fixture
def chat_db(monkeypatch, fake_skills_chat):
    """The database of the chat in memory; LibreChat (the fake of fakes.py) deletes in it what it says it deletes."""
    client = mongomock.MongoClient()
    db = client.LibreChat
    monkeypatch.setattr(mongo, "database", lambda: (client, db))
    asked = fake_skills_chat.call

    def call(user, method, path, ok=(200, 201), **kwargs):
        status, body = asked(user, method, path, ok=ok, **kwargs)
        if path == "/api/files":
            db.files.delete_many({"file_id": {"$in": body.get("deletedFileIds", [])}})
        return status, body

    monkeypatch.setattr(api, "call", call)
    return db


def user(db, name: str) -> str:
    return str(db.users.insert_one({"username": name, "email": f"{name}@chat.invalid"}).inserted_id)


def test_it_asks_the_owner_to_delete_what_is_old_and_keeps_the_rest(chat_db, fake_skills_chat):
    db, me, gone = chat_db, user(chat_db, "ana"), str(ObjectId())
    db.conversations.insert_many([
        {"conversationId": "old", "user": me, "updatedAt": OLD}, {"conversationId": "new", "user": me, "updatedAt": RECENT},
        {"conversationId": "orphan", "user": gone, "updatedAt": OLD}])
    db.messages.insert_many([
        {"conversationId": "old", "files": [{"file_id": "f-conv"}]}, {"conversationId": "new", "files": [{"file_id": "f-used"}]},
        {"conversationId": "orphan"}])
    db.agents.insert_one({"tool_resources": {"file_search": {"file_ids": ["f-agent"]}}})
    files = {"f-conv": OLD, "f-used": OLD, "f-unused": OLD, "f-agent": OLD, "f-recent": RECENT}
    db.files.insert_many([{"file_id": f, "user": ObjectId(me), "filepath": f"/uploads/{me}/{f}", "updatedAt": at,
                           "context": "message_attachment"} for f, at in files.items()]
                         + [{"file_id": "f-avatar", "user": ObjectId(me), "filepath": "/images/a.png", "updatedAt": OLD,
                             "context": "avatar"}])
    done = purge.purge(NOW)
    assert sorted(fake_skills_chat.purged) == [(me, "f-conv"), (me, "f-unused"), (me, "old")]
    assert ("DELETE", "/api/convos") in fake_skills_chat.calls and ("DELETE", "/api/files") in fake_skills_chat.calls
    # The conversation of a user that is gone, here, with its messages.
    assert not db.conversations.find_one({"conversationId": "orphan"}) and not db.messages.find_one({"conversationId": "orphan"})
    assert done == {"conversations": 2, "files": 2, "transactions": 0, "permissions": 0, "skill_tombstones": 0,
                    "failed": 0, "done": True}


def test_the_transactions_the_permissions_and_the_tombstones(chat_db, settings):
    db = chat_db
    settings.RETENTION_LOGS_DAYS = 30
    db.transactions.insert_many([{"createdAt": OLD, "tokenValue": -1}, {"createdAt": RECENT, "tokenValue": -1}])
    # Two chains: in the first, an entry with an older date after one that stays (clocks of two replicas) stays too.
    db.auditlogs.insert_many([
        {"chainKey": "__platform__", "seq": 1, "createdAt": OLD}, {"chainKey": "__platform__", "seq": 2, "createdAt": RECENT},
        {"chainKey": "__platform__", "seq": 3, "createdAt": OLD},
        {"chainKey": "t1", "seq": 1, "createdAt": OLD}, {"chainKey": "t1", "seq": 2, "createdAt": OLD}])
    db.skilldeletions.insert_many([
        {"skillId": 1, "completedAt": NOW - timedelta(days=31)},
        {"skillId": 2, "completedAt": NOW - timedelta(days=29)},
        {"skillId": 3},                                                                          # in progress
        {"skillId": 4, "completedAt": NOW - timedelta(days=31), "claimExpiresAt": NOW + timedelta(minutes=1)}])
    done = purge.purge(NOW)
    assert [t["createdAt"] for t in db.transactions.find()] == [RECENT.replace(tzinfo=None)]
    assert sorted((a["chainKey"], a["seq"]) for a in db.auditlogs.find()) == [("__platform__", 2), ("__platform__", 3)]
    assert sorted(s["skillId"] for s in db.skilldeletions.find()) == [2, 3, 4]
    assert (done["transactions"], done["permissions"], done["skill_tombstones"]) == (1, 3, 1)


def test_the_period_is_its_option(chat_db, monkeypatch, fake_skills_chat):
    monkeypatch.setenv("CHAT_RETENTION_DAYS", "120")
    me = user(chat_db, "ana")
    chat_db.conversations.insert_one({"conversationId": "old", "user": me, "updatedAt": OLD})
    assert purge.purge(NOW)["conversations"] == 0
    assert purge.purge(NOW, days=90)["conversations"] == 1


def test_a_pass_that_does_not_reach_for_everything_goes_on_in_the_next(chat_db, monkeypatch, fake_skills_chat):
    monkeypatch.setattr(purge, "MAX_CALLS", 2)
    me = user(chat_db, "ana")
    chat_db.conversations.insert_many([{"conversationId": f"c{n}", "user": me, "updatedAt": OLD} for n in range(3)])
    assert purge.run(NOW)["conversations"] == 2 and not Purge.objects.get().done
    chat_db.conversations.delete_many({"conversationId": {"$in": [c for _, c in fake_skills_chat.purged]}})
    assert purge.run(NOW)["conversations"] == 1 and Purge.objects.get().done


def test_once_a_day_and_again_after_a_failure(monkeypatch):
    calls = []

    def fake(now):
        calls.append(now)
        if len(calls) == 2:
            raise RuntimeError("the chat does not answer")
        return {"conversations": 1, "files": 0, "transactions": 0, "permissions": 0, "skill_tombstones": 0,
                "failed": 0, "done": True}

    monkeypatch.setattr(purge, "purge", fake)
    assert purge.run(NOW) and purge.run(NOW + timedelta(hours=1)) is None             # the same day: nothing
    with pytest.raises(RuntimeError):                                                  # the next day it fails…
        purge.run(NOW + timedelta(days=1))
    assert purge.run(NOW + timedelta(days=1, minutes=5))                               # …and is tried again
    assert len(calls) == 3 and Purge.objects.count() == 2


def test_what_the_chat_did_not_delete_is_a_failure_of_the_task(chat_db, fake_skills_chat, monkeypatch):
    from chat.integration.api import SyncError

    me = user(chat_db, "ana")
    chat_db.conversations.insert_one({"conversationId": "old", "user": me, "updatedAt": OLD})

    def refuse(*args, **kwargs):
        raise SyncError("DELETE /api/convos: 500")

    monkeypatch.setattr(api, "call", refuse)
    with pytest.raises(RuntimeError, match="1 things"):
        purge.run(NOW)
    assert not Purge.objects.exists()


def test_a_file_that_librechat_leaves_aside_is_a_failure(chat_db, monkeypatch):
    """LibreChat answers 200 with the files it deleted (deletedFileIds): one it did not delete is not counted as
    deleted, but as a failure of the task."""
    me = user(chat_db, "ana")
    chat_db.files.insert_many([{"file_id": f, "user": ObjectId(me), "filepath": f"/uploads/{me}/{f}", "updatedAt": OLD,
                                "context": "message_attachment"} for f in ("f-a", "f-b")])
    def librechat(*args, **kwargs):
        chat_db.files.delete_one({"file_id": "f-a"})
        return 200, {"deletedFileIds": ["f-a"], "failedFileIds": []}

    monkeypatch.setattr(api, "call", librechat)
    done = purge.purge(NOW)
    assert (done["files"], done["failed"]) == (1, 1)


def test_the_files_go_before_their_conversations_and_what_stays_is_a_failure(chat_db, monkeypatch):
    me = user(chat_db, "ana")
    chat_db.conversations.insert_one({"conversationId": "old", "user": me, "updatedAt": OLD})
    chat_db.messages.insert_one({"conversationId": "old", "files": [{"file_id": "f-conv"}]})
    chat_db.files.insert_one({"file_id": "f-conv", "user": ObjectId(me), "filepath": f"/uploads/{me}/f-conv",
                              "updatedAt": OLD, "context": "message_attachment"})
    asked = []

    def librechat(owner, method, path, ok=(200, 201), **kwargs):
        asked.append(path)
        if path == "/api/files":      # it says so, but the record stays
            return 200, {"deletedFileIds": ["f-conv"], "failedFileIds": []}
        return 201, {}

    monkeypatch.setattr(api, "call", librechat)
    done = purge.purge(NOW)
    assert asked == ["/api/files", "/api/convos"]
    assert (done["files"], done["conversations"], done["failed"]) == (0, 1, 1)


def test_librechat_is_asked_as_a_browser(monkeypatch):
    """Without the User-Agent of a browser, LibreChat answers DELETE /api/files with a 200 and an event of error."""
    import httpx

    monkeypatch.setenv("CHAT_JWT_SECRET", "secret")
    monkeypatch.setenv("CHAT_INTERNAL_URL", "http://chat:3080")
    sent = {}

    def request(method, url, headers=None, **kwargs):
        sent.update(headers)
        return httpx.Response(200, json={"deletedFileIds": [], "failedFileIds": []})

    monkeypatch.setattr(api, "token", lambda user: "t")
    monkeypatch.setattr(httpx, "request", request)
    assert ASK_LIBRECHAT({"_id": "u"}, "DELETE", "/api/files", ok=(200,), json={"files": []})[0] == 200
    assert sent["User-Agent"].startswith("Mozilla/5.0") and sent["Authorization"] == "Bearer t"


# -- The chat of who left a project (purge.left_members) ---------------------------------------------------------------

def test_the_chat_of_who_left_goes_after_its_period_unless_they_come_back(queve, fake_chat, settings):
    from chat.sdk import service

    settings.RETENTION_LEFT_MEMBER_DAYS = 30
    queve.open_project("0000000301", "Física I")
    queve.join("kc-ana", "0000000301", name="Ana")
    who = service.identities.identity("0000000301", "kc-ana")
    fake_chat.enter(who.identity)
    queve.leave("kc-ana", "0000000301")
    assert queve.emit("member.removed", "0000000301", {"subject": "kc-ana"})[0] == 200
    assert purge.left_members(timezone.now() + timedelta(days=29)) == 0
    # Back before the period: their chat stays.
    queve.join("kc-ana", "0000000301")
    assert purge.left_members(timezone.now() + timedelta(days=31)) == 0
    # Out again, for good: their user of the chat goes, with everything it has there. If the chat does not answer,
    # the identity stays and the task fails, to be tried again.
    queve.leave("kc-ana", "0000000301")
    fake_chat.down = True
    with pytest.raises(Exception, match="does not answer"):
        purge.left_members(timezone.now() + timedelta(days=31))
    fake_chat.down = False
    assert purge.left_members(timezone.now() + timedelta(days=31)) == 1
    assert who.identity in fake_chat.deleted and ("0000000301", "kc-ana") not in queve.identities


# -- The account of a person that was deleted (hooks.person_deleted) ------------------------------------------------------

def test_what_the_chat_keeps_of_a_person_whose_account_was_deleted_goes(queve, fake_chat):
    """By the administration of Django, without the hook of the inactive person: their identities went with the account, and
    the chat knows only those with a key of the agents API."""
    from queve_service.ids import rows_of_person

    from chat.models import AgentsKey, LastChat

    queve.open_project("0000000301", "Física I")
    for person, identity in (("kc-ana", "id-ana"), ("kc-luis", "id-luis")):
        fake_chat.enter(identity)
        queve.join(person, "0000000301")
        AgentsKey.objects.create(subject=identity, project_id="0000000301", person=person, key="k")
        LastChat.objects.create(person=person, project_id="0000000301")
    # If LibreChat does not answer, queve gives the event again: nothing is lost.
    fake_chat.down = True
    assert queve.emit("person.deleted", "", {"subject": "kc-ana", "person": 7}, id="e1")[0] >= 500
    assert rows_of_person("chat", "kc-ana") == 2
    fake_chat.down = False
    for _ in range(2):
        assert queve.emit("person.deleted", "", {"subject": "kc-ana", "person": 7})[0] == 200
    assert "id-ana" in fake_chat.deleted and "id-luis" not in fake_chat.deleted
    assert rows_of_person("chat", "kc-ana") == 0 and rows_of_person("chat", "kc-luis") == 2
