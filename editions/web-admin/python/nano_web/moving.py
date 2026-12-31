"""The members of the projects from before 0.12, which were only in LiteLLM.

Each project is moved once, and if something fails, it is tried again from the beginning. They stay
in the team of LiteLLM, because taking somebody out deletes their keys.
"""

import logging
from http import HTTPStatus

from nano.database import Pool
from nano.gateway import PAGE, Gateway, Row

from nano_web import members, roles

log = logging.getLogger("nano.moving")
WEEK = "7d"


def is_shared(team: Row) -> bool:
    """The personal ones and the ones of the applications stay as they are."""
    metadata = team["metadata"] or {}
    return not metadata.get("personal") and not metadata.get("application")


async def limit(gateway: Gateway, project: str, member: members.Member) -> None:
    """With what they have already spent this week."""
    body = {"user_id": roles.payer(project, member.id), "spend": member.spend}
    body |= {"max_budget": member.limit, "budget_duration": WEEK}
    # If it was created in another try, it is counting since then.
    allow = {HTTPStatus.BAD_REQUEST, HTTPStatus.CONFLICT}
    await gateway.post("/customer/new", body, allow=allow)


async def move(gateway: Gateway, pool: Pool, project: str) -> None:
    found = members.read(await gateway.get("/team/info", team_id=project))
    for member in found:
        if member.limit is not None:
            await limit(gateway, project, member)
    async with pool.connection() as connection, connection.transaction():
        for member in found:
            role = roles.Role.OWNER if member.owner else roles.Role.EDITOR
            await connection.execute(
                "INSERT INTO places VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (project, member.id, member.email, role, member.limit),
            )
        # This says that it is done.
        await connection.execute("INSERT INTO consumers (project) VALUES (%s)", (project,))
    log.info("Project %s: %d people moved", project, len(found))


async def finish(gateway: Gateway, project: str) -> None:
    """Without the limits of before, which would count twice."""
    for member in members.read(await gateway.get("/team/info", team_id=project)):
        if member.limit is not None:
            body = {"team_id": project, "user_id": member.id, "max_budget_in_team": None}
            await gateway.post("/team/member_update", body)


async def move_all(gateway: Gateway, pool: Pool) -> None:
    async with pool.connection() as connection:
        rows = await connection.execute("SELECT project FROM consumers")
        done = {row["project"] async for row in rows}
    for team in await gateway.pages("/v2/team/list", "teams", page_size=str(PAGE)):
        project = team["team_id"]
        if is_shared(team) and project not in done:
            await move(gateway, pool, project)
            await finish(gateway, project)
