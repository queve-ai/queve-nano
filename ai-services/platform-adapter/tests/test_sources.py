"""The source that asks who the person of a key is: queve-nano."""

from __future__ import annotations

import re

import httpx
import pytest
from queve_service import addresses
from queve_service.errors import QueveError, Unavailable

import adapter
import sources
from behind import KEY, SUBJECT, TEAM, Platform
from running import context, here, settings


@pytest.fixture
def platform():
    return Platform()


def who(platform: Platform, credential: str = KEY) -> sources.Who:
    with httpx.Client(transport=httpx.MockTransport(platform)) as client:
        return sources.Nano(client, "http://litellm/api/v1").who(credential)


def test_a_person_and_their_project(platform):
    found = who(platform)
    # queve-nano does not say the name of the person to a program.
    assert (found.subject, found.name, found.email) == (SUBJECT, "", "")
    assert (found.address, found.project_name, found.owner, found.personal) == (TEAM, "Humanidades", True, False)
    assert re.fullmatch(addresses.ID_PATTERN, found.project) and found.project == sources.project_id(TEAM) != sources.project_id("other")
    assert found.key == KEY and KEY not in repr(found)
    assert platform.asked == [("/api/v1/key", KEY)]                             # with the key of the person, never with another one


@pytest.mark.parametrize("openai, own", [
    ("http://litellm:4000/v1", "http://litellm:4000/api/v1"),
    ("https://ai.example.org/v1", "https://ai.example.org/api/v1"),                         # until 0.9
    ("https://ai.example.org/api/openai/v1", "https://ai.example.org/api/queve/v1")])       # from 0.10.0
def test_where_its_own_api_is(openai, own):
    assert sources.own_api(openai) == own


def test_the_patterns_are_those_of_the_sdk():
    assert (sources.ID_PATTERN, sources.NAME_PATTERN) == (addresses.ID_PATTERN, addresses.NAME_PATTERN)


def test_a_member_and_a_personal_project(platform):
    platform.team = {"team_alias": None, "metadata": None}
    platform.keys[KEY]["team_id"] = f"personal-{SUBJECT}"
    found = who(platform)
    assert found.owner and found.personal and found.project_name == "Proyecto personal"


@pytest.mark.parametrize("person", [None, "default_user_id", "admin", f"{SUBJECT}x"])
def test_a_key_without_a_person_is_only_itself(platform, person):
    platform.keys["sk-of-a-program"] = {"user_id": person, "team_id": TEAM}
    platform.team["metadata"]["owners"].append(person)
    platform.keys["sk-of-another"] = {"user_id": person, "team_id": None}
    found, other = who(platform, "sk-of-a-program"), who(platform, "sk-of-another")
    assert found.subject.startswith("key:") and not sources.SUBJECT.fullmatch(found.subject) and not found.owner
    assert found.project == who(platform).project and found.subject == who(platform, "sk-of-a-program").subject != other.subject
    # Without a project, one that is only of the key.
    assert other.project not in (found.project, sources.project_id("")) and re.fullmatch(addresses.ID_PATTERN, other.project)
    assert "sk-of" not in repr((found, other))


@pytest.mark.parametrize("said, manages", [
    ({"role": "owner"}, True), ({"role": "editor"}, True), ({"role": "consumer"}, False), ({"role": None}, False),      # from 0.12
    ({"role": "consumer", "owner": True}, False),                                               # the role counts, if both are said
    ({"owner": True}, True), ({"owner": False}, False), ({}, False)])                           # until 0.11; its /key from 0.12
def test_who_manages_in_a_project(said, manages):
    project = {"id": "humanities", "uid": "u", "name": "Humanidades", "personal": False, **said}
    assert sources.in_nano(SUBJECT, project).owner is manages
    assert sources.in_nano(SUBJECT, {**project, "personal": True}).owner


def test_a_project_that_is_made_again_is_another_one(platform):
    before = who(platform)
    platform.team["uid"] = "another"
    after = who(platform)
    assert before.address == after.address == TEAM and before.project != after.project


def test_a_platform_that_does_not_say_whose_a_key_is(platform, monkeypatch):
    monkeypatch.setattr(platform, "says", lambda key: {})
    with pytest.raises(QueveError) as e:
        who(platform)
    assert (e.value.status, e.value.code) == (501, "not_implemented")


@pytest.mark.parametrize("change, status", [(lambda p: p.keys.clear(), 401), (lambda p: setattr(p, "enabled", False), 401),
                                            (lambda p: p.down.add("litellm"), 503)])
def test_a_key_that_does_not_count_or_is_not_known(platform, change, status):
    change(platform)
    with pytest.raises(QueveError) as e:
        who(platform)
    assert e.value.status == status


def test_what_is_not_a_key_is_not_asked(platform):
    with pytest.raises(QueveError):
        who(platform, "eyJhbGciOiJub25lIn0.e30.")
    assert not platform.asked


@pytest.fixture
def conn(platform, tmp_path):
    environ = settings(tmp_path, "http://litellm/v1", ADAPTER_SOURCE="nano")
    config = adapter.load(environ)
    client = httpx.Client(transport=httpx.MockTransport(platform))
    return here(adapter.Adapter(config, adapter.source_of(environ, config, client), client)).connection()


def test_the_models_are_paid_with_the_key_of_the_person(platform, conn):
    ctx = context(conn, KEY)
    assert ctx.person.subject == SUBJECT and ctx.project.address == TEAM
    assert ctx.models.chat([{"role": "user", "content": "Hola"}]) == "Hola, Eva"
    assert platform.asked[-1] == ("/v1/chat/completions", KEY)
    platform.keys[KEY]["spent"] = True                                          # LiteLLM applies the limit, and it is said
    with pytest.raises(QueveError) as e:
        ctx.models.chat([{"role": "user", "content": "Hola"}])
    assert (e.value.status, e.value.type) == (422, "budget_exceeded")


def test_a_key_that_is_revoked_stops_counting_at_once(platform, conn):
    context(conn, KEY)
    platform.keys.clear()
    with pytest.raises(QueveError) as e:
        context(conn, KEY)
    assert e.value.status == 401


def test_a_project_with_sensitive_data_is_refused(platform, conn):
    platform.team["metadata"]["trusted_nodes"] = True
    with pytest.raises(QueveError) as e:
        context(conn, KEY)
    assert (e.value.status, e.value.code) == (403, "confidential_project")


def test_a_platform_that_fails_does_not_say_that_the_key_is_wrong(platform, conn):
    platform.down.add("litellm")
    with pytest.raises(Unavailable):
        context(conn, KEY)
