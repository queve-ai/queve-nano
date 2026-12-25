"""The nodes: machines that connect to the platform and lend it their engine.

Each one has a port of the tunnel, and nothing else. A model of a node is a deployment of
LiteLLM, with its price: an administrator creates it here by approving it, and it is paused
there while its node cannot serve it.
"""

import argparse
import asyncio
import base64
import getpass
import hashlib
import hmac
import json
import logging
import re
import secrets
import sys
import time
from pathlib import Path
from typing import Any

import httpx2
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from nano import people
from nano.crypto import decrypt, encrypt
from nano.database import Pool, create_pool
from nano.settings import Settings

log = logging.getLogger("nano.nodes")

LOCK = 4  # one change of the deployments at a time
SECONDS = 5  # between two checks, and the longest wait for an engine
AWAY = 15  # seconds without an answer
# The ports are never used again: a removed node can still be connected to its own.
FIRST_PORT = 20000
MILLION = 1_000_000
# Credits for a million tokens, as in the installation.
INPUT_PRICE, OUTPUT_PRICE = 1.0, 2.0
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
ADDRESS = re.compile(r"[A-Za-z0-9.-]+:\d{1,5}")
ENGINES = {"vllm": "vLLM", "sglang": "SGLang", "llamacpp": "llama.cpp"}
PRIORITIES = {"vLLM", "SGLang"}
# The requests that each engine has, running and waiting.
REQUESTS = re.compile(
    r"^(?:vllm:num_requests_(?:running|waiting)|sglang:num_(?:running|queue)_reqs"
    r"|llamacpp:requests_(?:processing|deferred))(?:\{[^\n]*\})? ([0-9.e+]+)$",
    re.MULTILINE,
)
ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551  # of the curve P-256
Row = dict[str, Any]


def identifier(text: str) -> str:
    if not IDENTIFIER.fullmatch(text):
        message = "use lower case letters, digits and hyphens (63 at most)"
        raise argparse.ArgumentTypeError(message)
    return text


def address(text: str) -> str:
    if not ADDRESS.fullmatch(text):
        message = "it is a machine and a port, such as 127.0.0.1:8000"
        raise argparse.ArgumentTypeError(message)
    return text


def price(text: str) -> float:
    amount = float(text)
    if not 0 <= amount < float("inf"):
        raise ValueError
    return amount


def add_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    add = commands.add_parser("add", help="add a node, and show the command for its machine")
    add.add_argument("name", type=identifier)
    add.add_argument(
        "--engine", type=address, default="127.0.0.1:8000", help="its engine, seen from the machine"
    )
    add.add_argument("--engine-key", action="store_true", help="ask for the key of the engine")
    commands.add_parser("list", help="the nodes and their models")
    approve = commands.add_parser("approve", help="let people use a model of a node")
    approve.add_argument("node")
    approve.add_argument("--model", help="as the node calls it, if it has several")
    approve.add_argument("--name", help="the name for people (default: the one of the node)")
    approve.add_argument("--input-price", type=price, help="credits for a million tokens")
    approve.add_argument("--output-price", type=price, help="credits for a million tokens")
    approve.add_argument("--parallel", type=int, help="requests at the same time")
    pause = commands.add_parser("pause", help="send it nothing new, and wait for its answers")
    pause.add_argument("node")
    pause.add_argument("--timeout", type=int, default=600, help="seconds (default: 600)")
    for name, text in {
        "resume": "use it again after a pause",
        "renew": "change its password, and show the new command",
        "remove": "remove it, with its models",
    }.items():
        commands.add_parser(name, help=text).add_argument("node")


# The tunnel


def server_key(secret: str) -> ec.EllipticCurvePrivateKey:
    """Always the same one, so that the nodes recognize the platform after a restoration."""
    number = int.from_bytes(hmac.digest(secret.encode(), b"tunnel", "sha512"))
    return ec.derive_private_key(number % (ORDER - 1) + 1, ec.SECP256R1())


def fingerprint(secret: str) -> str:
    public = server_key(secret).public_key()
    text = public.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
    return base64.b64encode(hashlib.sha256(base64.b64decode(text.split()[1])).digest()).decode()


