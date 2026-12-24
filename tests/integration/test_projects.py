import subprocess
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest

from .conftest import MODEL, Stack, chat

Json = dict[str, Any]


class Keycloak:
    """What an administrator does in the console."""

    def __init__(self, stack: Stack) -> None:
        self.url = stack.url("keycloak", 8080) + "/auth"
        self.secret = stack.secrets["NANO_CLIENT_SECRET"]
        password = stack.secrets["KEYCLOAK_ADMIN_PASSWORD"]
        self.admin = self.connect(
            "master", grant_type="password", client_id="admin-cli", username="admin",
            password=password,
        )  # fmt: skip

    def connect(self, realm: str, **credentials: str) -> httpx2.Client:
        path = f"{self.url}/realms/{realm}/protocol/openid-connect/token"
        token = httpx2.post(path, data=credentials).raise_for_status().json()["access_token"]
        return httpx2.Client(
            base_url=f"{self.url}/admin/realms/nano/", headers={"Authorization": f"Bearer {token}"}
        )

    def person(self, name: str, domain: str = "example.org") -> str:
        body = {"username": name, "email": f"{name}@{domain}", "enabled": True}
        answer = self.admin.post("users", json=body).raise_for_status()
        return str(answer.headers["Location"].rpartition("/")[2])

    def group(self, path: str) -> str:
        return str(self.admin.get(f"group-by-path/projects/{path}").raise_for_status().json()["id"])

    def join(self, person: str, project: str) -> None:
        path = f"users/{person}/groups/{self.group(project)}"
        self.admin.put(path, json={}).raise_for_status()

    def leave(self, person: str, project: str) -> None:
        self.admin.delete(f"users/{person}/groups/{self.group(project)}").raise_for_status()

    def enable(self, person: str, *, enabled: bool) -> None:
        self.admin.put(f"users/{person}", json={"enabled": enabled}).raise_for_status()


@pytest.fixture
def keycloak(stack: Stack) -> Iterator[Keycloak]:
    client = Keycloak(stack)  # its token only lasts a minute
    yield client
    client.admin.close()


@pytest.fixture
def name() -> str:
    return f"p{time.time_ns()}"


@pytest.fixture
def nano(stack: Stack) -> Callable[..., str]:
    def run(*args: str, **options: str) -> str:
        variables = [word for key, value in options.items() for word in ("-e", f"{key}={value}")]
        return stack.compose("exec", "-T", *variables, "nano", "nano", "projects", *args)

    return run


def team(admin: httpx2.Client, name: str) -> Json:
    answer = admin.get("/team/info", params={"team_id": name}).raise_for_status()
    found: Json = answer.json()
    return found


def members(admin: httpx2.Client, name: str) -> set[str]:
    people = team(admin, name)["team_info"]["members_with_roles"]
    return {person["user_id"] for person in people} - {"default_user_id"}


def key(admin: httpx2.Client, person: str, project: str) -> str:
    answer = admin.post("/key/generate", json={"user_id": person, "team_id": project})
    return str(answer.raise_for_status().json()["key"])


def works(public: httpx2.Client, secret: str) -> bool:
    status = chat(public, secret, "Hello").status_code
    assert status in {200, 401}
    return status == 200


