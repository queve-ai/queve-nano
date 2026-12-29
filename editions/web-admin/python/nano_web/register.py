"""The command that registers an application: its client in Keycloak, and where it can spend.

The account of `nano` in Keycloak can only read people. This uses the one of the administrator,
whose password the script of the platform gives only to this command.
"""

import argparse
import asyncio
import ipaddress
import json
import os
import re
import sys
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from nano.database import Pool, create_pool
from nano.gateway import PAGE, administer

from nano_web.applications import ALL, ANYWHERE, PERSONAL
from nano_web.people import read_people
from nano_web.settings import Settings

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
OFFLINE = "offline_access"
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
    projects = {part.strip() for part in args.projects.split(",")}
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
        "consentRequired": not args.trusted,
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
        rows = await connection.execute(
            "SELECT projects, sources, trusted FROM applications WHERE name = %s", (args.name,)
        )
        known = await rows.fetchone()
        if not known and await identity.find(args.name):
            message = f"{args.name} already exists in Keycloak, and is something else."
            raise ValueError(message)
        # What is not said stays as it was.
        before = known or {"sources": [], "trusted": False}
        args.sources = before["sources"] if args.sources is None else args.sources
        args.trusted = before["trusted"] if args.trusted is None else args.trusted
        # First here: if the rest fails, repeating the command ends it.
        await connection.execute(
            "INSERT INTO applications (name, url, projects, sources, trusted)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (name) DO UPDATE SET url = excluded.url,"
            " projects = excluded.projects, sources = excluded.sources, trusted = excluded.trusted",
            (args.name, args.url, projects, args.sources, args.trusted),
        )
    await identity.write_texts()
    secret = await identity.write(client(args))
    if known and not args.trusted and set(known["projects"]) != set(projects):
        await identity.forget_consents(settings, args.name)
    if known:  # What is allowed may be less now. It asks for other ones.
        await end_keys(settings, args.name)
    return secret


async def exists(pool: Pool, application: str) -> None:
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT 1 FROM applications WHERE name = %s", (application,)
        )
        if not await rows.fetchone():
            message = f"The application {application} does not exist."
            raise ValueError(message)


async def remove(settings: Settings, pool: Pool, identity: Identity, application: str) -> None:
    await exists(pool, application)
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
                    trusted = "trusted" if row["trusted"] else "each person accepts it"
                    sources = ",".join(row["sources"]) or "internal network"
                    print(row["name"], row["url"], ",".join(row["projects"]), sources, trusted,
                          sep="\t")  # fmt: skip
            return
        identity = Identity(http)
        await identity.sign_in()
        if args.action == "remove":
            await remove(settings, pool, identity, args.name)
            print(f"Application removed: {args.name}")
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


def run(args: argparse.Namespace) -> None:
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
