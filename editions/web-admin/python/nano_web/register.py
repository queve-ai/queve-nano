"""The command that registers an application: its client in Keycloak, and where it can spend.

The account of `nano` in Keycloak can only read people. This uses the one of the administrator,
whose password the script of the platform gives only to this command.
"""

import argparse
import asyncio
import ipaddress
import json
import math
import os
import re
import sys
from dataclasses import replace
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from nano.database import Pool, create_pool
from nano.gateway import PAGE, Gateway, administer

from nano_web import access, members, opening, roles
from nano_web.applications import ALL, ANYWHERE, PERSONAL
from nano_web.limits import WEEK
from nano_web.people import budget, identifier, read_people
from nano_web.settings import Settings

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
OFFLINE = "offline_access"
PROVIDER = "organization"  # its name in Keycloak
# What a person reads before accepting an application that is not trusted.
TEXTS = Path(__file__).with_name("locale") / "consent.json"


def name(text: str) -> str:
    if not NAME.fullmatch(text):
        message = "use lower case letters, digits and hyphens (63 at most)"
        raise argparse.ArgumentTypeError(message)
    return text


def networks(text: str) -> list[str]:
    try:
        found = [part.strip() for part in text.split(",") if part.strip()]
        return [part if part == ANYWHERE else str(ipaddress.ip_network(part)) for part in found]
    except ValueError as problem:
        message = f"write addresses such as 192.0.2.10 or 192.0.2.0/24, or {ANYWHERE}: {problem}"
        raise argparse.ArgumentTypeError(message) from problem


def rule(text: str) -> str:
    try:
        return access.read(text)
    except ValueError as problem:
        message = "write ana@example.org, @example.org, group:teachers or department=physics"
        raise argparse.ArgumentTypeError(message) from problem


def whole_budget(text: str) -> float:
    return math.inf if text == "none" else budget(text)


def address(text: str) -> str:
    url = urlsplit(text)
    if url.scheme not in {"http", "https"} or not url.netloc or url.path not in {"", "/"}:
        message = "write it as https://notes.example.org"
        raise argparse.ArgumentTypeError(message)
    return f"{url.scheme}://{url.netloc}"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    add = commands.add_parser("add", help="register an application, or change it")
    add.add_argument("name", type=name)
    add.add_argument("--url", type=address, required=True, help="its address")
    where = add.add_mutually_exclusive_group(required=True)
    where.add_argument(
        "--projects", metavar="LIST",
        help=f"where it can spend: {PERSONAL}, {ALL} (all the ones of each person), or the"
        " identifiers of some projects, separated by commas",
    )  # fmt: skip
    where.add_argument(
        "--own-project", action="store_true",
        help="it spends its own project, whose owners manage it, and nobody else spends it",
    )  # fmt: skip
    add.add_argument(
        "--owner", action="append", metavar="EMAIL",
        help="with --own-project: who manages its people and their limits. Repeat it for more",
    )  # fmt: skip
    add.add_argument(
        "--each-user", type=budget, metavar="CREDITS",
        help="with --own-project: the most that each consumer can spend each week. Its owners can"
        " change it",
    )  # fmt: skip
    add.add_argument(
        "--budget", type=whole_budget, metavar="CREDITS",
        help="with --own-project: the most that all of them can spend each week, or none",
    )  # fmt: skip
    add.add_argument(
        "--allow", action="append", type=rule, metavar="RULE",
        help="who can use it: ana@example.org, @example.org, group:teachers, or department=physics,"
        " which the provider of the organization sends. Repeat it for more: one is enough."
        f" {access.ANYBODY} for everybody, as at the beginning. With --own-project, at the"
        " beginning only the people of its project",
    )  # fmt: skip
    add.add_argument(
        "--callback",
        default="/sign-in/callback/",
        help="where people return (default: %(default)s)",
    )
    add.add_argument(
        "--offline", action="store_true", help="it can work without the person being present"
    )
    add.add_argument(
        "--from", dest="sources", type=networks, metavar="LIST",
        help="the addresses of the other machines from which it asks, separated by commas, or"
        f" {ANYWHERE}. Empty for only the internal network of the platform, as at the beginning",
    )  # fmt: skip
    add.add_argument(
        "--trusted", action=argparse.BooleanOptionalAction,
        help="it already tells people what it spends. If not, as at the beginning, each person has"
        " to accept it",
    )  # fmt: skip
    secret = commands.add_parser("secret", help="change its secret, and end its keys")
    secret.add_argument("name", type=name)
    commands.add_parser("list", help="the ones that there are")
    remove = commands.add_parser("remove", help="remove one, with its keys")
    remove.add_argument("name", type=name)


