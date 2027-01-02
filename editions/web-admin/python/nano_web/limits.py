"""The limit of each person in a project, in LiteLLM, which counts it and renews it every week.

A budget of LiteLLM can be of many people, and changing it through one of them changes it for all.
So here each one has its name: one for who has no limit, which is also needed for their spend to
start again every week, one for all the consumers, and one for who has a limit of their own.
"""

import asyncio
from collections.abc import Collection
from http import HTTPStatus

from nano.gateway import Gateway, Row

from nano_web import roles

WEEK = "7d"
AT_ONCE = 10
MOST = 1000  # some seconds. In a project with more, they wait for that minute
EXISTS = {HTTPStatus.BAD_REQUEST, HTTPStatus.CONFLICT, HTTPStatus.INTERNAL_SERVER_ERROR}
UNKNOWN = {HTTPStatus.BAD_REQUEST, HTTPStatus.NOT_FOUND}


def everybody(project: str) -> str:
    return f"{project}:everybody"


def consumers(project: str) -> str:
    return f"{project}:consumers"


async def write(gateway: Gateway, name: str, credit: float | None) -> None:
    body: Row = {"budget_id": name, "max_budget": credit, "budget_duration": WEEK}
    await gateway.post("/budget/new", body, allow=EXISTS)
    # If it neither existed nor could be created, this fails.
    await gateway.post("/budget/update", body)


async def remind(gateway: Gateway, project: str, people: Collection[str]) -> None:
    """LiteLLM remembers the limit of each person for a minute, and who had spent all of it would go
    on rejected after the owner gives more. Saying again which one is theirs, it forgets it."""
    if len(people) > MOST:
        return
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(person: str) -> None:
        async with gate:
            body: Row = {"user_id": roles.payer(project, person), "budget_id": consumers(project)}
            # Who has not spent anything yet is not there.
            await gateway.post("/customer/update", body, allow=UNKNOWN)

    await asyncio.gather(*(one(person) for person in people))


async def find(gateway: Gateway, name: str) -> float | None:
    answer = await gateway.client.post("/budget/info", json={"budgets": [name]})
    if answer.status_code in EXISTS | UNKNOWN:
        return None
    found: list[Row] = answer.raise_for_status().json()
    return next((item["max_budget"] for item in found), None)


async def prepare(gateway: Gateway, project: str, rules: roles.Rules) -> None:
    await write(gateway, everybody(project), None)
    await write(gateway, consumers(project), rules.credit)


async def apply(gateway: Gateway, place: roles.Place, spent: float = 0) -> None:
    """The one that a person has now. `spent` is only for who LiteLLM does not know yet."""
    if place.credit is not None:
        budget = roles.payer(place.project, place.person)
        await write(gateway, budget, place.credit)
    elif place.role is roles.Role.CONSUMER:
        budget = consumers(place.project)
    else:
        budget = everybody(place.project)
    body: Row = {"user_id": roles.payer(place.project, place.person), "budget_id": budget}
    # LiteLLM does nothing with it. The gateway says it to who asks about a key: see `credit.py`.
    body["alias"] = place.role
    answer = await gateway.client.post("/customer/update", json=body)
    if answer.status_code in UNKNOWN:
        answer = await gateway.client.post("/customer/new", json={**body, "spend": spent})
    answer.raise_for_status()


async def read(gateway: Gateway, project: str, person: str) -> Row | None:
    """LiteLLM does not know who has never been in it."""
    options = {"end_user_id": roles.payer(project, person)}
    answer = await gateway.client.get("/customer/info", params=options)
    if answer.status_code in UNKNOWN:
        return None
    found: Row = answer.raise_for_status().json()
    spend = await gateway.spent("person", options["end_user_id"], found["spend"])
    return {**(found.get("litellm_budget_table") or {}), "spend": spend}
