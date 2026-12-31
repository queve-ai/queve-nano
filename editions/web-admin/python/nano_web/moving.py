"""The members of the projects from before 0.12, which were only in LiteLLM.

Each project is moved once, and if something fails, it is tried again from the beginning. They stay
in the team of LiteLLM, because taking somebody out deletes their keys.
"""

import logging
from dataclasses import dataclass

from nano.database import Pool
from nano.gateway import PAGE, Gateway, Row

from nano_web import limits, roles

log = logging.getLogger("nano.moving")


@dataclass(frozen=True)
class Member:
    id: str
    email: str
    owner: bool
    spend: float
    limit: float | None


def read(info: Row) -> list[Member]:
    """From the answer of LiteLLM about a team."""
    team = info["team_info"]
    owners = (team["metadata"] or {}).get("owners", [])
    spend = {item["user_id"]: item for item in info["team_memberships"]}
    found = []
    for member in team["members_with_roles"]:
        name = member["user_id"]
        if name == "default_user_id":  # LiteLLM adds it to every team
            continue
        own = spend.get(name) or {}
        found.append(
            Member(
                id=name,
                email=member.get("user_alias") or name,
                owner=name in owners,
                spend=own.get("spend") or 0,
                limit=(own.get("litellm_budget_table") or {}).get("max_budget"),
            )
        )
    return found


def is_shared(team: Row) -> bool:
    """The personal ones and the ones of the applications stay as they are."""
    metadata = team["metadata"] or {}
    return not metadata.get("personal") and not metadata.get("application")


async def move(gateway: Gateway, pool: Pool, project: str) -> None:
    found = read(await gateway.get("/team/info", team_id=project))
    async with pool.connection() as connection, connection.transaction():
        for member in found:
            role = roles.Role.OWNER if member.owner else roles.Role.EDITOR
            await connection.execute(
                "INSERT INTO places VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (project, member.id, member.email, role, member.limit),
            )
    await limits.prepare(gateway, project, roles.Rules())
    for member in found:
        # In another try, LiteLLM no longer has the limit.
        place = await roles.find(pool, project, member.id)
        if place:
            await limits.apply(gateway, place, member.spend)
        # The one of before would count twice.
        if member.limit is not None:
            body = {"team_id": project, "user_id": member.id, "max_budget_in_team": None}
            await gateway.post("/team/member_update", body)
    # The last thing, because it says that it is done.
    await roles.set_rules(pool, project, roles.Rules())
    log.info("Project %s: %d people moved", project, len(found))


async def move_all(gateway: Gateway, pool: Pool) -> None:
    async with pool.connection() as connection:
        rows = await connection.execute("SELECT project FROM consumers")
        done = {row["project"] async for row in rows}
    for team in await gateway.pages("/v2/team/list", "teams", page_size=str(PAGE)):
        project = team["team_id"]
        if is_shared(team) and project not in done:
            await move(gateway, pool, project)
