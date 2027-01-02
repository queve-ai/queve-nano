"""The decision that the portal gives the door (queve_common.decision): one type, which who writes it and who reads it share, and
what the door does with that of a portal of another version."""

from __future__ import annotations

import dataclasses

import pytest

from queve_common.decision import (
    NOBODY, UNREAD, Answer, Budget, Data, Decision, Deprecation, Limits, ServedBy, _fields, problems,
)

ALLOWED = {
    "allow": True, "managed": True, "message": "", "retry_after": 0, "status": 200, "reason": "", "project": "fisica",
    "person": "kc-ana", "priority": "medium", "mode": "interactive", "prices": 3, "limits": {"rpm": 60, "tpm": None, "per": "api_key"},
    "served": False, "serve": "exact:fp8@own", "says": "exact:fp8", "own_only": True, "fallback_serve": "exact:fp8@own", "queue": "llm",
    "price_item": "llm-chat", "data": {"project": "p7", "sensitivity": "internal"}, "budget": {"max": 50.0, "spent": 1.5},
    "deprecation": {"at": 1700000000, "sunset": None}, "lane": "interactive", "ttl": 60, "fallback_ttl": 3600, "ticket": "a.b"}


def test_the_door_reads_all_that_the_portal_says():
    """A field that is added to what is written, and not to what is read (or the other way round), is noticed here."""
    assert _fields(Answer).keys() - UNREAD == {f.name for f in dataclasses.fields(Decision)}
    assert UNREAD < _fields(Answer).keys()
    for name, read in (("limits", Limits), ("data", Data), ("deprecation", Deprecation), ("budget", Budget), ("served_by", ServedBy)):
        kind = _fields(Answer)[name][0]
        assert _fields(kind).keys() == {f.name for f in dataclasses.fields(read)}, name


def test_an_answer_is_read_with_its_types():
    assert problems(ALLOWED) == []
    read = Decision.read(ALLOWED)
    assert read.allow and read.limits == Limits(60, None, "api_key") and read.data == Data("p7", "internal")
    assert read.budget == Budget(50.0, 1.5) and read.deprecation == Deprecation(1700000000, None)
    assert (read.serve, read.says, read.own_only, read.queue, read.price_item) == ("exact:fp8@own", "exact:fp8", True, "llm", "llm-chat")
    assert not read.in_job and read.price_factor == 1.0
    job = Decision.read({**ALLOWED, "job": "j1", "lane": "very_low", "price_factor": 0.5})
    assert job.in_job and job.price_factor == 0.5
    # A factor out of a job is not one: the interactive price.
    assert Decision.read({**ALLOWED, "price_factor": 0.5}).price_factor == 1.0


def test_that_of_a_newer_portal():
    """Fields that this door does not know, at any level: as if they were not there."""
    newer = {**ALLOWED, "colour": "blue", "limits": {**ALLOWED["limits"], "daily": 5}, "data": {**ALLOWED["data"], "since": [1]},
             "budget": {**ALLOWED["budget"], "week": {}}, "deprecation": {**ALLOWED["deprecation"], "why": "old"}}
    assert Decision.read(newer) == Decision.read(ALLOWED)
    refused = {"allow": False, "reason": "refused", "status": 403, "message": "No.", "retry_after": None}
    assert Decision.read({**refused, "appeal": "https://example.org"}) == Decision.read(refused)


@pytest.mark.parametrize("name", sorted(ALLOWED))
def test_that_of_an_older_portal(name):
    """Without one of its fields: its default, and the rest as it is."""
    older = {k: v for k, v in ALLOWED.items() if k != name}
    if name in UNREAD:
        assert Decision.read(older) == Decision.read(ALLOWED)
    else:
        default = getattr(Decision(), name)
        assert Decision.read(older) == dataclasses.replace(Decision.read(ALLOWED), **{name: default})


def test_what_a_missing_field_means():
    nothing = Decision.read({})
    assert nothing == Decision()
    assert nothing.allow and nothing.limits is None and nothing.data == NOBODY and nothing.fallback_ttl == 0
    assert not nothing.own_only and not nothing.served and nothing.served_by is None
    # Not to say its queue is not to say that it has none.
    assert nothing.queue is None and Decision.read({"queue": None}).queue == ""
    # Nor is it the same not to say when to come back and to say that it is no use.
    # A refusal is an error, whatever its status says.
    assert Decision.read({"allow": 1, "status": 200}).status is None and Decision.read({"allow": False, "status": 403}).status == 403
    assert nothing.retry_after == 60 and Decision.read({"retry_after": None}).retry_after is None


@pytest.mark.parametrize("wrong", [None, "yes", 7, -1, 1.5, True, [], ["a"], {}, {"url": 3}])
def test_a_value_of_another_type_is_never_a_permission_nor_a_failure(wrong):
    for name in _fields(Answer):
        read = Decision.read({**ALLOWED, name: wrong})
        assert name in UNREAD or isinstance(read, Decision)
        assert read.allow is (name != "allow" or wrong is True)
        if name == "data":
            assert read.data == NOBODY
        if name == "served_by":
            assert read.served_by is None


def test_a_place_of_a_service_is_an_address_and_a_token():
    assert Decision.read({"served_by": {"url": "http://s:8000/x/", "token": "t"}}).served_by == ServedBy("http://s:8000/x", "t")
    for wrong in ({"url": "file:///etc", "token": "t"}, {"url": "http://s", "token": ""}, {"url": "http://s"}):
        assert Decision.read({"served_by": wrong}).served_by is None


def test_what_who_writes_it_has_wrong():
    assert problems({}) == ["allow: missing"]
    assert problems({"allow": True, "own_onyl": True}) == ["own_onyl: not a field of Answer"]
    assert problems({"allow": 1}) == ["allow: 1"] and problems({"allow": True, "status": True}) == ["status: True"]
    assert problems({"allow": True, "limits": {"rpm": 1, "per": "api_key"}}) == ["limits: {'rpm': 1, 'per': 'api_key'}"]
    assert problems({"allow": True, "price_factor": 1, "prices": None}) == []
