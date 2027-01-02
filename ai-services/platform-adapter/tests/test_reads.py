"""What a service reads of the projects and the people that it has met (reads.py, directory.py), against the document of the public API,
and the signed links."""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
import yaml
from jsonschema import Draft202012Validator

import adapter
import sources
from behind import SUBJECT
from people import OTHER
from running import SERVICE, here, settings

DOCUMENT = yaml.safe_load((Path(__file__).resolve().parents[2] / "config/api/queve-v1.yaml").read_text(encoding="utf-8"))
EVA = sources.Who(SUBJECT, "9msprd96e2", "Eva Ruiz", "eva@example.org", "humanities", "Humanidades", owner=True, ref="humanities", uid="one")
BRUNO = replace(EVA, subject=OTHER, name="Bruno", email="bruno@example.org", owner=False)
PATH = "/api/queve/v1/experts/1/pdf"


class Two:
    """Who pays: Eva and Bruno, in the projects where they are now."""

    def __init__(self):
        self.there = {(who.subject, who.project): who for who in (EVA, BRUNO)}

    def who(self, subject, project):
        if found := self.there.get((subject, project)):
            return found
        raise adapter.QueveError(404, "Ese proyecto no es tuyo.", "project_not_found")

    def renewed(self, *args):
        return ""


@pytest.fixture
def platform(tmp_path):
    environ = settings(tmp_path)
    config, client = adapter.load(environ, here={SERVICE: {"notes": {"uses": ["chat"]}, "albums": {"uses": ["images"]}}, "other": {"other": {"uses": ["chat"]}}}), httpx.Client()
    made = adapter.Adapter(config, adapter.source_of(environ, config, client), client, Two(), origin="https://services.example")
    yield made
    made.close()


def page(platform, who=EVA, service=SERVICE):
    token, _ = platform.page_token(who.subject, who.project, service)
    return here(platform).connection(service).context(method="GET", path=PATH, headers={"authorization": f"Bearer {token}"}, project=who.project,
                                                      delegate=True)


def status(function) -> tuple[int, str]:
    with pytest.raises(adapter.QueveError) as e:
        function()
    return e.value.status, e.value.code


