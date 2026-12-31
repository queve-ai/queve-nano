"""One limit for each person in each project, and nobody spends in the name of another one."""

import secrets
from typing import Any

import httpx2
import pytest

from .conftest import MODEL
from .test_limits import SMALL_BUDGET, create

HELLO = {"model": MODEL, "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 8}


@pytest.fixture
def project(admin: httpx2.Client) -> dict[str, str]:
    """Ann and Ben, with a small limit each, a service and a program."""
    name = f"course-{secrets.token_hex(4)}"
    create(admin, "/team/new", team_id=name)
    found = {"id": name}
    create(admin, "/budget/new", budget_id=name, max_budget=SMALL_BUDGET, budget_duration="7d")
    for person in ("ann", "ben"):
        user = f"{person}-{name}"
        create(admin, "/user/new", user_id=user, auto_create_key=False)
        create(admin, "/customer/new", user_id=f"{name}:{user}", budget_id=name)
        found[person] = user
        found[f"{person} key"] = create(admin, "/key/generate", team_id=name, user_id=user)["key"]
    service = {"team_id": name, "metadata": {"service": "experts"}}
    found["service"] = create(admin, "/key/generate", **service)["key"]
    found["program"] = create(admin, "/key/generate", team_id=name)["key"]
    return found


def ask(client: httpx2.Client, key: str, body: Any = None, **headers: str) -> httpx2.Response:
    """Inside, where the services are, and not through the entry."""
    headers = {"Authorization": f"Bearer {key}", **headers}
    return client.post("/v1/chat/completions", json={**HELLO, **(body or {})}, headers=headers)


def exhaust(client: httpx2.Client, key: str, **headers: str) -> None:
    for _ in range(30):
        answer = ask(client, key, **headers)
        if answer.status_code != 200:
            assert answer.json()["error"]["type"] == "budget_exceeded", answer.text
            return
    pytest.fail("The limit was not applied")


def test_one_limit_whatever_they_use(admin: httpx2.Client, project: dict[str, str]) -> None:
    service, ann, ben = project["service"], project["ann"], project["ben"]
    exhaust(admin, service, **{"x-nano-person": ann})
    assert ask(admin, project["ann key"]).status_code == 422
    # The others go on.
    assert ask(admin, service, **{"x-nano-person": ben}).status_code == 200
    assert ask(admin, project["ben key"]).status_code == 200
    assert ask(admin, project["program"]).status_code == 200


def test_nobody_spends_as_another(admin: httpx2.Client, project: dict[str, str]) -> None:
    ben = f"{project['id']}:{project['ben']}"
    exhaust(admin, project["ann key"])
    key = project["ann key"]
    for body in ({"user": ben}, {"metadata": {"user_id": ben}}, {"safety_identifier": ben}):
        assert ask(admin, key, body).status_code == 422, body
    for name in ("x-litellm-customer-id", "x-litellm-end-user-id"):
        assert ask(admin, key, **{name: ben}).status_code == 422, name
    assert ask(admin, key, **{"x-nano-person": project["ben"]}).status_code == 422


@pytest.mark.parametrize("header", ["x-api-key", "api-key", "x-litellm-api-key"])
def test_the_key_in_another_header(
    admin: httpx2.Client, project: dict[str, str], header: str
) -> None:
    exhaust(admin, project["ann key"])
    headers = {"Authorization": "", header: project["ann key"]}
    answer = admin.post("/v1/chat/completions", json=HELLO, headers=headers)
    assert answer.status_code in {400, 401, 422}, answer.text


def test_a_service_says_who_asks(admin: httpx2.Client, project: dict[str, str]) -> None:
    answer = ask(admin, project["service"])
    assert answer.status_code == 400
    assert "who asks" in answer.text


def test_from_outside(public: httpx2.Client, admin: httpx2.Client, project: dict[str, str]) -> None:
    exhaust(admin, project["ann key"])
    answer = public.post(
        "/api/openai/v1/chat/completions",
        json=HELLO,
        headers={"Authorization": f"Bearer {project['ann key']}"},
    )
    assert answer.status_code == 422, answer.text
