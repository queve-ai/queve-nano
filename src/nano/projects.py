"""The projects of Keycloak, carried to the teams of LiteLLM.

Each synchronization compares what there should be with what there is, and corrects the
differences. If one fails halfway, the next one completes it.
"""

import argparse
import asyncio
import logging
import re
import sys
from typing import Any

import httpx2

from nano.database import Pool, create_pool
from nano.identity import Person, Project, connect
from nano.settings import Settings

log = logging.getLogger("nano.projects")

LOCK = 3  # one synchronization at a time
WEEK = "7d"
PAGE = 100
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
# What the members can do with the keys of their team, and only with their own.
PERMISSIONS = ["/key/generate", "/key/delete", "/key/info", "/key/list"]
# LiteLLM adds its administrator to each team.
ADMINISTRATOR = "default_user_id"
Row = dict[str, Any]


def allowed(person: Person, domains: tuple[str, ...]) -> bool:
    """Whether they can use the platform."""
    return person.enabled and (not domains or person.email.rpartition("@")[2] in domains)


def team(project: Project) -> Row:
    """What a team has to be. `metadata` marks the teams that are ours."""
    return {
        "team_alias": project.name,
        "max_budget": project.budget,
        "budget_duration": WEEK,
        "models": list(project.models),
        "metadata": {"project": True, "labels": list(project.labels)},
        "team_member_permissions": PERMISSIONS,
    }


class Gateway:
    """The administration of LiteLLM."""

    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def get(self, path: str, **options: str) -> Any:
        answer = await self.client.get(path, params=options)
        answer.raise_for_status()
        return answer.json()

    async def post(self, path: str, **body: Any) -> Any:
        answer = await self.client.post(path, json=body)
        answer.raise_for_status()
        return answer.json()

    async def teams(self) -> dict[str, Row]:
        rows = await self.get("/team/list")
        return {row["team_id"]: row for row in rows if (row["metadata"] or {}).get("project")}

    async def users(self) -> dict[str, Row]:
        found: dict[str, Row] = {}
        page = pages = 1
        while page <= pages:
            answer = await self.get("/user/list", page=str(page), page_size=str(PAGE))
            found |= {row["user_id"]: row for row in answer["users"]}
            page, pages = page + 1, answer["total_pages"]
        return found

    async def keys(self, person: str) -> list[Row]:
        found: list[Row] = []
        page = pages = 1
        while page <= pages:
            answer = await self.get(
                "/key/list", user_id=person, return_full_object="true",
                page=str(page), size=str(PAGE),
            )  # fmt: skip
            found += answer["keys"]
            page, pages = page + 1, answer["total_pages"]
        return found


async def set_blocked(gateway: Gateway, person: str, user: Row, *, blocked: bool) -> None:
    """Block all the keys of a person, or only unblock the ones that were blocked here.

    The list is kept in the gateway before blocking, so that a key that an administrator
    blocked by hand stays blocked.
    """
    metadata = user["metadata"] or {}
    ours: list[str] = metadata.get("blocked_keys", [])
    if blocked:
        new = [key["token"] for key in await gateway.keys(person) if not key["blocked"]]
        if new:
            metadata = {**metadata, "blocked_keys": sorted({*ours, *new})}
            await gateway.post("/user/update", user_id=person, metadata=metadata)
            log.info("Person %s: %d keys blocked", person, len(new))
        for key in new:
            await gateway.post("/key/block", key=key)
    elif ours:
        for key in {key["token"] for key in await gateway.keys(person)} & set(ours):
            await gateway.post("/key/unblock", key=key)
        await gateway.post(
            "/user/update", user_id=person, metadata={**metadata, "blocked_keys": []}
        )
        log.info("Person %s: keys unblocked", person)