def wrong(path: str, body: dict, *but: str) -> list[str]:
    """What of an answer is out of the document, but the fields that no platform behind the adapter knows (`but`)."""
    answer = DOCUMENT["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    found = Draft202012Validator({**answer, "components": DOCUMENT["components"]}).iter_errors(body)
    return [f"{e.json_path}: {e.message} {[c.message for c in e.context or ()]}" for e in found if not any(f"'{name}' is a required" in e.message for name in but)]


def test_the_process_sees_only_where_the_service_has_been(platform):
    mine, other = here(platform).connection().api(), here(platform).connection("other").api()
    assert mine.projects([EVA.project]) == {} and status(lambda: mine.project(EVA.project)) == (404, "not_found")
    page(platform), page(platform, BRUNO)
    mine.connection.cache.clear()
    found = mine.project("humanities")
    assert found == mine.projects([EVA.project], status="active", in_force="true")[EVA.project]
    assert (found.id, found.name, found.status, found.effective.services) == (EVA.project, "Humanidades", "active", ("albums", "notes", "other"))
    assert mine.projects([EVA.project], status="closed") == {}
    assert [(m["subject"], m["role"]) for m in mine.members(EVA.project)] == [(OTHER, "member"), (SUBJECT, "owner")]
    assert [m["subject"] for m in mine.members(EVA.project, role="owner")] == [SUBJECT]
    assert mine.member(EVA.project, OTHER)["permissions"] == {"view": True, "manage": False, "create": []}
    assert mine.member(EVA.project, "nobody") is None
    assert {k: v.name for k, v in mine.people([SUBJECT, OTHER, "nobody"]).items()} == {SUBJECT: "Eva Ruiz", OTHER: "Bruno"}
    assert other.projects([EVA.project]) == {} == other.people([SUBJECT]) and status(lambda: other.members(EVA.project)) == (404, "not_found")


def test_a_person_sees_their_project_and_no_other_person(platform):
    api = page(platform, BRUNO).api
    assert api.project(EVA.project).name == "Humanidades" and api.my_projects()[0]["role"] == "member"
    platform.note(SERVICE, replace(EVA, project="0000000009", uid="two", address="physics", ref="physics"))
    assert status(lambda: api.project("physics")) == (404, "not_found") and list(api.projects(["0000000009", EVA.project])) == [EVA.project]
    for ask in (lambda: api.members(EVA.project), lambda: api.member(EVA.project, SUBJECT), lambda: api.people([SUBJECT])):
        assert status(ask) == (403, "forbidden")


def test_the_answers_are_those_of_the_document(platform):
    api = page(platform).api
    process = here(platform).connection().api()
    assert not wrong("/projects/{project}", api.get(f"/projects/{EVA.project}"))
    assert not wrong("/me/projects", api.get("/me/projects"))
    assert not wrong("/people", process.get("/people", {"subject": [SUBJECT]}))
    unknown = ("limit_week", "limit_5h", "source", "active_keys", "created_at", "keys", "shared", "questions_per_credit")
    assert not wrong("/projects/{project}/members", process.get(f"/projects/{EVA.project}/members"), *unknown)


def test_a_name_is_of_whoever_has_it_last(platform):
    page(platform)
    platform.note(SERVICE, replace(EVA, project="0000000009", uid="two"))
    api = here(platform).connection().api()
    assert api.project("humanities").id == "0000000009" and api.project(EVA.project).address is None


def test_who_leaves_a_project_and_what_they_made(platform):
    page(platform), page(platform, BRUNO)
    assert platform.directory.left(OTHER, []) == [EVA.project] and platform.directory.left(OTHER, []) == []
    api = here(platform).connection().api()
    assert [m["subject"] for m in api.members(EVA.project)] == [SUBJECT] and api.people([OTHER])[OTHER].name == "Bruno"
    assert platform.directory.saw(BRUNO) == (True, True) and platform.directory.saw(BRUNO) == (False, False)


def opened(platform, link: str, service=SERVICE):
    path, _, access = link.partition("?access=")
    return here(platform).connection(service).context(method="GET", path=path, project=EVA.project, access=access, delegate=False)


def test_a_link_opens_one_file_for_one_person(platform):
    ctx = page(platform, BRUNO)
    link = ctx.api.link(PATH)
    assert link.startswith(f"{PATH}?access=qpl1.") and ctx.api.link(PATH) == link
    found = opened(platform, link)
    assert (found.via, found.person.subject, found.project.id) == ("link", OTHER, EVA.project)
    for other in (link.replace("/1/pdf", "/2/pdf"), link[:-4] + "AAAA", f"{PATH}?access={ctx.token}"):
        assert status(lambda other=other: opened(platform, other)) == (401, "invalid_token")
    assert status(lambda: opened(platform, link, "other")) == (401, "invalid_token")
    del platform.payers.there[OTHER, EVA.project]
    assert status(lambda: opened(platform, link)) == (404, "project_not_found")


def test_a_link_ends_and_is_only_asked_by_a_page(platform, monkeypatch):
    ctx = page(platform)
    soon = ctx.api.link(PATH, until=time.time() + 60)
    assert opened(platform, soon).via == "link"
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 61)
    assert status(lambda: opened(platform, soon)) == (401, "invalid_token")
    monkeypatch.undo()
    assert status(lambda: page(platform).api.link("https://elsewhere.example/")) == (400, "invalid_path")
    program = platform.vault.token({"service": SERVICE, "project": EVA.project, "subject": SUBJECT, "key": "sk-x", "page": False})[0]
    assert status(lambda: here(platform).connection().api(program).link(PATH)) == (403, "context_only")