def users(nodes: list[Row]) -> str:
    """What each password can open: only the port of its node."""
    return json.dumps(
        {
            f"{node['name']}:{node['password']}": [rf"^R:0\.0\.0\.0:{node['port']}$"]
            for node in nodes
        }
    )


def write(path: Path, content: bytes) -> None:
    if path.exists() and path.read_bytes() == content:
        return
    new = path.with_name(f".{path.name}")
    new.touch(mode=0o600)
    new.write_bytes(content)
    new.replace(path)


def write_tunnel(settings: Settings, nodes: list[Row]) -> None:
    directory = Path(settings.tunnel_directory)
    key = server_key(settings.encryption_key).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    write(directory / "key.pem", key)
    write(directory / "users.json", users(nodes).encode())


def command(settings: Settings, node: Row) -> str:
    """For the machine. It checks the fingerprint, so it does not need the certificate."""
    return " \\\n  ".join(
        (
            f"docker run --detach --restart unless-stopped --name queve-nano-{node['name']}",
            "--network host --user 65534:65534 --read-only --cap-drop ALL",
            "--security-opt no-new-privileges",
            f"--env AUTH={node['name']}:{node['password']}",
            f"{settings.tunnel_image} client",
            f"--fingerprint {fingerprint(settings.encryption_key)} --tls-skip-verify",
            f"--max-retry-interval 30s {settings.base_url}/nodes",
            f"R:0.0.0.0:{node['port']}:{node['engine_address']}",
        )
    )


# The engines


def requests(metrics: str) -> int | None:
    """How many the engine has, or None if it does not say it."""
    found = REQUESTS.findall(metrics)
    return int(sum(map(float, found))) if found else None


def describe(listing: Any) -> tuple[str, list[Row]]:
    """The engine and its models, from its /v1/models."""
    models, engine = [], ""
    for item in listing["data"]:
        owner = str(item.get("owned_by", ""))
        engine = ENGINES.get(owner, owner or "unknown")
        context = item.get("max_model_len") or (item.get("meta") or {}).get("n_ctx_train")
        models.append({"id": str(item["id"]), "context": context})
    return engine, models


def engine_client(settings: Settings, node: Row) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        base_url=f"http://{settings.tunnel_host}:{node['port']}",
        headers={"Authorization": f"Bearer {node['engine_key']}"} if node["engine_key"] else {},
        timeout=SECONDS,
    )


async def look(settings: Settings, pool: Pool, node: Row) -> None:
    """Ask the engine for its models, if it is there."""
    try:
        async with engine_client(settings, node) as client:
            answer = (await client.get("/v1/models")).raise_for_status()
        engine, models = describe(answer.json())
    except (httpx2.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE nodes SET seen_at = now(), engine = %s, models = %s WHERE id = %s",
            (engine, json.dumps(models), node["id"]),
        )


async def read(settings: Settings, pool: Pool) -> list[Row]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            "SELECT id, name, engine_address, secrets, paused, engine, models, seen_at,"
            " coalesce(seen_at > now() - make_interval(secs => %s), false) AS present"
            " FROM nodes ORDER BY name",
            (AWAY,),
        )
        rows = await cursor.fetchall()
    return [
        {
            **row,
            **json.loads(decrypt(settings.encryption_key, bytes(row["secrets"]))),
            "port": FIRST_PORT + row["id"],
        }
        for row in rows
    ]


async def find(settings: Settings, pool: Pool, name: str) -> Row:
    for node in await read(settings, pool):
        if node["name"] == name:
            return node
    message = f"There is no node {name}."
    raise ValueError(message)


# Their models in the gateway


async def deployments(gateway: people.Gateway, node: str = "") -> list[Row]:
    """The ones created here."""
    found = (await gateway.get("/model/info"))["data"]
    return [
        item for item in found
        if "node" in item["model_info"] and node in {"", item["model_info"]["node"]}
    ]  # fmt: skip


def usable(node: Row | None, model: str) -> bool:
    return (
        node is not None
        and node["present"]
        and not node["paused"]
        and any(item["id"] == model for item in node["models"])
    )