def client(args: argparse.Namespace) -> dict[str, Any]:
    """Without any permission: neither roles, nor an account of its own."""
    audience = {"included.client.audience": args.name, "access.token.claim": "true"}
    projects = {part.strip() for part in (args.projects or "").split(",")}
    where = "All" if ALL in projects else "Personal" if projects == {PERSONAL} else "Some"
    return {
        "clientId": args.name,
        # What a person sees. The address says better than the name whose it is.
        "name": f"{args.name} ({urlsplit(args.url).netloc})",
        "protocol": "openid-connect",
        "publicClient": False,
        "standardFlowEnabled": True,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": False,
        "fullScopeAllowed": False,
        "redirectUris": [args.url + args.callback],
        "attributes": {
            "pkce.code.challenge.method": "S256",
            "post.logout.redirect.uris": f"{args.url}/",
            "display.on.consent.screen": "true",
            "consent.screen.text": f"${{nanoSpend{where}}}",
        },
        # Its own credits have nothing to accept: an administrator has given them.
        "consentRequired": not args.trusted and not args.own_project,
        "defaultClientScopes": ["basic", "profile", "email"],
        "optionalClientScopes": [OFFLINE] if args.offline else [],
        # Keycloak only tells a client about the tokens that are for it.
        "protocolMappers": [
            {
                "name": "audience",
                "protocol": "openid-connect",
                "protocolMapper": "oidc-audience-mapper",
                "config": audience,
            }
        ],
    }


