"""Projects where people join by themselves, as consumers, because they fulfil a rule.

The administrator writes the rules, which are the ones of the applications: see `access.py`. Nobody
has to add thousands of people, nor they to wait: each one joins the first time that they come.
"""

import logging

from nano.database import Pool
from nano.gateway import Gateway

from nano_web import access, limits, members, people, roles
from nano_web.settings import Settings

log = logging.getLogger("nano.web")


def fulfils(rules: list[str], person: people.Person, known: access.Known | None) -> bool:
    if access.ANYBODY in rules or access.by_email(rules, person.email.lower()):
        return True
    return known is not None and access.by_data(rules, known)


async def enter(settings: Settings, gateway: Gateway, pool: Pool, person: people.Person) -> None:
    """Put a person who comes in the ones that are open for them, and take them out of the ones that
    no longer are. Who was added by somebody stays."""
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT project, open, places.person IS NOT NULL AS inside"
            " FROM consumers LEFT JOIN places USING (project)"
            " WHERE places.person = %(person)s AND by_rule"
            " UNION ALL SELECT project, open, false FROM consumers WHERE open <> '{}'"
            " AND NOT EXISTS (SELECT 1 FROM places"
            " WHERE places.project = consumers.project AND places.person = %(person)s)"
            " AND NOT EXISTS (SELECT 1 FROM left_out"
            " WHERE left_out.project = consumers.project AND left_out.person = %(person)s)",
            {"person": person.id},
        )
        found = [row async for row in rows]
    known = None
    if any(access.claims(row["open"]) for row in found):
        async with people.open_reader(settings) as reader:
            known = access.Known(*await reader.data(person.id))
    for row in found:
        project, good = row["project"], fulfils(row["open"], person, known)
        if row["inside"] and not good:
            await roles.remove(pool, project, person.id)
            await members.end_keys(gateway, project, person.id)
            log.info("Person %s: no longer fulfils the rules of the project %s", person.id, project)
        elif good and not row["inside"]:
            await roles.add(
                pool, project, person.id, person.email.lower(), roles.Role.CONSUMER, by_rule=True
            )
            if place := await roles.find(pool, project, person.id):
                await limits.apply(gateway, place)
            log.info("Person %s: joined the open project %s", person.id, project)


async def set_rules(pool: Pool, project: str, rules: list[str]) -> None:
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO consumers (project, open) VALUES (%s, %s)"
            " ON CONFLICT (project) DO UPDATE SET open = excluded.open",
            (project, rules),
        )


async def close(gateway: Gateway, pool: Pool, project: str) -> int:
    """Who joined by themselves leaves, and who was added stays. Return how many leave."""
    await set_rules(pool, project, [])
    async with pool.connection() as connection:
        await connection.execute("DELETE FROM left_out WHERE project = %s", (project,))
        rows = await connection.execute(
            "DELETE FROM places WHERE project = %s AND by_rule RETURNING person", (project,)
        )
        gone = {row["person"] async for row in rows}
    await members.end_keys_of(gateway, project, gone)
    return len(gone)