async def follow(settings: Settings, pool: Pool) -> None:
    """Pause in the gateway the models that their nodes cannot serve, and resume the others."""
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        nodes = {node["name"]: node for node in await read(settings, pool)}
        async with people.administer(settings) as gateway:
            for item in await deployments(gateway):
                info = item["model_info"]
                blocked = not usable(nodes.get(info["node"]), info["node_model"])
                if blocked == bool(info.get("blocked")):
                    continue
                path = "/model/block" if blocked else "/model/unblock"
                await gateway.post(path, {"model_id": info["id"]})
                state = "paused" if blocked else "in use"
                log.info("Node %s: %s is %s", info["node"], item["model_name"], state)


async def check(settings: Settings, pool: Pool) -> None:
    nodes = await read(settings, pool)
    write_tunnel(settings, nodes)
    if nodes:
        await asyncio.gather(*(look(settings, pool, node) for node in nodes))
        await follow(settings, pool)


async def repeat(settings: Settings, pool: Pool) -> None:
    while True:
        try:
            await check(settings, pool)
        except Exception as problem:
            log.error("The check of the nodes failed: %s", problem)
        await asyncio.sleep(SECONDS)


# The commands


async def add(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    engine_key = ""
    if args.engine_key:
        engine_key = (
            getpass.getpass("Key of the engine: ") if sys.stdin.isatty() else input()
        ).strip()
    values = {"password": secrets.token_hex(32), "engine_key": engine_key}
    async with pool.connection() as connection:
        cursor = await connection.execute(
            "INSERT INTO nodes (name, engine_address, secrets) VALUES (%s, %s, %s)"
            " ON CONFLICT DO NOTHING",
            (args.name, args.engine, encrypt(settings.encryption_key, json.dumps(values))),
        )
    if not cursor.rowcount:
        message = f"The node {args.name} already exists."
        raise ValueError(message)
    await show(settings, pool, args.name)


async def renew(settings: Settings, pool: Pool, name: str) -> None:
    node = await find(settings, pool, name)
    values = {"password": secrets.token_hex(32), "engine_key": node["engine_key"]}
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE nodes SET secrets = %s WHERE id = %s",
            (encrypt(settings.encryption_key, json.dumps(values)), node["id"]),
        )
    await show(settings, pool, name)


async def show(settings: Settings, pool: Pool, name: str) -> None:
    node = await find(settings, pool, name)
    print("Run this on its machine. It has the password of the node:\n")
    print(command(settings, node))


def summary(node: Row, approved: list[Row]) -> str:
    state = "ready" if node["present"] else "away" if node["seen_at"] else "never connected"
    if node["paused"]:
        state = f"paused, {state}"
    names: dict[str, list[str]] = {}
    for item in approved:
        names.setdefault(item["model_info"]["node_model"], []).append(item["model_name"])
    contexts = {item["id"]: item["context"] for item in node["models"]}
    parts = [node["name"], state, node["engine"] or "-"]
    for model in [*contexts, *(name for name in names if name not in contexts)]:
        size = f" ({contexts[model]} tokens)" if contexts.get(model) else ""
        gone = "" if model in contexts else " (not in the node)"
        uses = f"as {', '.join(names[model])}" if model in names else "to approve"
        parts.append(f"{model}{size}{gone}: {uses}")
    return "  ".join(parts)


async def show_list(settings: Settings, pool: Pool) -> None:
    async with people.administer(settings) as gateway:
        approved = await deployments(gateway)
    nodes = await read(settings, pool)
    for node in nodes:
        print(summary(node, [i for i in approved if i["model_info"]["node"] == node["name"]]))
    if not nodes:
        print("There are no nodes.")


def choose(node: Row, model: str | None) -> str:
    models = [item["id"] for item in node["models"]]
    if not models:
        message = f"The node {node['name']} has no models yet."
        raise ValueError(message)
    if model in models:
        return str(model)
    if model is None and len(models) == 1:
        return str(models[0])
    message = f"Choose one with --model: {', '.join(models)}"
    raise ValueError(message)