class Identity:
    """The administration of Keycloak."""

    def __init__(self, http: httpx2.AsyncClient) -> None:
        self.http = http

    async def sign_in(self) -> None:
        answer = await self.http.post(
            "/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": "admin",
                "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"],
            },
        )
        token = answer.raise_for_status().json()["access_token"]
        self.http.headers["Authorization"] = f"Bearer {token}"

    async def call(self, method: str, path: str, body: Any = None) -> httpx2.Response:
        answer = await self.http.request(method, f"/admin/realms/nano/{path}", json=body)
        return answer.raise_for_status()

    async def find(self, client: str) -> str | None:
        found = (await self.call("GET", f"clients?clientId={client}")).json()
        return found[0]["id"] if found else None

    async def write(self, wanted: dict[str, Any]) -> str:
        """Create it, or change it without ending the sessions of the people. Return its secret."""
        client = await self.find(wanted["clientId"])
        if client:
            await self.call("PUT", f"clients/{client}", wanted)
            # The previous request does not change the scopes.
            scopes = (await self.call("GET", "client-scopes")).json()
            offline = next(scope["id"] for scope in scopes if scope["name"] == OFFLINE)
            method = "PUT" if OFFLINE in wanted["optionalClientScopes"] else "DELETE"
            await self.call(method, f"clients/{client}/optional-client-scopes/{offline}")
        else:
            await self.call("POST", "clients", wanted)
            client = await self.find(wanted["clientId"])
        return str((await self.call("GET", f"clients/{client}/client-secret")).json()["value"])

    async def write_texts(self) -> None:
        for language, texts in json.loads(TEXTS.read_text(encoding="utf-8")).items():
            for key, text in texts.items():
                answer = await self.http.put(
                    f"/admin/realms/nano/localization/{language}/{key}",
                    content=text.encode(), headers={"Content-Type": "text/plain; charset=utf-8"},
                )  # fmt: skip
                answer.raise_for_status()

    async def forget_consents(self, settings: Settings, client: str) -> None:
        """Whoever had accepted something else has to be asked again."""
        for person in await read_people(settings):
            answer = await self.http.delete(f"/admin/realms/nano/users/{person}/consents/{client}")
            if answer.status_code != HTTPStatus.NOT_FOUND:
                answer.raise_for_status()

    async def keep(self, wanted: set[str]) -> None:
        """What the provider sends that some rule needs, and nothing else."""
        path = f"identity-provider/instances/{PROVIDER}/mappers"
        answer = await self.http.get(f"/admin/realms/nano/{path}")
        if answer.status_code == HTTPStatus.NOT_FOUND:  # people are created in Keycloak
            return
        existing = {
            mapper["config"]["claim"]: mapper["id"]
            for mapper in answer.raise_for_status().json()
            if mapper["name"].startswith(access.SENT)
        }
        if wanted:
            # Without it Keycloak ignores them. People can neither see nor change them.
            profile = (await self.call("GET", "users/profile")).json()
            if profile.get("unmanagedAttributePolicy") != "ADMIN_EDIT":
                changed = {**profile, "unmanagedAttributePolicy": "ADMIN_EDIT"}
                await self.call("PUT", "users/profile", changed)
        for claim in wanted - existing.keys():
            mapper = {
                "name": access.SENT + claim,
                "identityProviderAlias": PROVIDER,
                "identityProviderMapper": "oidc-user-attribute-idp-mapper",
                "config": {
                    "syncMode": "FORCE", "claim": claim, "user.attribute": access.SENT + claim,
                },
            }  # fmt: skip
            await self.call("POST", path, mapper)
        if old := existing.keys() - wanted:
            for claim in old:
                await self.call("DELETE", f"{path}/{existing[claim]}")
            await self.forget({access.SENT + claim for claim in old})

    async def forget(self, attributes: set[str]) -> None:
        first = 0
        while True:
            users = (await self.call("GET", f"users?first={first}&max={PAGE}")).json()
            for user in users:
                kept = user.get("attributes") or {}
                if attributes & kept.keys():
                    user["attributes"] = {
                        name: value for name, value in kept.items() if name not in attributes
                    }
                    await self.call("PUT", f"users/{user['id']}", user)
            first += PAGE
            if len(users) < PAGE:
                return

    async def change_secret(self, client: str) -> str:
        found = await self.find(client)
        return str((await self.call("POST", f"clients/{found}/client-secret")).json()["value"])


async def end_keys(settings: Settings, application: str) -> None:
    async with administer(settings) as gateway:
        options = {"return_full_object": "true", "size": str(PAGE)}
        found = [
            key["token"]
            for key in await gateway.pages("/key/list", "keys", **options)
            if (key["metadata"] or {}).get("application") == application
        ]
        if found:
            await gateway.post("/key/delete", {"keys": found})


