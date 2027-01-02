import time
from typing import Any

import httpx2
import pytest

from .conftest import MODEL, Stack, chat

# The price of one token of the test model is at least 1e-6: a few requests exceed it.
SMALL_BUDGET = 0.00005
# Its REDIS_CIRCUIT_BREAKER_RECOVERY_TIMEOUT (compose.yaml) is 10, and the first attempt can fail.
REDIS_AGAIN_SECONDS = 25
# LiteLLM writes the spend to PostgreSQL in batches.
SPEND_WRITE_SECONDS = 15


def create(admin: httpx2.Client, path: str, **options: Any) -> dict[str, Any]:
    response = admin.post(path, json=options)
    assert response.status_code == 200, response.text
    created: dict[str, Any] = response.json()
    return created


def keys(admin: httpx2.Client, scope: str, **limits: Any) -> list[str]:
    """A key with the limits, or two keys of a team that has them."""
    if scope == "key":
        return [create(admin, "/key/generate", **limits)["key"]]
    team = create(admin, "/team/new", **limits)["team_id"]
    return [create(admin, "/key/generate", team_id=team)["key"] for _ in range(2)]


def first_rejection(
    client: httpx2.Client, keys: list[str], model: str = MODEL
) -> tuple[int, httpx2.Response]:
    """Use the keys in turn. Return how many requests were served, and the rejection."""
    for served in range(20):
        response = chat(client, keys[served % len(keys)], "Hello", model)
        if response.status_code != 200:
            return served, response
        time.sleep(0.1)  # it is counted after the answer
    pytest.fail("No request was rejected")


@pytest.mark.parametrize("scope", ["key", "team"])
def test_budget(public: httpx2.Client, admin: httpx2.Client, scope: str) -> None:
    _, rejection = first_rejection(public, keys(admin, scope, max_budget=SMALL_BUDGET))
    error = rejection.json()["error"]
    assert (rejection.status_code, error["type"]) == (422, "budget_exceeded"), rejection.text
    whose = {
        "key": "The limit of this key is spent",
        "team": "The credits of the project are spent",
    }
    assert error["message"].startswith(f"{whose[scope]}. ")
    assert "sk-" not in error["message"]


def test_budget_of_some_hours(public: httpx2.Client, admin: httpx2.Client) -> None:
    """Besides the one of the week, as the guide says for a key that already exists."""
    key = create(admin, "/key/generate", max_budget=1, budget_duration="7d")["key"]
    assert chat(public, key, "Hello").status_code == 200
    window = {"budget_duration": "5h", "max_budget": SMALL_BUDGET}
    create(admin, "/key/update", key=key, budget_limits=[window])
    _, rejection = first_rejection(public, [key])
    error = rejection.json()["error"]
    assert (rejection.status_code, error["type"]) == (422, "budget_exceeded"), rejection.text
    assert error["message"].startswith("The limit of this key is spent for these 5h. ")


@pytest.mark.parametrize("scope", ["key", "team"])
def test_requests_per_minute(public: httpx2.Client, admin: httpx2.Client, scope: str) -> None:
    served, rejection = first_rejection(public, keys(admin, scope, rpm_limit=2))
    assert (served, rejection.status_code) == (2, 429), rejection.text
    assert int(rejection.headers["retry-after"]) > 0


@pytest.mark.parametrize("scope", ["key", "team"])
def test_tokens_per_minute(public: httpx2.Client, admin: httpx2.Client, scope: str) -> None:
    served, rejection = first_rejection(public, keys(admin, scope, tpm_limit=100))
    assert served >= 1
    assert rejection.status_code == 429, rejection.text


def test_budgets_hold_without_redis(
    stack: Stack, public: httpx2.Client, admin: httpx2.Client
) -> None:
    (exhausted,) = keys(admin, "key", max_budget=SMALL_BUDGET)
    first_rejection(public, [exhausted])
    (available,) = keys(admin, "key", max_budget=1)
    time.sleep(SPEND_WRITE_SECONDS)
    stack.compose("stop", "redis")
    try:
        assert chat(public, exhausted, "Hello").status_code == 422
        # Enough of them for the gateway to stop using Redis for a time.
        for _ in range(5):
            assert chat(public, available, "Hello").status_code == 200
    finally:
        last = time.monotonic()
        stack.compose("start", "--wait", "redis")

    # The spend is counted again after some seconds, and the limits act.
    (new,) = keys(admin, "key", max_budget=SMALL_BUDGET)
    deadline = time.monotonic() + 30
    while chat(public, new, "Hello").status_code == 200:
        assert time.monotonic() < deadline
        time.sleep(1)
    # LiteLLM does not use Redis again until then, and the next tests need the spend of the moment.
    time.sleep(max(0, last + REDIS_AGAIN_SECONDS - time.monotonic()))
