import subprocess
import time
from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from .conftest import MODEL, Keycloak, Stack, chat

Json = dict[str, Any]


def team(admin: httpx2.Client, name: str) -> Json:
    answer = admin.get("/team/info", params={"team_id": name}).raise_for_status()
    found: Json = answer.json()
    return found


def query(stack: Stack, text: str) -> list[list[str]]:
    run = ("exec", "-T", "postgres", "psql", "-U", "nano", "-d", "nano", "-Atc", text)
    return [line.split("|") for line in stack.compose(*run).splitlines()]


def places(stack: Stack, name: str) -> dict[str, str]:
    """The people of a project, with their role."""
    rows = query(stack, f"SELECT person, role FROM places WHERE project = '{name}'")  # noqa: S608
    return {row[0]: row[1] for row in rows}


def period(admin: httpx2.Client, project: str, person: str) -> str | None:
    """How often their spend starts again from zero. There is no limit."""
    answer = admin.get("/customer/info", params={"end_user_id": f"{project}:{person}"})
    budget: Json = answer.raise_for_status().json()["litellm_budget_table"]
    assert budget["max_budget"] is None
    found: str | None = budget["budget_duration"]
    return found


def key(admin: httpx2.Client, person: str, project: str) -> str:
    answer = admin.post("/key/generate", json={"user_id": person, "team_id": project})
    return str(answer.raise_for_status().json()["key"])


def works(public: httpx2.Client, secret: str) -> bool:
    status = chat(public, secret, "Hello").status_code
    assert status in {200, 401}
    return status == 200


