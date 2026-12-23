import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest

from .browser import Chat
from .conftest import MODEL, Stack

ALICE = "alice@example.org"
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


def test_spend_is_recorded_under_the_name_of_the_person(
    stack: Stack, admin: httpx2.Client, bob: Chat
) -> None:
    assert bob.user["email"] == BOB
    before = len(usage(admin, "end_user", BOB))
    marker = f"marker{uuid.uuid4().hex}"
    assert bob.send(f"Repeat this: {marker}")["type"] == "text"

    rows = wait_for(lambda: usage(admin, "end_user", BOB)[before:])
    assert rows[0]["model_group"] == MODEL

    # The history of the chat is the only place with the content.
    conversations = bob.http.get("/api/convos").json()["conversations"]
    messages = bob.http.get(f"/api/messages/{conversations[0]['conversationId']}")
    assert marker in messages.text
    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "litellm", "litellm")
    assert BOB in dump
    assert marker not in dump
    assert marker not in stack.compose("logs")


def test_exhausted_personal_budget(stack: Stack, admin: httpx2.Client) -> None:
    alice = Chat(stack, "alice")
    try:
        assert alice.send("Hello")["type"] == "text"
        # The gateway creates the customer when it records the first spend.
        budget = {"user_id": ALICE, "max_budget": 1e-9}
        wait_for(lambda: admin.post("/customer/update", json=budget).is_success)

        def rejection() -> str:
            start = time.monotonic()
            content = alice.send("Hello")
            assert time.monotonic() - start < 20
            return str(content.get("error", ""))

        assert "over budget" in wait_for(rejection)
    finally:
        admin.post("/customer/delete", json={"user_ids": [ALICE]})
        alice.http.close()


def test_everyone_has_a_personal_budget(admin: httpx2.Client) -> None:
    budgets = admin.post("/budget/info", json={"budgets": ["personal"]}).json()
    assert [(b["max_budget"], b["budget_duration"]) for b in budgets] == [(5.0, "7d")]


def test_the_personal_budget_does_not_limit_the_keys(admin: httpx2.Client) -> None:
    customer = admin.get("/customer/info", params={"end_user_id": "api"}).json()
    assert customer["litellm_budget_table"]["max_budget"] is None


def test_a_key_cannot_spend_the_budget_of_another_person(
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
    response = public.post("/v1/chat/completions", headers=headers, json=request)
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
