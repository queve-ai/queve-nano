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


class Gateway:
    def __init__(self, fails: str = "") -> None:
        self.sent: list[tuple[str, Any]] = []
        self.fails = fails

    async def get(self, path: str, **options: str) -> Any:  # noqa: ARG002
        return TEAM

    async def post(self, path: str, body: Any, allow: Any = ()) -> None:  # noqa: ARG002
        if path == self.fails:
            raise ConnectionError
        self.sent.append((path, body))


class Pool:
    def __init__(self) -> None:
        self.rows: list[tuple[str, Any]] = []

    @asynccontextmanager
    async def connection(self) -> Any:
        yield self

    @asynccontextmanager
    async def transaction(self) -> Any:
        yield

    async def execute(self, query: str, values: Any) -> None:
        self.rows.append((query.split()[2], values))


def test_everybody_keeps_their_place_and_their_limit() -> None:
    gateway, pool = Gateway(), Pool()
    asyncio.run(moving.move(gateway, pool, "lab"))  # type: ignore[arg-type]
    places = {values[1]: values[2:] for table, values in pool.rows if table == "places"}
    assert places == {"ann": ("ann", "owner", None), "ben": ("ben@e.org", "editor", 5)}
    path, customer = gateway.sent[0]
    assert (path, customer["user_id"]) == ("/customer/new", "lab:ben")
    assert (customer["max_budget"], customer["spend"]) == (5, 2)
    assert gateway.sent[1][1]["max_budget_in_team"] is None


@pytest.mark.parametrize("fails", ["/customer/new", "/team/member_update"])
def test_if_it_is_cut_it_is_not_done(fails: str) -> None:
    pool = Pool()
    with pytest.raises(ConnectionError):
        asyncio.run(moving.move(Gateway(fails), pool, "lab"))  # type: ignore[arg-type]
    assert "consumers" not in {table for table, _ in pool.rows}