async def update_team(gateway: Gateway, project: Project, current: Row | None) -> set[str]:
    """Create or correct a team. Return its members."""
    wanted = team(project)
    if current is None:
        await gateway.post("/team/new", team_id=project.id, **wanted)
        log.info("Project %s created", project.id)
        return set()
    if any(current[name] != value for name, value in wanted.items()):
        await gateway.post("/team/update", team_id=project.id, **wanted)
        log.info("Project %s updated", project.id)
    if current["blocked"]:
        await gateway.post("/team/unblock", team_id=project.id)
    return {member["user_id"] for member in current["members_with_roles"]} - {ADMINISTRATOR}


async def update_members(
    gateway: Gateway, project: Project, current: set[str], domains: tuple[str, ...]
) -> None:
    people = {person.id: person for person in project.people}
    for name in current - people.keys():
        # LiteLLM also deletes their keys of this team.
        await gateway.post("/team/member_delete", team_id=project.id, user_id=name)
        log.info("Project %s: %s removed", project.id, name)
    for name in people.keys() - current:
        if allowed(people[name], domains):
            member = [{"role": "user", "user_id": name}]
            await gateway.post("/team/member_add", team_id=project.id, member=member)
            # Without a period, their spend would never start again from zero.
            await gateway.post(
                "/team/member_update", team_id=project.id, user_id=name, budget_duration=WEEK
            )
            log.info("Project %s: %s added", project.id, name)


async def synchronize(settings: Settings, pool: Pool) -> None:
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        # All of it is read before changing anything: an error here changes nothing.
        async with connect(settings) as identity:
            projects, people = await identity.projects(), await identity.people()
        headers = {"Authorization": f"Bearer {settings.gateway_key}"}
        async with httpx2.AsyncClient(
            base_url=settings.gateway_url, headers=headers, timeout=30
        ) as client:
            gateway = Gateway(client)
            teams, users = await gateway.teams(), await gateway.users()
            for name, user in users.items():
                # Also who is in no project, or was deleted, can have keys.
                metadata = user["metadata"] or {}
                if name in people and not metadata.get("person"):
                    # To recognize them if they are deleted from Keycloak.
                    user["metadata"] = metadata = {**metadata, "person": True}
                    await gateway.post("/user/update", user_id=name, metadata=metadata)
                # Any other was added by an administrator, and is not touched.
                if metadata.get("person"):
                    usable = name in people and allowed(people[name], settings.email_domains)
                    await set_blocked(gateway, name, user, blocked=not usable)
            members_now = {person for project in projects for person in project.people}
            for person in members_now:
                if person.id not in users and allowed(person, settings.email_domains):
                    await gateway.post(
                        "/user/new", user_id=person.id, user_alias=person.email,
                        user_role="internal_user", auto_create_key=False,
                        metadata={"person": True},
                    )  # fmt: skip
            for project in projects:
                members = await update_team(gateway, project, teams.get(project.id))
                await update_members(gateway, project, members, settings.email_domains)
            for name in teams.keys() - {project.id for project in projects}:
                # It is not deleted: a mistake would lose its keys and its spend.
                if not teams[name]["blocked"]:
                    await gateway.post("/team/block", team_id=name)
                    log.warning("Project %s is not in Keycloak: blocked", name)


async def repeat(settings: Settings, pool: Pool) -> None:
    while True:
        try:
            await synchronize(settings, pool)
        except Exception as problem:
            log.error("The synchronization failed: %s", problem)
        await asyncio.sleep(settings.sync_seconds)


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
    commands.add_parser("sync", help="synchronize now")


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    if args.action == "create":
        project = Project(
            args.id, args.name or args.id, args.budget, tuple(args.model), tuple(args.label)
        )
        async with connect(settings) as identity:
            owners = {email: await identity.person(email) for email in args.owner}
            missing = [email for email, person in owners.items() if person is None]
            if missing:
                message = f"They have to sign in once before: {', '.join(missing)}"
                raise ValueError(message)
            await identity.create(project, [person for person in owners.values() if person])
        print(f"Project created: {project.id}")
    async with create_pool(settings.database_url) as pool:
        await synchronize(settings, pool)
    print("Synchronized.")


def run(args: argparse.Namespace) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
