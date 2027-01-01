"""The members of before, and what happens if it is cut in the middle."""

import asyncio
from contextlib import asynccontextmanager
from typing import Any

import pytest
from nano_web import moving

TEAM = {
    "team_info": {
        "metadata": {"owners": ["ann"]},
        "members_with_roles": [{"user_id": "ann"}, {"user_id": "ben", "user_alias": "ben@e.org"}],
    },
    "team_memberships": [
        {"user_id": "ben", "spend": 2, "litellm_budget_table": {"max_budget": 5}},
    ],
}


class Answer:
    status_code = 200

    def raise_for_status(self) -> None: ...


class Gateway:
    def __init__(self, fails: str = "") -> None:
        self.sent: list[tuple[str, Any]] = []
        self.fails = fails
        self.client = self

    async def get(self, path: str, **options: str) -> Any:  # noqa: ARG002
        return TEAM

    async def post(self, path: str, body: Any = None, allow: Any = (), json: Any = None) -> Answer:  # noqa: ARG002
        if path == self.fails:
            raise ConnectionError
        self.sent.append((path, body or json))
        return Answer()


class Rows:
    def __init__(self, row: Any) -> None:
        self.row = row

    async def fetchone(self) -> Any:
        return self.row


class Pool:
    """The places and what says that the project is moved."""

    def __init__(self) -> None:
        self.places: dict[str, Any] = {}
        self.done = False

    @asynccontextmanager
    async def connection(self) -> Any:
        yield self

    @asynccontextmanager
    async def transaction(self) -> Any:
        yield

    async def execute(self, query: str, values: Any) -> Rows:
        if query.startswith("INSERT INTO places"):
            names = ("project", "person", "email", "role", "credit")
            self.places.setdefault(
                values[1], {**dict(zip(names, values, strict=True)), "by_rule": False}
            )
        self.done |= query.startswith("INSERT INTO consumers")
        return Rows(self.places.get(values[1]) if query.startswith("SELECT") else None)


def test_everybody_keeps_their_place_their_limit_and_what_they_have_spent() -> None:
    gateway, pool = Gateway(), Pool()
    asyncio.run(moving.move(gateway, pool, "lab"))  # type: ignore[arg-type]
    kept = {who: (row["email"], row["role"], row["credit"]) for who, row in pool.places.items()}
    assert kept == {"ann": ("ann", "owner", None), "ben": ("ben@e.org", "editor", 5)}
    budgets = {body["user_id"]: body["budget_id"] for path, body in gateway.sent
               if path == "/customer/update"}  # fmt: skip
    assert budgets == {"lab:ann": "lab:everybody", "lab:ben": "lab:ben"}
    # The one of before would count twice.
    path, body = gateway.sent[-1]
    assert (path, body["user_id"], body["max_budget_in_team"]) == (
        "/team/member_update",
        "ben",
        None,
    )
    assert pool.done


@pytest.mark.parametrize("fails", ["/budget/update", "/customer/update", "/team/member_update"])
def test_if_it_is_cut_it_is_not_done(fails: str) -> None:
    pool = Pool()
    with pytest.raises(ConnectionError):
        asyncio.run(moving.move(Gateway(fails), pool, "lab"))  # type: ignore[arg-type]
    assert not pool.done
