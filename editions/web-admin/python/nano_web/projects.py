"""The commands of the projects and the people.

A project is a team of LiteLLM, which has its budget, its models and its spend. Who is in it, and
with which role, is in our database: see `roles.py`.
"""

import argparse
import asyncio
import sys
from dataclasses import replace
from http import HTTPStatus

import httpx2
from nano.database import Pool, create_pool
from nano.gateway import Gateway, administer

from nano_web import access, limits, members, moving, opening, people, register, roles
from nano_web.people import budget, identifier
from nano_web.settings import Settings

WEEK = "7d"
ADMINISTRATOR = "administrator"  # in the logs
# In a trial, so that each person sees a project of their own and another one as a member.
EXAMPLES = (
    ("physics-lab", "Physics lab", "alice@example.org", "bob@example.org"),
    ("library-assistant", "Library assistant", "bob@example.org", "alice@example.org"),
)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("create", help="create a project")
    create.add_argument("id", type=identifier, help="its identifier, which never changes")
    create.add_argument("--name", help="the name that people see (default: the identifier)")
    create.add_argument("--budget", type=budget, required=True, help="credits for each week")
    create.add_argument("--owner", action="append", required=True, metavar="EMAIL")
    create.add_argument("--model", action="append", default=[], help="default: all of them")
    create.add_argument("--label", action="append", default=[])
    create.add_argument(
        "--trusted-nodes", action="store_true", help="of the lent machines, only those of trust"
    )
    create.set_defaults(application=None)

    listed = commands.add_parser("people", help="who is in a project, with their roles")
    listed.add_argument("id")
    role = commands.add_parser("role", help="add somebody to a project, or change their role")
    role.add_argument("id")
    role.add_argument("email")
    role.add_argument("role", type=roles.Role, choices=list(roles.Role))
    remove = commands.add_parser("remove", help="take somebody out of a project")
    remove.add_argument("id")
    remove.add_argument("email")
    opened = commands.add_parser("open", help="let people join a project by themselves")
    opened.add_argument("id")
    opened.add_argument(
        "--allow", action="append", required=True, type=access.read, metavar="RULE",
        help="who: any, @example.org, group:teachers, or department=physics, which the provider of"
        " the organization sends. Repeat it for more: one is enough",
    )  # fmt: skip
    opened.add_argument(
        "--each-user", type=budget, metavar="CREDITS", help="the most that each consumer can spend"
        " each week. It is needed, if its owners have not written one",
    )  # fmt: skip
    closed = commands.add_parser("close", help="nobody else joins a project by themselves")
    closed.add_argument("id")


def add_example_arguments(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(action="examples")


def add_people_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="block now the keys of who can no longer use the platform")


async def find_owners(
    settings: Settings, emails: list[str]
) -> tuple[list[people.Person], list[str]]:
    """The people, and the emails of who has never signed in."""
    owners, unknown = [], []
    for email in dict.fromkeys(email.lower() for email in emails):
        if not members.EMAIL.fullmatch(email):
            message = f"{email} is not an email."
            raise ValueError(message)
        found = list((await people.read_people(settings, email=email, exact="true")).values())
        if not (
            people.allowed(found[0], settings.email_domains)
            if found
            else people.in_domains(email, settings.email_domains)
        ):
            message = f"{email} cannot use the platform: disabled, or from another domain."
            raise ValueError(message)
        if found:
            owners.append(found[0])
        else:
            unknown.append(email)
    return owners, unknown


async def invite_owners(settings: Settings, pool: Pool, project: str, emails: list[str]) -> None:
    """They will be owners when they sign in, whenever it is: nobody else could repeat it."""
    async with pool.connection() as connection, connection.transaction():
        # The ones of a project that was deleted, with the same identifier.
        await connection.execute("DELETE FROM invitations WHERE project = %s", (project,))
        for email in emails:
            await connection.execute(
                "INSERT INTO invitations (project, email, role, expires_at)"
                " VALUES (%s, %s, 'owner', 'infinity')",
                (project, email),
            )
    # If somebody has signed in meanwhile.
    async with administer(settings) as gateway:
        for email in emails:
            for person in (await people.read_people(settings, email=email, exact="true")).values():
                await people.welcome(gateway, settings, person)
                await people.accept(gateway, pool, person)


async def add(  # noqa: PLR0913
    gateway: Gateway,
    pool: Pool,
    project: str,
    person: people.Person,
    role: roles.Role,
    *,
    credit: float | None = None,
) -> None:
    await roles.add(pool, project, person.id, person.email, role)
    if credit is not None:
        await roles.change(pool, project, person.id, role, credit)
    place = await roles.find(pool, project, person.id)
    if place:
        await limits.apply(gateway, place)


async def create_project(args: argparse.Namespace, settings: Settings) -> list[str]:
    """Return who will be an owner later, when they sign in."""
    owners, unknown = await find_owners(settings, args.owner)
    async with administer(settings) as gateway:
        for owner in owners:
            await people.welcome(gateway, settings, owner)
        if (
            await gateway.client.get("/team/info", params={"team_id": args.id})
        ).status_code != HTTPStatus.NOT_FOUND:
            message = f"The project {args.id} already exists."
            raise ValueError(message)
        await gateway.post(
            "/team/new",
            {
                "team_id": args.id,
                "team_alias": args.name or args.id,
                "max_budget": args.budget,
                "budget_duration": WEEK,
                "models": args.model,
                "metadata": {
                    "labels": args.label,
                    "trusted_nodes": args.trusted_nodes,
                    **({"application": args.application} if args.application else {}),
                },
                "team_member_permissions": people.PERMISSIONS,
            },
        )
        async with create_pool(settings.database_url) as pool:
            await limits.prepare(gateway, args.id, roles.Rules())
            await roles.set_rules(pool, args.id, roles.Rules())
            await opening.set_rules(pool, args.id, [])
            for owner in owners:
                await add(gateway, pool, args.id, owner, roles.Role.OWNER)
            await invite_owners(settings, pool, args.id, unknown)
    return unknown