async def approve(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    node = await find(settings, pool, args.node)
    model = choose(node, args.model)
    name = args.name or model
    async with people.administer(settings) as gateway:
        same = [i for i in (await gateway.get("/model/info"))["data"] if i["model_name"] == name]
        mine = {(i["model_info"].get("node"), i["model_info"].get("node_model")) for i in same}
        if (node["name"], model) in mine:
            message = f"{model} is already approved as {name}."
            raise ValueError(message)
        # All the machines with a model have its price.
        info = same[0]["model_info"] if same else {}
        prices = {}
        for side, given, default in (
            ("input", args.input_price, INPUT_PRICE),
            ("output", args.output_price, OUTPUT_PRICE),
        ):
            current = (info.get(f"{side}_cost_per_token") or 0) * MILLION if same else default
            prices[side] = current if given is None else given
        parameters = {
            # Only these ones know the priorities.
            "model": f"{'hosted_vllm' if node['engine'] in PRIORITIES else 'openai'}/{model}",
            "api_base": f"http://{settings.tunnel_host}:{node['port']}/v1",
            "api_key": node["engine_key"] or "none",
            **{f"{side}_cost_per_token": value / MILLION for side, value in prices.items()},
        }
        if args.parallel:
            parameters["max_parallel_requests"] = args.parallel
        await gateway.post(
            "/model/new",
            {
                "model_name": name,
                "litellm_params": parameters,
                "model_info": {"node": node["name"], "node_model": model},
                "blocked": True,  # until it is checked
            },
        )
    await follow(settings, pool)
    print(f"People can use {model}, of {node['name']}, as {name}.")
    print(
        f"A million tokens cost {prices['input']:g} credits, and {prices['output']:g} if written."
    )


async def set_paused(pool: Pool, node: Row, *, paused: bool) -> None:
    async with pool.connection() as connection:
        await connection.execute("UPDATE nodes SET paused = %s WHERE id = %s", (paused, node["id"]))


async def pause(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    node = await find(settings, pool, args.node)
    await set_paused(pool, node, paused=True)
    await follow(settings, pool)
    print(f"{node['name']} receives nothing new. Waiting for its answers...", flush=True)
    deadline = time.monotonic() + args.timeout
    # Twice, because a request can be on its way.
    quiet = 0
    async with engine_client(settings, node) as client:
        while quiet < 2:  # noqa: PLR2004
            await asyncio.sleep(1)
            try:
                left = requests((await client.get("/metrics")).raise_for_status().text)
            except httpx2.TransportError:
                if not (await find(settings, pool, args.node))["present"]:
                    print("It is away.")
                    return
                left = 1
            except httpx2.HTTPStatusError:
                left = None
            if left is None:
                message = "It is paused, but its engine does not say if it has requests."
                raise ValueError(message)
            quiet = 0 if left else quiet + 1
            if time.monotonic() > deadline:
                message = "It is paused, but it still has requests."
                raise ValueError(message)
    print("Its engine can be stopped.")


async def remove(settings: Settings, pool: Pool, name: str) -> None:
    node = await find(settings, pool, name)
    async with pool.connection() as connection:
        await connection.execute("DELETE FROM nodes WHERE id = %s", (node["id"],))
    async with people.administer(settings) as gateway:
        for item in await deployments(gateway, name):
            await gateway.post("/model/delete", {"id": item["model_info"]["id"]})
    print(f"Node removed: {name}. Remove also its container, queve-nano-{name}.")


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    async with create_pool(settings.database_url) as pool:
        match args.action:
            case "add":
                await add(args, settings, pool)
            case "list":
                await show_list(settings, pool)
            case "approve":
                await approve(args, settings, pool)
            case "pause":
                await pause(args, settings, pool)
            case "resume":
                await set_paused(pool, await find(settings, pool, args.node), paused=False)
                await follow(settings, pool)
                print(f"{args.node} is in use again.")
            case "renew":
                await renew(settings, pool, args.node)
            case "remove":
                await remove(settings, pool, args.node)


def run(args: argparse.Namespace) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
