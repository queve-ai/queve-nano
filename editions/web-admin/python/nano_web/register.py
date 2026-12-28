"""The command that registers an application: its client in Keycloak, and where it can spend.

The account of `nano` in Keycloak can only read people. This uses the one of the administrator,
whose password the script of the platform gives only to this command.
"""

import argparse
import asyncio
import os
import re
import sys
from http import HTTPStatus
from typing import Any
from urllib.parse import urlsplit

import httpx2
from nano.database import Pool, create_pool
from nano.gateway import PAGE, administer

from nano_web.applications import ALL, PERSONAL
from nano_web.settings import Settings

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
OFFLINE = "offline_access"


def name(text: str) -> str:
    if not NAME.fullmatch(text):
        message = "use lower case letters, digits and hyphens (63 at most)"
        raise argparse.ArgumentTypeError(message)
    return text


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
    add.add_argument(
        "--projects", required=True, metavar="LIST",
        help=f"where it can spend: {PERSONAL}, {ALL} (all the ones of each person), or the"
        " identifiers of some projects, separated by commas",
    )  # fmt: skip
    add.add_argument(
        "--callback",
        default="/sign-in/callback/",
        help="where people return (default: %(default)s)",
    )
    add.add_argument(
        "--offline", action="store_true", help="it can work without the person being present"
    )
    commands.add_parser("list", help="the ones that there are")
    remove = commands.add_parser("remove", help="remove one, with its keys")
    remove.add_argument("name", type=name)


def client(args: argparse.Namespace) -> dict[str, Any]:
    """Without any permission: neither roles, nor an account of its own."""
    audience = {"included.client.audience": args.name, "access.token.claim": "true"}
    return {
        "clientId": args.name,
        "name": args.name,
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
        },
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


async def add(args: argparse.Namespace, settings: Settings, pool: Pool, identity: Identity) -> str:
    projects = list(dict.fromkeys(filter(None, map(str.strip, args.projects.split(",")))))
    async with administer(settings) as gateway:
        for project in projects:
            if project in {PERSONAL, ALL}:
                continue
            answer = await gateway.client.get("/team/info", params={"team_id": project})
            if answer.status_code == HTTPStatus.NOT_FOUND:
                message = f"The project {project} does not exist."
                raise ValueError(message)
            answer.raise_for_status()
    if not projects:
        message = "Write at least one project."
        raise ValueError(message)
    async with pool.connection() as connection:
        rows = await connection.execute("SELECT 1 FROM applications WHERE name = %s", (args.name,))
        known = await rows.fetchone()
        if not known and await identity.find(args.name):
            message = f"{args.name} already exists in Keycloak, and is something else."
            raise ValueError(message)
        # First here: if the rest fails, repeating the command ends it.
        await connection.execute(
            "INSERT INTO applications VALUES (%s, %s, %s) ON CONFLICT (name)"
            " DO UPDATE SET url = excluded.url, projects = excluded.projects",
            (args.name, args.url, projects),
        )
    secret = await identity.write(client(args))
    if known:  # What is allowed may be less now. It asks for other ones.
        await end_keys(settings, args.name)
    return secret


async def remove(settings: Settings, pool: Pool, identity: Identity, application: str) -> None:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT 1 FROM applications WHERE name = %s", (application,)
        )
        if not await rows.fetchone():
            message = f"The application {application} does not exist."
            raise ValueError(message)
    if existing := await identity.find(application):
        await identity.call("DELETE", f"clients/{existing}")
    await end_keys(settings, application)
    async with pool.connection() as connection:
        await connection.execute("DELETE FROM applications WHERE name = %s", (application,))


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    async with (
        create_pool(settings.database_url) as pool,
        httpx2.AsyncClient(base_url=settings.identity_url, timeout=30) as http,
    ):
        if args.action == "list":
            async with pool.connection() as connection:
                rows = await connection.execute("SELECT * FROM applications ORDER BY name")
                async for row in rows:
                    print(row["name"], row["url"], ",".join(row["projects"]), sep="\t")
            return
        identity = Identity(http)
        await identity.sign_in()
        if args.action == "remove":
            await remove(settings, pool, identity, args.name)
            print(f"Application removed: {args.name}")
            return
        secret = await add(args, settings, pool, identity)
    print(
        f"Application registered: {args.name}. It needs these values, and the secret is private:\n"
    )
    print(f"issuer: {settings.issuer}\nclient_id: {args.name}\nclient_secret: {secret}")


def run(args: argparse.Namespace) -> None:
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