async def create_examples(settings: Settings) -> None:
    for project, name, owner, member in EXAMPLES:
        args = argparse.Namespace(
            id=project,
            name=name,
            budget=20,
            owner=[owner],
            model=[],
            label=["example"],
            trusted_nodes=False,
            application=None,
        )
        await create_project(args, settings)
        (person,), _ = await find_owners(settings, [member])
        async with administer(settings) as gateway:
            await people.welcome(gateway, settings, person)
            async with create_pool(settings.database_url) as pool:
                await add(gateway, pool, project, person, roles.Role.EDITOR, credit=5)


async def check_project(gateway: Gateway, project: str) -> None:
    team = await gateway.team(project)
    if not team or not moving.is_shared(team):
        message = f"There is no shared project {project}."
        raise ValueError(message)


async def list_people(gateway: Gateway, pool: Pool, project: str) -> None:
    number = 1
    while True:
        page = await members.read(gateway, pool, project, "", number, everybody=True)
        for member in page.members:
            limit = "no limit" if member.limit is None else f"{member.limit:g}"
            print(member.email, member.role, f"{member.spend:.2f}", limit, sep="\t")
        if number >= page.last:
            break
        number += 1
    for invitation in await members.invitations(pool, project):
        print(invitation.email, invitation.role, "invited", sep="\t")


async def give_role(args: argparse.Namespace, settings: Settings, pool: Pool) -> str:
    """Also an owner, when the ones that a project had are no longer here."""
    email, role = args.email.lower(), args.role
    if not members.EMAIL.fullmatch(email):
        message = f"{email} is not an email."
        raise ValueError(message)
    place = await roles.by_email(pool, args.id, email)
    if place:
        await members.change(settings, pool, place, role, place.credit, ADMINISTRATOR)
        return f"{email} is now: {role}"
    found, unknown = await find_owners(settings, [email])
    await members.add(settings, pool, args.id, [email], role, ADMINISTRATOR)
    if unknown:
        return f"{email} will be in the project, as {role}, when they sign in for the first time."
    return f"{found[0].email} is in the project: {role}"


async def take_out(args: argparse.Namespace, settings: Settings, pool: Pool) -> str:
    email = args.email.lower()
    place = await roles.by_email(pool, args.id, email)
    if place:
        await members.remove(settings, pool, args.id, place.person, ADMINISTRATOR)
    await members.cancel(pool, args.id, email, ADMINISTRATOR)
    return f"{email} is not in the project."


async def manage_people(args: argparse.Namespace, settings: Settings) -> None:
    async with create_pool(settings.database_url) as pool:
        async with administer(settings) as gateway:
            await check_project(gateway, args.id)
            if args.action == "people":
                await list_people(gateway, pool, args.id)
                return
        change = give_role if args.action == "role" else take_out
        try:
            print(await change(args, settings, pool))
        except roles.LastOwnerError:
            message = "They are the only owner. Make somebody else an owner first."
            raise ValueError(message) from None


async def open_or_close(args: argparse.Namespace, settings: Settings) -> None:
    async with create_pool(settings.database_url) as pool:
        async with administer(settings) as gateway:
            await check_project(gateway, args.id)
            if args.action == "close":
                gone = await opening.close(gateway, pool, args.id)
                print(f"The project {args.id} is closed. {gone} people who had joined leave.")
                return
        rules = await roles.rules(pool, args.id)
        credit = args.each_user or rules.credit
        if credit is None:
            message = (
                "Without a limit for each one, anybody could spend all its credits. Write it with"
                " --each-user."
            )
            raise ValueError(message)
        # First the limit, so that nobody joins without it.
        new = replace(rules, credit=credit)
        await members.set_rules(settings, pool, args.id, new, ADMINISTRATOR)
        await opening.set_rules(pool, args.id, list(dict.fromkeys(args.allow)))
        if access.claims(args.allow):
            await register.learn(settings, pool)
    print(f"Joining the project {args.id} by themselves: {' or '.join(args.allow)}")
    print(f"Each consumer can spend {credit:g} credits each week.")
    if access.claims(args.allow):
        print("What the provider sends about each person is known from their next sign-in.")


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    if args.action in {"people", "role", "remove"}:
        await manage_people(args, settings)
        return
    if args.action in {"open", "close"}:
        await open_or_close(args, settings)
        return
    if args.action == "create":
        unknown = await create_project(args, settings)
        print(f"Project created: {args.id}")
        for email in unknown:
            print(f"{email} will be an owner when they sign in for the first time.")
        return
    if args.action == "examples":
        await create_examples(settings)
        print("Example projects created.")
        return
    async with create_pool(settings.database_url) as pool:
        await people.check(settings, pool)
    print("People checked.")


def run(args: argparse.Namespace) -> None:
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