def test_create(
    admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    owner = keycloak.person(f"owner-{name}")
    nano("create", name, "--name", "One project", "--budget", "20", "--model", MODEL,
         "--label", "physics", "--owner", f"owner-{name}@example.org")  # fmt: skip
    found = team(admin, name)
    info = found["team_info"]
    assert (info["team_alias"], info["max_budget"], info["budget_duration"]) == (
        "One project", 20, "7d",
    )  # fmt: skip
    assert info["models"] == [MODEL]
    assert info["metadata"]["labels"] == ["physics"]
    assert members(admin, name) == {owner}
    budgets = {row["user_id"]: row["litellm_budget_table"] for row in found["team_memberships"]}
    assert budgets[owner]["max_budget"] is None
    assert budgets[owner]["budget_duration"] == "7d"

    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    assert "already exists" in error.value.stderr


def test_unknown_owner(keycloak: Keycloak, name: str, nano: Callable[..., str]) -> None:
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("create", name, "--budget", "20", "--owner", f"nobody-{name}@example.org")
    assert "sign in" in error.value.stderr
    assert keycloak.admin.get(f"group-by-path/projects/{name}").status_code == 404


def test_life_of_a_member(
    admin: httpx2.Client,
    public: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    keycloak.person(f"owner-{name}")
    ann = keycloak.person(f"ann-{name}")
    # An administrator had already added somebody with that identifier.
    admin.post("/user/new", json={"user_id": ann, "auto_create_key": False}).raise_for_status()
    nano("create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    keycloak.join(ann, name)
    nano("sync")
    assert ann in members(admin, name)
    secret, blocked = key(admin, ann, name), key(admin, ann, name)
    admin.post("/key/block", json={"key": blocked}).raise_for_status()
    assert works(public, secret)

    # The limit that the owner sets is not changed by a synchronization.
    limit = {"team_id": name, "user_id": ann, "max_budget_in_team": 5}
    admin.post("/team/member_update", json=limit).raise_for_status()

    keycloak.enable(ann, enabled=False)
    nano("sync")
    assert not works(public, secret)
    keycloak.enable(ann, enabled=True)
    nano("sync")
    assert works(public, secret)
    assert not works(public, blocked), "an administrator had blocked it"

    nano("sync", ALLOWED_EMAIL_DOMAINS="example.com, example.net")
    assert not works(public, secret)
    nano("sync", ALLOWED_EMAIL_DOMAINS="Example.org")
    assert works(public, secret)
    budgets = team(admin, name)["team_memberships"]
    assert [row["litellm_budget_table"]["max_budget"] for row in budgets
            if row["user_id"] == ann] == [5]  # fmt: skip

    without_project = admin.post("/key/generate", json={"user_id": ann}).json()["key"]
    keycloak.leave(ann, name)
    nano("sync")
    assert ann not in members(admin, name)
    assert not works(public, secret)
    assert works(public, without_project)
    keycloak.admin.delete(f"users/{ann}").raise_for_status()
    nano("sync")
    assert not works(public, without_project)


def test_repairs_the_differences(
    admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    """As if the previous synchronization had failed halfway."""
    owner = keycloak.person(f"owner-{name}")
    nano("create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    changes = {"team_id": name, "max_budget": 1000}
    admin.post("/team/update", json=changes).raise_for_status()
    member = {"team_id": name, "user_id": owner}
    admin.post("/team/member_delete", json=member).raise_for_status()
    nano("sync")
    assert team(admin, name)["team_info"]["max_budget"] == 20
    assert members(admin, name) == {owner}


def test_other_domain_does_not_join(
    admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
) -> None:
    owner = keycloak.person(f"owner-{name}")
    other = keycloak.person(f"other-{name}", "example.com")
    nano("create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    keycloak.join(other, name)
    nano("sync", ALLOWED_EMAIL_DOMAINS="example.org")
    assert members(admin, name) == {owner}


def test_deleted_group(
    admin: httpx2.Client,
    public: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    owner = keycloak.person(f"owner-{name}")
    nano("create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    secret = key(admin, owner, name)
    keycloak.admin.delete(f"groups/{keycloak.group(name)}").raise_for_status()
    nano("sync")
    assert team(admin, name)["team_info"]["blocked"]
    assert not works(public, secret)


def test_account_of_nano_only_manages_groups(keycloak: Keycloak, name: str) -> None:
    ann = keycloak.person(f"ann-{name}")
    nano = keycloak.connect(
        "nano", grant_type="client_credentials", client_id="nano", client_secret=keycloak.secret
    )
    with nano:
        password = {"type": "password", "value": "x"}
        assert nano.get("users", params={"max": 1}).status_code == 200
        assert nano.put(f"users/{ann}", json={"enabled": False}).status_code == 403
        assert nano.put(f"users/{ann}/reset-password", json=password).status_code == 403
        assert nano.post("users", json={"username": f"new-{name}"}).status_code == 403
        assert nano.get("clients").status_code == 403


def test_worker_synchronizes(
    stack: Stack,
    admin: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    keycloak.person(f"owner-{name}")
    ann = keycloak.person(f"ann-{name}")
    nano("create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    keycloak.join(ann, name)
    stack.compose("restart", "batch")  # it synchronizes at the start, and then periodically
    deadline = time.monotonic() + 30
    while ann not in members(admin, name):
        assert time.monotonic() < deadline
        time.sleep(0.5)