async def write_project(
    gateway: Gateway, pool: Pool, settings: Settings, args: argparse.Namespace
) -> bool:
    """Create the project of an application, or change what is said of it. Return if it has a limit
    for all of them together."""
    from nano_web import projects  # noqa: PLC0415 - it also uses this one

    answer = await gateway.client.get("/team/info", params={"team_id": identifier(args.name)})
    found = None
    whole = None if args.budget == math.inf else args.budget
    if answer.status_code != HTTPStatus.NOT_FOUND:
        found = answer.raise_for_status().json()["team_info"]
        if (found["metadata"] or {}).get("application") != args.name:
            message = f"The project {args.name} already exists, and is something else."
            raise ValueError(message)
        if args.budget is not None:
            body = {"team_id": args.name, "max_budget": whole, "budget_duration": WEEK}
            await gateway.post("/team/update", body)
    elif args.each_user is None or not args.owner:
        message = (
            "Write also what each person can spend each week and who manages its project, such as"
            " --each-user 2 --owner ana@example.org"
        )
        raise ValueError(message)
    else:
        await projects.create_project(
            argparse.Namespace(
                id=args.name, name=args.name, budget=whole, owner=args.owner, model=[], label=[],
                trusted_nodes=False, application=args.name,
            ),
            settings,
        )  # fmt: skip
    if found:
        for email in args.owner or []:
            asked = argparse.Namespace(id=args.name, email=email, role=roles.Role.OWNER)
            await projects.give_role(asked, settings, pool)
    if args.each_user is not None:
        rules = replace(await roles.rules(pool, args.name), credit=args.each_user)
        await members.set_rules(settings, pool, args.name, rules, "the administrator")
    if args.allow is not None:
        await opening.set_rules(pool, args.name, list(dict.fromkeys(args.allow)))
    if args.budget is None and found:
        return found["max_budget"] is not None
    return whole is not None


def check(args: argparse.Namespace) -> None:
    if args.own_project and args.trusted is not None:
        message = "With --own-project nobody is asked, so --trusted and --no-trusted say nothing."
        raise ValueError(message)
    if not args.own_project and (args.each_user, args.budget, args.owner) != (None, None, None):
        message = "--each-user, --budget and --owner are only for one with --own-project."
        raise ValueError(message)


async def add(args: argparse.Namespace, settings: Settings, pool: Pool, identity: Identity) -> str:
    check(args)
    projects = (
        [args.name]
        if args.own_project
        else list(dict.fromkeys(filter(None, map(str.strip, args.projects.split(",")))))
    )
    async with administer(settings) as gateway:
        for project in [] if args.own_project else projects:
            if project in {PERSONAL, ALL}:
                continue
            answer = await gateway.client.get("/team/info", params={"team_id": project})
            if answer.status_code == HTTPStatus.NOT_FOUND:
                message = f"The project {project} does not exist."
                raise ValueError(message)
            owner = (answer.raise_for_status().json()["team_info"]["metadata"] or {}).get(
                "application"
            )
            if owner:
                message = f"The project {project} is only for the application {owner}."
                raise ValueError(message)
    if not projects:
        message = "Write at least one project."
        raise ValueError(message)
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT projects, own_project, rules, sources, trusted FROM applications"
            " WHERE name = %s",
            (args.name,),
        )
        known = await rows.fetchone()
        if not known and await identity.find(args.name):
            message = f"{args.name} already exists in Keycloak, and is something else."
            raise ValueError(message)
        if args.own_project:
            async with administer(settings) as gateway:
                args.whole = await write_project(gateway, pool, settings, args)
            args.allow = (await roles.rules(pool, args.name)).open
        # What is not said stays as it was.
        before = known or {"rules": [], "sources": [], "trusted": False}
        args.allow = before["rules"] if args.allow is None else args.allow
        args.allow = [] if access.ANYBODY in args.allow else list(dict.fromkeys(args.allow))
        # Who can use one with its own project is in the project: see `opening.py`.
        rules = [] if args.own_project else args.allow
        args.sources = before["sources"] if args.sources is None else args.sources
        args.trusted = before["trusted"] if args.trusted is None else args.trusted
        # First here: if the rest fails, repeating the command ends it.
        await connection.execute(
            "INSERT INTO applications (name, url, projects, own_project, rules, sources,"
            " trusted) VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (name) DO UPDATE"
            " SET url = excluded.url, projects = excluded.projects,"
            " own_project = excluded.own_project, rules = excluded.rules,"
            " sources = excluded.sources, trusted = excluded.trusted",
            (
                args.name,
                args.url,
                projects,
                args.own_project,
                rules,
                args.sources,
                args.trusted,
            ),
        )
    await identity.keep(await needed(pool))
    await identity.write_texts()
    secret = await identity.write(client(args))
    asks = not args.trusted and not args.own_project
    if known and asks and set(known["projects"]) != set(projects):
        await identity.forget_consents(settings, args.name)
    if known:  # What is allowed may be less now. It asks for other ones.
        await end_keys(settings, args.name)
    return secret


