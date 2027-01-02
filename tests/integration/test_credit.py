import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from .conftest import chat
from .test_limits import SMALL_BUDGET, SPEND_WRITE_SECONDS, create, first_rejection, keys


def credit(client: httpx2.Client, key: str) -> dict[str, Any]:
    answer = client.get("/api/queve/v1/key", headers={"Authorization": f"Bearer {key}"})
    assert answer.status_code == 200, answer.text
    data: dict[str, Any] = answer.json()["data"]
    return data


def wait_until(done: Callable[[], bool], seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline
        time.sleep(0.5)


def test_the_credit_that_is_left(public: httpx2.Client, admin: httpx2.Client) -> None:
    """Of the key, the member and the project, the limit that is going to be exhausted first."""
    person = f"user-{uuid.uuid4()}"
    team = create(admin, "/team/new", max_budget=5)["team_id"]
    member = {"role": "user", "user_id": person}
    create(admin, "/team/member_add", team_id=team, member=member, max_budget_in_team=2)
    names = [f"key-{uuid.uuid4()}" for _ in range(3)]
    own = create(admin, "/key/generate", team_id=team, user_id=person, key_alias=names[0])["key"]
    small = create(admin, "/key/generate", team_id=team, key_alias=names[1], max_budget=1)["key"]
    free = create(admin, "/key/generate", key_alias=names[2])["key"]
    assert credit(public, own) == {
        "label": names[0], "usage": 0, "limit": 2, "limit_remaining": 2, "limit_reset": None,
        "limit_of": "person",
        "person": {"id": person}, "project": credit(public, small)["project"],
    }  # fmt: skip
    assert [credit(public, small)[name] for name in ("limit", "limit_of")] == [1, "key"]
    assert credit(public, free)["limit_remaining"] is None

    assert chat(public, own, "Hello").status_code == 200
    # What is left, at once. What a key without a limit has spent, when the database has it.
    wait_until(lambda: credit(public, own)["limit_remaining"] < 2, 5)
    wait_until(lambda: credit(public, own)["usage"] > 0, 45)
    found = credit(public, own)
    assert found["limit_remaining"] == pytest.approx(2 - found["usage"])

    create(admin, "/key/block", key=free)
    for wrong in ("sk-wrong", free, "none"):
        answer = public.get("/api/queve/v1/key", headers={"Authorization": f"Bearer {wrong}"})
        assert answer.status_code == 401


def test_the_limit_of_a_person_in_a_project(public: httpx2.Client, admin: httpx2.Client) -> None:
    """It is of all that they use there, and not only of this key."""
    person, team = f"user-{uuid.uuid4()}", create(admin, "/team/new", max_budget=5)["team_id"]
    key = create(admin, "/key/generate", team_id=team, user_id=person)["key"]
    assert [credit(public, key)[name] for name in ("limit", "limit_of")] == [5, "project"]
    create(admin, "/budget/new", budget_id=f"{team}:{person}", max_budget=3, budget_duration="7d")
    limit = {"user_id": f"{team}:{person}", "budget_id": f"{team}:{person}", "spend": 1}
    create(admin, "/customer/new", **limit)
    found = credit(public, key)
    assert (found["limit"], found["limit_remaining"]) == (3, 2)
    assert found["limit_reset"]
    assert found["limit_of"] == "person"


@pytest.mark.parametrize("path", ["/api/queve/v1/key", "/api/queve/v1/models"])
def test_a_key_that_has_ended(public: httpx2.Client, admin: httpx2.Client, path: str) -> None:
    """LiteLLM still answers about the ones that were deleted, or have expired."""
    deleted = create(admin, "/key/generate")["key"]
    expired = create(admin, "/key/generate", duration="2s")["key"]
    headers = {key: {"Authorization": f"Bearer {key}"} for key in (deleted, expired)}
    assert public.get(path, headers=headers[deleted]).status_code == 200
    create(admin, "/key/delete", keys=[deleted])
    time.sleep(3)
    for key in (deleted, expired):
        answer = public.get(path, headers=headers[key])
        assert answer.status_code == 401, answer.text
        assert "data" not in answer.json()


@pytest.mark.parametrize("path", ["/api/queve/v1/key", "/api/queve/v1/models"])
def test_a_key_of_a_project_that_does_not_exist(
    public: httpx2.Client, admin: httpx2.Client, path: str
) -> None:
    """LiteLLM lets an administrator create it."""
    key = create(admin, "/key/generate", team_id=f"team-{uuid.uuid4()}")["key"]
    answer = public.get(path, headers={"Authorization": f"Bearer {key}"})
    assert answer.status_code == 401, answer.text
    assert "data" not in answer.json()


def test_the_credit_of_a_key_of_the_page_of_litellm(
    public: httpx2.Client, admin: httpx2.Client
) -> None:
    """The ones that it creates can only use the models."""
    options = {"allowed_routes": ["llm_api_routes"], "max_budget": 3}
    key = create(admin, "/key/generate", key_alias=f"key-{uuid.uuid4()}", **options)["key"]
    assert credit(public, key)["limit"] == 3


def test_the_credit_of_a_key_without_any(public: httpx2.Client, admin: httpx2.Client) -> None:
    (key,) = keys(admin, "key", max_budget=SMALL_BUDGET)
    first_rejection(public, [key])
    time.sleep(SPEND_WRITE_SECONDS)
    assert credit(public, key)["limit_remaining"] == 0
