"""Projects where people join by themselves, as consumers, because they fulfil a rule.

The administrator writes the rules, which are the ones of the applications: see `access.py`. Nobody
has to add thousands of people, nor they to wait: each one joins the first time that they use it.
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


async def learn(settings: Settings, rules: list[str], person: people.Person) -> access.Known | None:
    """What Keycloak knows of a person, only if a rule needs it."""
    if not access.claims(rules):
        return None
    async with people.open_reader(settings) as reader:
        return access.Known(*await reader.data(person.id))


async def offered(
    settings: Settings, pool: Pool, person: people.Person, application: str | None = None
) -> dict[str, roles.Mine]:
    """The open projects that a person can use, and where they are not yet. They join the first time
    that they use one, and not before: its owners do not have to know who else uses the platform.
    The one of an application is only for it: `application`."""
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT project, open, have_keys, services, (SELECT count(*) FROM places"
            " WHERE places.project = consumers.project) AS people FROM consumers"
            " WHERE open <> '{}' AND NOT EXISTS (SELECT 1 FROM places"
            " WHERE places.project = consumers.project AND places.person = %(person)s)"
            " AND NOT EXISTS (SELECT 1 FROM left_out"
            " WHERE left_out.project = consumers.project AND left_out.person = %(person)s)"
            " AND CASE WHEN %(application)s::text IS NULL THEN NOT EXISTS (SELECT 1"
            " FROM applications WHERE own_project AND name = project)"
            " ELSE project = %(application)s END",
            {"person": person.id, "application": application},
        )
        found = [row async for row in rows]
    known = await learn(settings, [rule for row in found for rule in row["open"]], person)
    return {
        row["project"]: roles.Mine(
            roles.Role.CONSUMER, row["have_keys"], row["people"], tuple(row["services"])
        )
        for row in found
        if fulfils(row["open"], person, known)
    }


async def join(gateway: Gateway, pool: Pool, project: str, person: people.Person) -> None:
    email = person.email.lower()
    await roles.add(pool, project, person.id, email, roles.Role.CONSUMER, by_rule=True)
    if place := await roles.find(pool, project, person.id):
        await limits.apply(gateway, place)
    log.info("Person %s: joined the open project %s", person.id, project)


async def leave(settings: Settings, gateway: Gateway, pool: Pool, person: people.Person) -> None:
    """Take a person out of the projects that they had joined, and that are no longer for them."""
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT project, open FROM places JOIN consumers USING (project)"
            " WHERE person = %s AND by_rule",
            (person.id,),
        )
        found = [(row["project"], row["open"]) async for row in rows]
    known = await learn(settings, [rule for _, rules in found for rule in rules], person)
    for project, rules in found:
        if not fulfils(rules, person, known):
            await roles.remove(pool, project, person.id)
            await members.end_keys(gateway, project, person.id)
            log.info("Person %s: no longer fulfils the rules of the project %s", person.id, project)


async def set_rules(pool: Pool, project: str, rules: list[str]) -> None:
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO consumers (project, open) VALUES (%s, %s)"
            " ON CONFLICT (project) DO UPDATE SET open = excluded.open",
            (project, rules),
        )


async def close(gateway: Gateway, pool: Pool, project: str) -> int:
    """Who joined by themselves leaves, and who was added stays. Return how many leave. Whom an
    owner had taken out does not come back if it is open again."""
    await set_rules(pool, project, [])
    async with pool.connection() as connection:
        rows = await connection.execute(
            "DELETE FROM places WHERE project = %s AND by_rule RETURNING person", (project,)
        )
        gone = {row["person"] async for row in rows}
    await members.end_keys_of(gateway, project, gone)
    return len(gone)
