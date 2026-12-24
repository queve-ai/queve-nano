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
        return stack.compose("exec", "-T", *variables, "nano", "nano", *args)

    return run


def team(admin: httpx2.Client, name: str) -> Json:
    answer = admin.get("/team/info", params={"team_id": name}).raise_for_status()
    found: Json = answer.json()
    return found


def members(admin: httpx2.Client, name: str) -> set[str]:
    people = team(admin, name)["team_info"]["members_with_roles"]
    return {person["user_id"] for person in people} - {"default_user_id"}


def period(admin: httpx2.Client, project: str, person: str) -> str | None:
    """How often their spend starts again from zero. There is no limit."""
    rows = team(admin, project)["team_memberships"]
    budget: Json = next(row["litellm_budget_table"] for row in rows if row["user_id"] == person)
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
    admin: httpx2.Client, keycloak: Keycloak, name: str, nano: Callable[..., str]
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
    assert info["metadata"]["owners"] == [owner]
    assert members(admin, name) == {owner}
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
        nano(*options, f"nobody-{name}@example.org")
    assert "sign in" in error.value.stderr
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano(*options, f"owner-{name}@example.org", ALLOWED_EMAIL_DOMAINS="example.com")
    assert "domain" in error.value.stderr
    assert admin.get("/team/info", params={"team_id": name}).status_code == 404


def test_life_of_a_member(
    admin: httpx2.Client,
    public: httpx2.Client,
    keycloak: Keycloak,
    name: str,
    nano: Callable[..., str],
) -> None:
    keycloak.person(f"owner-{name}")
    ann = keycloak.person(f"ann-{name}")
    nano("projects", "create", name, "--budget", "20", "--owner", f"owner-{name}@example.org")
    # As an administrator does it in LiteLLM.
    admin.post("/user/new", json={"user_id": ann, "auto_create_key": False}).raise_for_status()
    member = {"team_id": name, "member": [{"role": "user", "user_id": ann}]}
    admin.post("/team/member_add", json=member).raise_for_status()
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

    person = {"team_id": name, "user_id": ann}
    admin.post("/team/member_delete", json=person).raise_for_status()
    assert not works(public, secret)
    assert works(public, without_project)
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
    assert members(admin, f"personal-{ann}") == {ann}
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
    keycloak.person(f"ann-{name}")
    nano("projects", "create", name, "--budget", "20", "--owner", f"ann-{name}@example.org",
         CHAT_PERSON_SECRET="")  # fmt: skip
    (ann,) = members(admin, name)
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
    stack.compose("restart", "batch")  # it checks at the start, and then periodically
    deadline = time.monotonic() + 30
    while works(public, secret):
        assert time.monotonic() < deadline
        time.sleep(0.5)
