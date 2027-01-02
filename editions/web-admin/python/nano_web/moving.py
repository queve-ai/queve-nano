"""The members of the projects from before 0.12, which were only in LiteLLM, and the ones of the
applications with their own project, which was not as the others until 0.13.

Each project is moved once, and if something fails, it is tried again from the beginning. They stay
in the team of LiteLLM, because taking somebody out deletes their keys.
"""

import logging
from dataclasses import dataclass

from nano.database import Pool
from nano.gateway import PAGE, Gateway, Row

from nano_web import access, limits, offers, roles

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
    """The personal ones stay as they are."""
    return not (team["metadata"] or {}).get("personal")


async def move_application(gateway: Gateway, pool: Pool, project: str, application: str) -> None:
    """Who used it goes on, as a consumer that joined by themselves, with the same limit. It has no
    owner until an administrator says who it is."""
    info = await gateway.get("/team/info", team_id=project)
    shared = info["team_info"].get("team_member_budget_table") or {}
    limit = shared.get("max_budget")
    if limit is None:  # in another try, LiteLLM no longer has it there
        limit = await limits.find(gateway, limits.consumers(project))
    found = [member for member in read(info) if member.id]
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT rules FROM applications WHERE name = %s", (application,)
        )
        row = await rows.fetchone()
    # Without rules, everybody could use it.
    opened = [] if row is None else row["rules"] or [access.ANYBODY]
    rules = roles.Rules(credit=limit)
    await limits.prepare(gateway, project, rules)
    for member in found:
        await roles.add(pool, project, member.id, member.email, roles.Role.CONSUMER, by_rule=True)
        if place := await roles.find(pool, project, member.id):
            await limits.apply(gateway, place, member.spend)
    # The one of before, which LiteLLM keeps once for all of them, would go on counting.
    await gateway.post("/team/update", {"team_id": project, "team_member_budget": None})
    async with pool.connection() as connection, connection.transaction():
        await connection.execute(
            "UPDATE applications SET rules = '{}' WHERE name = %s", (application,)
        )
        # The last thing, because it says that it is done.
        await connection.execute(
            "INSERT INTO consumers (project, credit, open, application) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT DO NOTHING",
            (project, limit, opened, application),
        )
    # Nothing says any longer that it was different.
    metadata = {
        name: value
        for name, value in info["team_info"]["metadata"].items()
        if name not in {"application", "team_member_budget_id"}
    }
    await gateway.post("/team/update", {"team_id": project, "metadata": metadata})
    log.info("Application %s: %d people moved", application, len(found))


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
            if application := (team["metadata"] or {}).get("application"):
                await move_application(gateway, pool, project, application)
            else:
                await move(gateway, pool, project)


async def mark_all(gateway: Gateway, pool: Pool) -> None:
    """The keys from before 0.13, when nobody chose what they could use. Once in each project."""
    async with pool.connection() as connection:
        rows = await connection.execute("SELECT project FROM consumers WHERE NOT marked")
        pending = [row["project"] async for row in rows]
    for project in pending:
        await offers.write_types(gateway, project, (await roles.rules(pool, project)).models)
        theirs = await roles.consumers(pool, project)
        keys = await gateway.project_keys(project) if theirs else []
        await offers.mark(gateway, [key for key in keys if key["user_id"] in theirs], consumer=True)
        async with pool.connection() as connection:
            await connection.execute(
                "UPDATE consumers SET marked = true WHERE project = %s", (project,)
            )