def test_create(
    stack: Stack, admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    owner = keycloak.person(f"owner-{name}")
    nano("projects", "create", name, "--name", "One project", "--budget", "20", "--model", MODEL,
         "--label", "physics", "--owner", f"owner-{name}@example.org")  # fmt: skip
    found = team(admin, name)
    info = found["team_info"]
    assert (info["team_alias"], info["max_budget"], info["budget_duration"]) == (
        "One project", 20, "7d",
    )  # fmt: skip
    assert info["models"] == [MODEL]
    assert info["metadata"]["labels"] == ["physics"]
    assert places(stack, name) == {owner: "owner"}
    assert period(admin, name, owner) == "7d"
    assert found["team_info"]["budget_reset_at"]

    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("projects", "create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    assert "already exists" in error.value.stderr


def test_owner_who_cannot_use_the_platform(
    admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    keycloak.person(f"owner-{name}")
    options = ("projects", "create", name, "--budget", "20", "--owner")
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano(*options, "alice")
    assert "not an email" in error.value.stderr
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano(*options, f"nobody-{name}@example.org", ALLOWED_EMAIL_DOMAINS="example.com")
    assert "domain" in error.value.stderr
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano(*options, f"owner-{name}@example.org", ALLOWED_EMAIL_DOMAINS="example.com")
    assert "domain" in error.value.stderr
    assert admin.get("/team/info", params={"team_id": name}).status_code == 404


def test_owners_who_have_not_signed_in_yet(
    stack: Stack, admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    owner = keycloak.person(f"owner-{name}")
    addresses = [f"{who}-{name}@example.org" for who in ("owner", "Ann", "bea")]
    options = [part for address in addresses for part in ("--owner", address)]
    said = nano("projects", "create", name, "--budget", "20", "--label", "physics", *options)
    assert f"ann-{name}@example.org" in said
    assert f"owner-{name}@example.org" not in said
    assert places(stack, name) == {owner: "owner"}
    # They sign in for the first time, both before the next check.
    ann, bea = keycloak.person(f"ann-{name}"), keycloak.person(f"bea-{name}")
    nano("people", "check")
    assert places(stack, name) == dict.fromkeys((owner, ann, bea), "owner")
    assert team(admin, name)["team_info"]["metadata"]["labels"] == ["physics"]


def test_the_administrator_changes_the_roles(
    stack: Stack, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    owner, ann = (keycloak.person(f"{who}-{name}") for who in ("owner", "ann"))
    emails = {who: f"{who}-{name}@example.org" for who in ("owner", "ann", "new")}
    nano("projects", "create", name, "--budget", "20", "--owner", emails["owner"])
    nano("projects", "role", name, emails["ann"], "consumer")
    assert places(stack, name) == {owner: "owner", ann: "consumer"}
    assert "first time" in nano("projects", "role", name, emails["new"], "editor")
    said = nano("projects", "people", name)
    assert f"{emails['ann']}\tconsumer\t0.00\tno limit" in said
    assert f"{emails['new']}\teditor\tinvited" in said

    for change in (("remove", name, emails["owner"]), ("role", name, emails["owner"], "editor")):
        with pytest.raises(subprocess.CalledProcessError) as error:
            nano("projects", *change)
        assert "only owner" in error.value.stderr
    nano("projects", "role", name, emails["ann"], "owner")
    nano("projects", "remove", name, emails["owner"])
    nano("projects", "remove", name, emails["new"])
    assert places(stack, name) == {ann: "owner"}
    assert emails["new"] not in nano("projects", "people", name)
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("projects", "people", f"personal-{ann}")
    assert "no shared project" in error.value.stderr


def test_life_of_a_member(
    admin: httpx2.Client,
    public: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    keycloak.person(f"owner-{name}")
    ann = keycloak.person(f"ann-{name}")
    nano("projects", "create", name, "--budget", "20", "--owner", f"owner-{name}@example.org",
         "--owner", f"ann-{name}@example.org")  # fmt: skip
    assert period(admin, name, ann) == "7d"
    secret, blocked = key(admin, ann, name), key(admin, ann, name)
    without_project = admin.post("/key/generate", json={"user_id": ann}).json()["key"]
    admin.post("/key/block", json={"key": blocked}).raise_for_status()
    nano("people", "check")
    assert works(public, secret)

    keycloak.enable(ann, enabled=False)
    nano("people", "check")
    assert not works(public, secret)
    assert not works(public, without_project)
    keycloak.enable(ann, enabled=True)
    nano("people", "check")
    assert works(public, secret)
    assert not works(public, blocked), "an administrator had blocked it"

    nano("people", "check", ALLOWED_EMAIL_DOMAINS="example.com, example.net")
    assert not works(public, secret)
    nano("people", "check", ALLOWED_EMAIL_DOMAINS="Example.org")
    assert works(public, secret)

    keycloak.admin.delete(f"users/{ann}").raise_for_status()
    nano("people", "check")
    assert not works(public, without_project)


def test_does_not_touch_other_users(
    admin: httpx2.Client, public: httpx2.Client, name: str, nano: Callable[..., str]
) -> None:
    """An administrator can have users that are not people, for example for a service."""
    admin.post("/user/new", json={"user_id": name, "auto_create_key": False}).raise_for_status()
    secret = admin.post("/key/generate", json={"user_id": name}).json()["key"]
    nano("people", "check")
    assert works(public, secret)


def test_personal_project(
    admin: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    ann, ben = keycloak.person(f"ann-{name}"), keycloak.person(f"ben-{name}")
    nano("people", "check")
    info = team(admin, f"personal-{ann}")["team_info"]
    assert (info["max_budget"], info["budget_duration"]) == (5, "7d")
    people = info["members_with_roles"]
    assert {person["user_id"] for person in people} - {"default_user_id"} == {ann}
    # Who has a budget of their own keeps it when the default changes.
    special = {"team_id": f"personal-{ben}", "max_budget": 30}
    admin.post("/team/update", json=special).raise_for_status()
    nano("people", "check", PERSONAL_BUDGET="8")
    assert team(admin, f"personal-{ann}")["team_info"]["max_budget"] == 8
    assert team(admin, f"personal-{ben}")["team_info"]["max_budget"] == 30
    nano("people", "check")
    assert team(admin, f"personal-{ann}")["team_info"]["max_budget"] == 5


def test_without_chat(  # noqa: PLR0913, PLR0917
    stack: Stack,
    admin: httpx2.Client,
    public: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    """The personal project does not need the chat, which can also be added later."""
    ann = keycloak.person(f"ann-{name}")
    nano("projects", "create", name, "--budget", "20", "--owner", f"ann-{name}@example.org",
         CHAT_PERSON_SECRET="")  # fmt: skip
    chat_key = f"sk-{stack.secrets['CHAT_PERSON_SECRET']}-{ann}"
    assert works(public, key(admin, ann, f"personal-{ann}"))
    assert not works(public, chat_key)
    nano("people", "check")
    assert works(public, chat_key)


def test_identity_service_without_an_answer(
    admin: httpx2.Client,
    public: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    ann = keycloak.person(f"ann-{name}")
    admin.post("/user/new", json={"user_id": ann, "auto_create_key": False}).raise_for_status()
    secret = admin.post("/key/generate", json={"user_id": ann}).json()["key"]
    nano("people", "check")
    with pytest.raises(subprocess.CalledProcessError):
        nano("people", "check", IDENTITY_URL="http://127.0.0.1:1")
    assert works(public, secret)


def test_account_of_nano_only_reads_people(keycloak: Keycloak, name: str) -> None:
    ann = keycloak.person(f"ann-{name}")
    nano = keycloak.connect(
        "nano", grant_type="client_credentials", client_id="nano", client_secret=keycloak.secret
    )
    with nano:
        assert nano.get(f"users/{ann}").status_code == 200
        assert nano.put(f"users/{ann}", json={"enabled": False}).status_code == 403
        assert nano.post("users", json={"username": f"new-{name}"}).status_code == 403
        assert nano.post("groups", json={"name": name}).status_code == 403
        assert nano.get("clients").status_code == 403


def test_worker_checks_the_people(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, keycloak: Keycloak, name: str
) -> None:
    ann = keycloak.person(f"ann-{name}")
    admin.post("/user/new", json={"user_id": ann, "auto_create_key": False}).raise_for_status()
    secret = admin.post("/key/generate", json={"user_id": ann}).json()["key"]
    keycloak.enable(ann, enabled=False)
    stack.compose("restart", "web")  # it checks at the start, and then periodically
    deadline = time.monotonic() + 30
    while works(public, secret):
        assert time.monotonic() < deadline
        time.sleep(0.5)
