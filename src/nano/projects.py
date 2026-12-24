"""The commands of the projects and the people.

A project is a team of LiteLLM, which has its members, its budget and its spend. The only
thing that LiteLLM cannot say without a commercial licence is who its owners are: they are
in the metadata of the team.
"""

import argparse
import asyncio
import logging
import re
import sys
from http import HTTPStatus

import httpx2

from nano import people
from nano.database import create_pool
from nano.settings import Settings

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
WEEK = "7d"
# What the members can do with the keys of their team, and only with their own.
PERMISSIONS = ["/key/generate", "/key/delete", "/key/info", "/key/list"]


def identifier(text: str) -> str:
    if not IDENTIFIER.fullmatch(text):
        message = "use lower case letters, digits and hyphens (63 at most)"
        raise argparse.ArgumentTypeError(message)
    return text


def budget(text: str) -> float:
    amount = float(text)
    if not 0 < amount < float("inf"):
        raise ValueError
    return amount


def add_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("create", help="create a project")
    create.add_argument("id", type=identifier, help="its identifier, which never changes")
    create.add_argument("--name", help="the name that people see (default: the identifier)")
    create.add_argument("--budget", type=budget, required=True, help="credits for each week")
    create.add_argument("--owner", action="append", required=True, metavar="EMAIL")
    create.add_argument("--model", action="append", default=[], help="default: all of them")
    create.add_argument("--label", action="append", default=[])


def add_people_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="block now the keys of who can no longer use the platform")


async def find_owners(settings: Settings, emails: list[str]) -> list[people.Person]:
    owners = []
    for email in emails:
        found = list((await people.read_people(settings, email)).values())
        if not found:
            message = f"{email} has to sign in once before."
            raise ValueError(message)
        if not people.allowed(found[0], settings.email_domains):
            message = f"{email} cannot use the platform: disabled, or from another domain."
            raise ValueError(message)
        owners.append(found[0])
    return owners


async def create_project(args: argparse.Namespace, settings: Settings) -> None:
    owners = await find_owners(settings, args.owner)
    async with people.administer(settings) as gateway:
        for owner in owners:
            answer = await gateway.client.post(
                "/user/new",
                json={
                    "user_id": owner.id,
                    "user_alias": owner.email,
                    "user_role": "internal_user",
                    "auto_create_key": False,
                    "metadata": {"person": True},
                },
            )
            if answer.status_code != HTTPStatus.CONFLICT:  # they already exist
                answer.raise_for_status()
        if (
            await gateway.client.get("/team/info", params={"team_id": args.id})
        ).status_code != HTTPStatus.NOT_FOUND:
            message = f"The project {args.id} already exists."
            raise ValueError(message)
        await gateway.post(
            "/team/new",
            team_id=args.id,
            team_alias=args.name or args.id,
            max_budget=args.budget,
            budget_duration=WEEK,
            # Without a limit, but their spend starts again from zero each week.
            team_member_budget_duration=WEEK,
            models=args.model,
            metadata={"owners": [owner.id for owner in owners], "labels": args.label},
            team_member_permissions=PERMISSIONS,
            members_with_roles=[{"role": "user", "user_id": owner.id} for owner in owners],
        )


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    if args.action == "create":
        await create_project(args, settings)
        print(f"Project created: {args.id}")
        return
    async with create_pool(settings.database_url) as pool:
        await people.check(settings, pool)
    print("People checked.")


def run(args: argparse.Namespace) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("nano").setLevel(logging.INFO)
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