async def needed(pool: Pool) -> set[str]:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT rules FROM applications UNION ALL SELECT open FROM consumers"
        )
        return {claim async for row in rows for claim in access.claims(row["rules"])}


async def learn(settings: Settings, pool: Pool) -> None:
    """Keycloak keeps of each person what the rules need, also the ones of the open projects."""
    async with httpx2.AsyncClient(base_url=settings.identity_url, timeout=30) as http:
        identity = Identity(http)
        await identity.sign_in()
        await identity.keep(await needed(pool))


async def exists(pool: Pool, application: str) -> None:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT 1 FROM applications WHERE name = %s", (application,)
        )
        if not await rows.fetchone():
            message = f"The application {application} does not exist."
            raise ValueError(message)


async def remove(settings: Settings, pool: Pool, identity: Identity, application: str) -> bool:
    """Return if it had its own project, which stays."""
    await exists(pool, application)
    if existing := await identity.find(application):
        await identity.call("DELETE", f"clients/{existing}")
    await end_keys(settings, application)
    async with pool.connection() as connection:
        rows = await connection.execute(
            "DELETE FROM applications WHERE name = %s RETURNING own_project", (application,)
        )
        row = await rows.fetchone()
    await identity.keep(await needed(pool))
    return bool(row and row["own_project"])


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    async with (
        create_pool(settings.database_url) as pool,
        httpx2.AsyncClient(base_url=settings.identity_url, timeout=30) as http,
    ):
        if args.action == "list":
            async with pool.connection() as connection:
                rows = await connection.execute("SELECT * FROM applications ORDER BY name")
                async for row in rows:
                    asked = "trusted" if row["trusted"] else "each person accepts it"
                    asked = "nobody is asked" if row["own_project"] else asked
                    where = "its own project" if row["own_project"] else ",".join(row["projects"])
                    sources = ",".join(row["sources"]) or "internal network"
                    who = " or ".join(row["rules"]) or "everybody"
                    if row["own_project"]:
                        opened = (await roles.rules(pool, row["name"])).open
                        who = " or ".join(["the people of its project", *opened])
                    print(row["name"], row["url"], where, sources, asked, who,
                          sep="\t")  # fmt: skip
            return
        identity = Identity(http)
        await identity.sign_in()
        if args.action == "remove":
            own = await remove(settings, pool, identity, args.name)
            print(f"Application removed: {args.name}")
            if own:
                print(f"Its project, {args.name}, is still there, with its people and its spend.")
            return
        if args.action == "secret":
            await exists(pool, args.name)
            secret = await identity.change_secret(args.name)
            await end_keys(settings, args.name)
            print(f"The previous secret of {args.name} no longer works.\n\nclient_secret: {secret}")
            return
        secret = await add(args, settings, pool, identity)
    print(
        f"Application registered: {args.name}. It needs these values, and the secret is private:\n"
    )
    print(f"issuer: {settings.issuer}\nclient_id: {args.name}\nclient_secret: {secret}")
    if access.claims(args.allow):
        print(
            "\nWhat the provider of the organization sends about each person is known from the"
            " next time that they sign in to the platform."
        )
    if args.own_project:
        print(
            "\nIt receives the name and the email of who signs in, and the platform does not ask"
            " them: the application has to tell them."
        )
        print(f"\nIts owners manage its people in {settings.base_url}/portal/projects/{args.name}")
        if not args.whole:
            print(
                "There is no limit for all of them together. For safety, write one, such as"
                " --budget 200"
            )


def run(args: argparse.Namespace) -> None:
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
