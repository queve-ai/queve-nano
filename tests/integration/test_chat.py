import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest

from .browser import Chat
from .conftest import MODEL, Stack, chat

BOB = "bob@example.org"


@pytest.fixture(scope="module")
def bob(stack: Stack) -> Iterator[Chat]:
    person = Chat(stack, "bob")
    yield person
    person.http.close()


def wait_for[T](check: Callable[[], T], seconds: int = 45) -> T:
    deadline = time.monotonic() + seconds
    while not (result := check()) and time.monotonic() < deadline:
        time.sleep(1)
    assert result, "Too late"
    return result


def usage(admin: httpx2.Client, field: str, value: str) -> list[dict[str, Any]]:
    rows = admin.get("/spend/logs", params={"summarize": "false"}).json()
    return [row for row in rows if row[field] == value and float(row["spend"]) > 0]


def personal(admin: httpx2.Client, person: Chat) -> dict[str, Any]:
    """Their personal project."""
    team = {"team_id": f"personal-{person.user['openidId']}"}
    info: dict[str, Any] = admin.get("/team/info", params=team).raise_for_status().json()
    return info["team_info"]


def test_spend_is_recorded_in_the_personal_project(
    stack: Stack, admin: httpx2.Client, bob: Chat
) -> None:
    assert bob.user["email"] == BOB
    person = bob.user["openidId"]
    team = f"personal-{person}"

    def spent() -> list[dict[str, Any]]:
        return [row for row in usage(admin, "user", person) if row["team_id"] == team]

    before = len(spent())
    marker = f"marker{uuid.uuid4().hex}"
    assert bob.send(f"Repeat this: {marker}")["type"] == "text"
    rows = wait_for(lambda: spent()[before:])
    assert rows[0]["model_group"] == MODEL
    project = personal(admin, bob)
    assert (project["max_budget"], project["budget_duration"]) == (5.0, "7d")
    assert project["team_alias"] == BOB

    # The history of the chat is the only place with the content.
    conversations = bob.http.get("/api/convos").json()["conversations"]
    messages = bob.http.get(f"/api/messages/{conversations[0]['conversationId']}")
    assert marker in messages.text
    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "litellm", "litellm")
    assert BOB in dump
    assert marker not in dump
    assert marker not in stack.compose("logs")


def test_the_chat_and_the_keys_share_the_personal_budget(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client
) -> None:
    alice = Chat(stack, "alice")
    team = personal(admin, alice)["team_id"]
    key = {"user_id": alice.user["openidId"], "team_id": team}
    secret = admin.post("/key/generate", json=key).raise_for_status().json()["key"]
    try:
        assert alice.send("Hello")["type"] == "text"
        wait_for(lambda: personal(admin, alice)["spend"])
        budget = {"team_id": team, "max_budget": 1e-9}
        admin.post("/team/update", json=budget).raise_for_status()

        def rejection() -> str:
            start = time.monotonic()
            content = alice.send("Hello")
            assert time.monotonic() - start < 20
            return str(content.get("error", ""))

        assert "credits of the project are spent" in wait_for(rejection).lower()
        assert chat(public, secret, "Hello").status_code == 422
    finally:
        admin.post("/team/update", json={"team_id": team, "max_budget": 5}).raise_for_status()
        alice.http.close()


def test_the_code_of_the_sign_in_is_not_in_the_logs(stack: Stack, bob: Chat) -> None:
    assert bob.user["email"] == BOB
    logs = stack.compose("logs", "web", "caddy")
    assert "/internal/sign-in" in logs
    assert "session_state=" not in logs


def test_the_sign_in_hook_is_private(public: httpx2.Client) -> None:
    # It is the page of the chat, which answers any address.
    assert public.get("/internal/sign-in").status_code != 204


def test_the_key_of_the_chat_only_lists_models(stack: Stack, public: httpx2.Client) -> None:
    key = stack.secrets["CHAT_API_KEY"]
    models = public.get("/api/openai/v1/models", headers={"Authorization": f"Bearer {key}"})
    assert models.status_code == 200
    assert chat(public, key, "Hello").status_code in {401, 403}


def test_a_key_cannot_spend_in_the_name_of_another_person(
    public: httpx2.Client, admin: httpx2.Client
) -> None:
    victim = f"victim-{uuid.uuid4()}"
    user = f"user-{uuid.uuid4()}"
    key = admin.post("/key/generate", json={"user_id": user}).json()["key"]
    headers = {
        "Authorization": f"Bearer {key}",
        "x-litellm-end-user-id": victim,
        "x-litellm-customer-id": victim,
    }
    request = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "Hello"}],
        "max_tokens": 16,
        "user": victim,
        "metadata": {"user_id": victim},
        "litellm_metadata": {"user": victim},
    }
    response = public.post("/api/openai/v1/chat/completions", headers=headers, json=request)
    assert response.status_code == 200

    rows = wait_for(lambda: usage(admin, "user", user))
    assert rows[0]["end_user"] == "api"
    assert admin.get("/customer/info", params={"end_user_id": victim}).status_code == 404


def test_the_single_sign_on_is_the_only_way_in(public: httpx2.Client) -> None:
    person = {
        "name": "Mallory",
        "username": "mallory",
        "email": "mallory@example.org",
        "password": "a-long-password",
        "confirm_password": "a-long-password",
    }
    assert public.post("/api/auth/register", json=person).status_code == 403
    assert public.post("/api/auth/login", json=person).status_code >= 400
    assert public.get("/api/convos").status_code == 401
