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
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx2
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from nano import hold
from nano.crypto import decrypt, encrypt
from nano.database import Pool, create_pool
from nano.gateway import Gateway, administer

from nano_nodes import managed, recipes
from nano_nodes.settings import Settings

log = logging.getLogger("nano.nodes")

BUSY = 503
CANCELLED = 130  # what a program answers after Ctrl+C
# What the gateway needs to know to choose the machines of each project.
ACCESS = ("projects", "trusted", "first")
MARGIN = timedelta(minutes=10)  # for the last answers, before the end of its hours
HOURS_SECONDS = 20
LOCK = 4  # one change of the deployments at a time
# What changes the machine of a node: two of them at once would undo each other.
ALONE = {"engine", "start", "stop", "hours", "update", "remove", "recipes"}
SECONDS = 5  # between two checks, and the longest wait for an engine
UPDATE_SECONDS = 300  # between two looks at the versions of the agents
AWAY = 15  # seconds without an answer
SPREAD = 10  # seconds until all the processes of the gateway know a change: 5, measured
# The ports are never used again: a removed node can still be connected to its own.
FIRST_PORT = 20000
MILLION = 1_000_000
# Credits for a million tokens, as in the installation.
INPUT_PRICE, OUTPUT_PRICE = 1.0, 2.0
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
ADDRESS = re.compile(r"[A-Za-z0-9.-]+:\d{1,5}")
ENGINES = {
    "vllm": "vLLM", "sglang": "SGLang", "llamacpp": "llama.cpp", "engine": "audio.cpp",
    "local": "stable-diffusion.cpp",
}  # fmt: skip
SD_MODEL = "sd-cpp-local"  # it calls all of them like this
# The gateway sends to these ones their own fields, such as the priority or the lyrics of a song.
OWN_FIELDS = {"vLLM", "SGLang", "audio.cpp", "stable-diffusion.cpp"}
# And these requests, to any engine: they are not in OpenAI, or not in the same way.
OWN_PATHS = {"rerank", "classification"}
PRICES = {"input": INPUT_PRICE, "output": OUTPUT_PRICE}
# How the gateway calls each price, and for how many units people read it.
UNITS = {
    "input": ("input_cost_per_token", MILLION),
    "output": ("output_cost_per_token", MILLION),
    "image": ("output_cost_per_image", 1),
    "character": ("input_cost_per_character", MILLION),
    "audio": ("input_cost_per_second", 3600),
    "video": ("output_cost_per_video_per_second", 60),
    "music": ("output_cost_per_second", 60),
}
# What a model is for. Without it, the one that has each price.
TYPES = (
    "chat", "embedding", "rerank", "classification", "transcription", "speech", "image", "video",
    "music",
)  # fmt: skip
PRICED = {
    "image": "image",
    "character": "speech",
    "audio": "transcription",
    "video": "video",
    "music": "music",
}
ABILITIES = {
    "images": "supports_vision",
    "reasoning": "supports_reasoning",
    "tools": "supports_function_calling",
}
# The requests that each engine has, running and waiting. Not the ones of each stage of
# vLLM-Omni, that do not change when it has nothing to do.
REQUESTS = re.compile(
    r"^(?:vllm(?:_omni)?:num_requests_(?:running|waiting)|sglang:num_(?:running|queue)_reqs"
    r"|llamacpp:requests_(?:processing|deferred))(?:\{(?![^\n]*\bstage=)[^\n]*\})? ([0-9.e+]+)$",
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


def identifier_of_model(text: str) -> str:
    if not MODEL_NAME.fullmatch(text):
        message = "use letters, digits, dots and hyphens"
        raise argparse.ArgumentTypeError(message)
    return text


def gpu_numbers(text: str) -> str:
    if not re.fullmatch(r"\d+(,\d+)*", text) or len(set(text.split(","))) != text.count(",") + 1:
        message = "use the numbers of nvidia-smi, such as 0,1"
        raise argparse.ArgumentTypeError(message)
    return text


def variable(text: str) -> tuple[str, str]:
    name, separator, value = text.partition("=")
    if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        message = "write NAME=value"
        raise argparse.ArgumentTypeError(message)
    return name, value


def recipe_address(text: str) -> str:
    try:
        return recipes.address(text)
    except ValueError as problem:
        message = "write the address of a recipe, that starts with https://"
        raise argparse.ArgumentTypeError(message) from problem


def price(text: str) -> float:
    amount = float(text)
    if not 0 <= amount < float("inf"):
        raise ValueError
    return amount


def abilities(text: str) -> set[str]:
    found = set(text.split(",")) - {"none"}
    if found - ABILITIES.keys():
        message = f"use {', '.join(ABILITIES)}, separated by commas, or none"
        raise argparse.ArgumentTypeError(message)
    return found


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--input-price", type=price, help="credits for a million tokens")
    parser.add_argument("--output-price", type=price, help="credits for a million tokens")
    parser.add_argument("--image-price", type=price, help="credits for an image")
    parser.add_argument(
        "--character-price", type=price, help="credits for a million characters, for speech"
    )
    parser.add_argument(
        "--audio-price", type=price, help="credits for an hour of audio, for transcription"
    )
    parser.add_argument("--video-price", type=price, help="credits for a minute of video")
    parser.add_argument("--music-price", type=price, help="credits for a minute of music")
    parser.add_argument("--parallel", type=int, help="requests at the same time")
    parser.add_argument(
        "--only-batches",
        action=argparse.BooleanOptionalAction,
        help="nobody can use it at once, only in a batch (default: they can)",
    )
    # What users see, to choose a model.
    parser.add_argument("--description", help="what it is good for, in a few words")
    parser.add_argument("--type", choices=TYPES, help="default: by its price, or chat")
    parser.add_argument(
        "--can", type=abilities, metavar="LIST",
        help=f"what it can do, of {', '.join(ABILITIES)}, or none. Without it, nobody knows",
    )  # fmt: skip


def add_engine_arguments(engine: argparse.ArgumentParser) -> None:
    engine.add_argument("node")
    engine.add_argument("engine", choices=managed.ENGINES, nargs="?")
    engine.add_argument(
        "--from", dest="source", type=recipe_address, metavar="URL",
        help="a recipe that somebody publishes, in place of the engine, the model and its options",
    )  # fmt: skip
    engine.add_argument("--yes", action="store_true", help="with --from: do not ask")
    engine.add_argument("--model", help="as in Hugging Face")
    engine.add_argument("--name", type=identifier_of_model, help="for people")
    engine.add_argument("--args", default="", help="other options of the engine, in one text")
    engine.add_argument("--image", default="", help="another image of the engine")
    engine.add_argument(
        "--env", type=variable, action="append", default=[], metavar="NAME=VALUE",
        help="a variable of the environment of the engine; it can be repeated",
    )  # fmt: skip
    engine.add_argument(
        "--weights",
        type=identifier_of_model,
        help="a volume of the machine with the models, made by its owner: no downloads",
    )
    which = engine.add_mutually_exclusive_group()
    which.add_argument(
        "--gpus", type=gpu_numbers, help="only these GPUs, such as 0,1 (default: all)"
    )
    which.add_argument("--no-gpu", action="store_true", help="only with llama-cpp")
    engine.add_argument("--hf-token", action="store_true", help="ask for a token of Hugging Face")
    engine.set_defaults(files=[])
    add_model_arguments(engine)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    add = commands.add_parser("add", help="add a node, and show the command for its machine")
    add.add_argument("name", type=identifier)
    add.add_argument(
        "--engine", type=address, help="its engine, seen from the machine (127.0.0.1:8000)"
    )
    add.add_argument("--engine-key", action="store_true", help="ask for the key of the engine")
    add.add_argument(
        "--managed", action="store_true", help="choose its engine from here, with Komodo"
    )
    add.add_argument("--on", metavar="NODE", help="another engine on the machine of a managed node")
    commands.add_parser("list", help="the nodes and their models")
    approve = commands.add_parser("approve", help="let people use a model of a node")
    approve.add_argument("node")
    approve.add_argument("--model", help="as the node calls it, if it has several")
    approve.add_argument("--name", help="the name for people (default: the one of the node)")
    add_model_arguments(approve)
    add_engine_arguments(commands.add_parser("engine", help="start this engine on a managed node"))
    offered = commands.add_parser("recipes", help="the published recipes for its GPU")
    offered.add_argument("node")
    offered.add_argument("--all", action="store_true", help="also the ones that are not the first")
    offered.add_argument("--type", choices=TYPES, help="only the ones of this type")
    access = commands.add_parser("access", help="choose which projects can use a node")
    access.add_argument("node")
    access.add_argument(
        "--project",
        action="append",
        default=[],
        help="only this one; can be repeated (default: all)",
    )
    access.add_argument(
        "--trusted", action="store_true", help="also the projects that only use nodes of trust"
    )
    access.add_argument("--first", default="", help="the project that goes first, of its owner")
    hours = commands.add_parser("hours", help="choose when a node can be used")
    hours.add_argument("node")
    hours.add_argument("hours", help="such as 'mon-fri 20-24, sat-sun 0-24'; empty for always")
    for name, text in {
        "owner": "show the script with which its owner takes the machine back",
        "pause": "send it nothing new, and wait for its answers",
        "stop": "pause a managed node, and stop its engine",
        "remove": "pause it, and remove it with its models",
    }.items():
        command = commands.add_parser(name, help=text)
        command.add_argument("node")
        command.add_argument("--timeout", type=int, default=600, help="seconds (default: 600)")
        if name != "pause":
            command.add_argument("--now", action="store_true", help="cut its answers in progress")
    for name, text in {
        "resume": "use it again after a pause",
        "start": "start again the engine of a managed node",
        "renew": "change its password, and show the new command",
        "update": "replace the agent of a managed node, without its owner",
    }.items():
        commands.add_parser(name, help=text).add_argument("node")
    logs = commands.add_parser("logs", help="what the engine of a managed node says")
    logs.add_argument("node")
    logs.add_argument("--lines", type=int, default=100, help="how many (default: 100)")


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


def client_options(settings: Settings, node: Row, engine: str) -> list[str]:
    """It checks the fingerprint, so it does not need the certificate."""
    return [
        "client", "--fingerprint", fingerprint(settings.encryption_key), "--tls-skip-verify",
        "--max-retry-interval", "5s", f"{settings.nodes_url}/nodes",
        f"R:0.0.0.0:{node['port']}:{engine}",
    ]  # fmt: skip


def command(settings: Settings, node: Row) -> str:
    """For the machine."""
    return " \\\n  ".join(
        (
            f"docker run --detach --restart unless-stopped --name queve-nano-{node['name']}",
            "--network host --user 65534:65534 --read-only --cap-drop ALL",
            "--security-opt no-new-privileges --log-driver local",
            f"--env AUTH={node['name']}:{node['password']}",
            settings.tunnel_image,
            " ".join(client_options(settings, node, node["engine_address"])),
        )
    )


# The engines


def requests(metrics: str) -> int | None:
    """How many the engine has, or None if it does not say it."""
    found = REQUESTS.findall(metrics)
    return int(sum(map(float, found))) if found else None


async def in_progress(client: httpx2.AsyncClient, node: Row) -> int | None:
    if node["engine"] == "audio.cpp":
        # It has no metrics. Busy, it rejects at once what does not want to wait. Free, it rejects
        # this because of its length.
        wrong = {"input": "-", "options": {"duration_sec": "none"}, "busy_timeout_ms": 1}
        body = {"model": node["models"][0]["id"], **wrong}
        return int((await client.post("/v1/audio/speech", json=body)).status_code == BUSY)
    if node["engine"] == "stable-diffusion.cpp":
        # No metrics either. It does one thing at a time, so one that is nothing has to wait.
        jobs = "/sdcpp/v1/jobs"
        answer = await client.post("/sdcpp/v1/dgl/jobs", json={"source": "fn main() { }"})
        job = f"{jobs}/{answer.raise_for_status().json()['id']}"
        await asyncio.sleep(1)
        done = (await client.get(job)).raise_for_status().json()["status"] == "completed"
        if not done:
            await client.post(f"{job}/cancel")
        return int(not done)
    answer = await client.get("/metrics")
    return requests(answer.text) if answer.is_success else None


def describe(listing: Any) -> tuple[str, list[Row]]:
    """The engine and its models, from its /v1/models."""
    models, engine = [], ""
    for item in listing["data"]:
        owner = str(item.get("owned_by", ""))
        engine = ENGINES.get(owner, owner or "unknown")
        meta = item.get("meta") or {}
        # With llama.cpp, the one of each request can be shorter than the one of the model.
        context = item.get("max_model_len") or meta.get("n_ctx") or meta.get("n_ctx_train")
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


def is_open(settings: Settings, hours: str, margin: timedelta = timedelta()) -> bool:
    now = datetime.now(ZoneInfo(settings.timezone)) + margin
    return not hours or hold.within(hold.parse(hours), now, hold.dates(settings.holidays))


async def read(settings: Settings, pool: Pool) -> list[Row]:
    async with pool.connection() as connection:
        cursor = await connection.execute(
            "SELECT id, name, engine_address, secrets, managed, coalesce(machine, name) AS machine,"
            " paused, engine, models, seen_at, projects, trusted, hours, taken, first,"
            " coalesce(seen_at > now() - make_interval(secs => %s), false) AS present"
            " FROM nodes ORDER BY name",
            (AWAY,),
        )
        rows = await cursor.fetchall()
    return [
        {
            **row,
            "label": managed.LABEL,
            **json.loads(decrypt(settings.encryption_key, bytes(row["secrets"]))),
            "port": FIRST_PORT + row["id"],
            "open": is_open(settings, row["hours"]),
            "closing": not is_open(settings, row["hours"], MARGIN),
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


async def deployments(gateway: Gateway, node: str = "") -> list[Row]:
    """The ones created here."""
    found = (await gateway.get("/model/info"))["data"]
    return [
        item for item in found
        if "node" in item["model_info"] and node in {"", item["model_info"]["node"]}
    ]  # fmt: skip


def usable_by_us(node: Row) -> bool:
    return not node["paused"] and not node["taken"]


def usable(node: Row | None, model: str) -> bool:
    return (
        node is not None
        and node["present"]
        and not node["paused"]
        and not node["taken"]
        and node["open"]
        and not node["closing"]
        and any(item["id"] == model for item in node["models"])
    )


async def follow(settings: Settings, pool: Pool) -> None:
    """Pause in the gateway the models that their nodes cannot serve, and resume the others."""
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        nodes = {node["name"]: node for node in await read(settings, pool)}
        async with administer(settings) as gateway:
            for item in await deployments(gateway):
                info = item["model_info"]
                node = nodes.get(info["node"])
                about = {key: node[key] for key in ACCESS} if node else {}
                # A managed engine only says it when it has loaded the model.
                about |= length(node, info["node_model"], info.get("type")) if node else {}
                if any(info.get(key) != value for key, value in about.items()):
                    path = f"/model/{info['id']}/update"
                    change = {"model_info": {"id": info["id"], **about}}
                    (await gateway.client.patch(path, json=change)).raise_for_status()
                blocked = not usable(node, info["node_model"])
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


async def update_agents(settings: Settings, pool: Pool) -> None:
    """After an upgrade of the platform, so that the owners do not have to do anything."""
    async with managed.connect(settings) as komodo:
        servers = await komodo.servers()
        for node in await read(settings, pool):
            server = servers.get(node["name"])
            if node["managed"] and server and managed.old(settings, server):
                async with changing(pool, node["name"]) as free:
                    if free:
                        log.warning("Node %s: its agent is replaced", node["name"])
                        await managed.update(settings, komodo, node["name"], node["label"])


async def repeat_updates(settings: Settings, pool: Pool) -> None:
    """Apart from the checks, because a machine can take minutes to download it."""
    while settings.komodo_password:
        await asyncio.sleep(UPDATE_SECONDS)
        try:
            await update_agents(settings, pool)
        except Exception as problem:
            log.error("The agents of the nodes could not be updated: %s", problem)


@asynccontextmanager
async def changing(pool: Pool, node: str) -> AsyncIterator[bool]:
    """If nothing else is changing this node. The database forgets it when a command dies."""
    who = (LOCK, node)
    async with pool.connection() as connection:
        rows = await connection.execute(
            "SELECT pg_try_advisory_lock(%s, hashtext(%s)) AS free", who
        )
        free = bool((await rows.fetchone() or {}).get("free"))
        try:
            yield free
        finally:
            if free:
                await connection.execute("SELECT pg_advisory_unlock(%s, hashtext(%s))", who)


async def keep_hours(settings: Settings, pool: Pool) -> None:
    """Start and stop the engines of the nodes with hours. A machine can be off: it tries again."""
    nodes = [node for node in await read(settings, pool) if node["managed"] and node["hours"]]
    if not nodes:
        return
    async with managed.connect(settings) as komodo:
        states = await komodo.stacks()
        for node in nodes:
            state = states.get(managed.stack_name(node["name"]))
            if node["open"] and usable_by_us(node) and state in managed.STOPPED:
                action = managed.deploy
            elif not node["open"] and state in managed.RUNNING:
                action = managed.stop
            else:
                continue
            async with changing(pool, node["name"]) as free:
                if not free:  # a command is changing it: it tries again later
                    continue
                log.info("Node %s: %s at its hours", node["name"], action.__name__)
                try:
                    await action(komodo, node["name"])
                except (ValueError, httpx2.HTTPError) as problem:
                    log.error("Node %s: %s", node["name"], problem)


async def repeat_hours(settings: Settings, pool: Pool) -> None:
    while settings.komodo_password:
        try:
            await keep_hours(settings, pool)
        except Exception as problem:
            log.error("The hours of the nodes failed: %s", problem)
        await asyncio.sleep(HOURS_SECONDS)


# The commands


def ask(text: str) -> str:
    return (getpass.getpass(f"{text}: ") if sys.stdin.isatty() else input()).strip()


async def add(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    if any(node["name"] == args.name for node in await read(settings, pool)):
        message = f"The node {args.name} already exists."
        raise ValueError(message)
    if args.on:
        args.managed = True
        machine = (await find_managed(settings, pool, args.on))["machine"]
    if args.managed and (args.engine or args.engine_key):
        message = "The engine of a managed node is chosen later, with: node engine"
        raise ValueError(message)
    values: Row = {"password": secrets.token_hex(32), "engine_key": ""}
    if args.managed:
        values["engine_key"] = f"sk-{secrets.token_hex(32)}"
        if not args.on:
            async with managed.connect(settings) as komodo:
                values["invitation"] = await managed.invite(komodo, args.name)
            values["label"] = managed.own_label(settings)
    elif args.engine_key:
        values["engine_key"] = ask("Key of the engine")
    async with pool.connection() as connection:
        await connection.execute(
            "INSERT INTO nodes (name, engine_address, managed, machine, secrets)"
            " VALUES (%s, %s, %s, %s, %s)",
            (
                args.name,
                "" if args.managed else args.engine or "127.0.0.1:8000",
                args.managed,
                machine if args.on else None,
                encrypt(settings.encryption_key, json.dumps(values)),
            ),
        )
    if args.on:
        print(f"{args.name} is on the machine of {machine}, that does not have to run anything.")
        return
    await show(settings, pool, args.name)


async def renew(settings: Settings, pool: Pool, name: str) -> None:
    node = await find(settings, pool, name)
    values = {name: node[name] for name in ("password", "engine_key", "label")}
    if node["managed"]:
        if node["machine"] != name:
            message = f"Its machine is the one of {node['machine']}."
            raise ValueError(message)
        async with managed.connect(settings) as komodo:
            values["invitation"] = await managed.invite(komodo, name)
    else:
        values["password"] = secrets.token_hex(32)
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE nodes SET secrets = %s WHERE id = %s",
            (encrypt(settings.encryption_key, json.dumps(values)), node["id"]),
        )
    await show(settings, pool, name)


# The password goes in the standard input of curl, so that `ps` does not show it to other users.
SCRIPT = """Save this on its machine, as its owner. It has the password of the node:

cat > queve-nano-mine <<'END'
#!/bin/sh
# The machine is only yours while a program runs: ./queve-nano-mine python train.py
ask() {{
  echo 'user = "{user}"' | curl --config - --silent --show-error --fail-with-body \\
    --request POST {url}/nodes/$1
}}
trap : INT  # after Ctrl+C, it gives the machine back
ask take || exit
"$@"
code=$?
ask return
exit $code
END
chmod 700 queve-nano-mine"""


async def show_owner(settings: Settings, pool: Pool, name: str) -> None:
    node = await find(settings, pool, name)
    machine = await find(settings, pool, node["machine"])
    user = f"{machine['name']}:{machine['password']}"
    print(SCRIPT.format(user=user, url=settings.nodes_url))


async def show(settings: Settings, pool: Pool, name: str) -> None:
    node = await find(settings, pool, name)
    if node["managed"]:
        print("Run this on its machine before a day passes. Whoever administers the platform")
        print("will be able to run any program on it, inside containers that do not see its")
        print("files or its other containers:\n")
        print(managed.command(settings, name, node["label"], node["invitation"]))
        return
    print("Run this on its machine. It has the password of the node:\n")
    print(command(settings, node))


def summary(node: Row, approved: list[Row], machines: set[str]) -> str:
    state = "ready" if node["present"] else "away" if node["seen_at"] else "never connected"
    if node["managed"] and not node["present"]:
        state = "starting" if approved and not node["paused"] else "without engine"
        state = state if node["machine"] in machines else "machine not connected"
    if node["paused"]:
        state = f"paused, {state}"
    if node["taken"]:
        state = f"its owner is using it, {state}"
    if node["closing"] or not node["open"]:
        state = f"outside its hours, {state}"
    if node["projects"]:
        state = f"{state}, only for {' and '.join(node['projects'])}"
    if node["trusted"]:
        state = f"{state}, of trust"
    if node["first"]:
        state = f"{state}, {node['first']} goes first"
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
    async with administer(settings) as gateway:
        approved = await deployments(gateway)
    nodes = await read(settings, pool)
    machines: set[str] = set()
    if any(node["managed"] for node in nodes) and settings.komodo_password:
        async with managed.connect(settings) as komodo:
            servers = (await komodo.servers()).items()
            machines = {name for name, server in servers if server["info"]["state"] == "Ok"}
    for node in nodes:
        own = [item for item in approved if item["model_info"]["node"] == node["name"]]
        print(summary(node, own, machines))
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


def given_prices(args: argparse.Namespace) -> Row:
    found = {side: getattr(args, f"{side}_price") for side in UNITS}
    return {side: value for side, value in found.items() if value is not None}


def prices_of(item: Row) -> Row:
    """The prices of a model of the gateway, as people read them."""
    info = item["model_info"]
    found = {side: (info.get(name) or 0) * units for side, (name, units) in UNITS.items()}
    return {side: value for side, value in found.items() if value} or dict.fromkeys(PRICES, 0)


def new_prices(given: Row, same: list[Row]) -> Row:
    """All the machines with a model have its price."""
    if given.keys() - PRICES.keys():
        return given  # and nothing for the tokens
    return (prices_of(same[0]) if same else PRICES) | given


def length(node: Row, model: str, kind: str | None) -> Row:
    """The longest text that its engine takes, if it is a model that reads text.

    LiteLLM answers the one of any machine with the same model in all of them, also in the ones that
    do not have it written. `node_context` is ours, so it is only where it was written.
    """
    context = next((item["context"] for item in node["models"] if item["id"] == model), None)
    reads = kind in {None, "chat", "embedding", "rerank", "classification"}
    if not context or not reads:
        return {}
    return {"max_input_tokens": context, "node_context": context}


def known(args: argparse.Namespace, node: Row, model: str, prices: Row, same: list[Row]) -> Row:
    """What users see of the model. What is not given is as in the other machines with it."""
    info = same[0]["model_info"] if same else {}
    kept = {"type", "description", "only_batches", *ABILITIES.values()}
    found = {name: info[name] for name in kept if info.get(name) is not None}
    by_price = next((PRICED[side] for side in prices if side in PRICED), "chat")
    found["type"] = args.type or found.get("type") or by_price
    if args.description:
        found["description"] = args.description
    if args.only_batches is not None:
        found["only_batches"] = args.only_batches
    if args.can is not None:
        found |= {field: name in args.can for name, field in ABILITIES.items()}
    return found | length(node, model, found["type"])


async def publish(  # noqa: PLR0913, PLR0917
    settings: Settings, gateway: Gateway, node: Row, model: str, args: argparse.Namespace,
    limits: Row | None = None,
) -> Row:  # fmt: skip
    """A new deployment, paused until it is checked. It returns its price."""
    name = args.name or model
    everything = (await gateway.get("/model/info"))["data"]
    same = [item for item in everything if item["model_name"] == name]
    prices = new_prices(given_prices(args), same)
    about = known(args, node, model, prices, same) | (limits or {})
    if node["engine"] == "audio.cpp" and about["type"] == "transcription":
        about["only_wav"] = True
    own = node["engine"] in OWN_FIELDS or about["type"] in OWN_PATHS
    parameters = {
        "model": f"{'hosted_vllm' if own else 'openai'}/{model}",
        "api_base": f"http://{settings.tunnel_host}:{node['port']}/v1",
        "api_key": node["engine_key"] or "none",
        **{UNITS[side][0]: value / UNITS[side][1] for side, value in prices.items()},
    }
    if args.parallel:
        parameters["max_parallel_requests"] = args.parallel
    await gateway.post(
        "/model/new",
        {
            "model_name": name,
            "litellm_params": parameters,
            "model_info": {
                **about,
                "node": node["name"],
                "node_model": model,
            },
            "blocked": True,
        },
    )
    return prices


async def approve(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    node = await find(settings, pool, args.node)
    model = choose(node, args.model)
    name = args.name or model
    async with administer(settings) as gateway:
        for item in await deployments(gateway, node["name"]):
            if item["model_name"] == name and item["model_info"]["node_model"] == model:
                message = f"{model} is already approved as {name}."
                raise ValueError(message)
        prices = await publish(settings, gateway, node, model, args)
    await follow(settings, pool)
    print(f"People can use {model}, of {node['name']}, as {name}.")
    show_prices(prices)


def show_prices(prices: Row) -> None:
    if "image" in prices:
        print(f"An image costs {prices['image']:g} credits.")
    if "character" in prices:
        print(f"A million characters cost {prices['character']:g} credits.")
    if "audio" in prices:
        print(f"An hour of audio costs {prices['audio']:g} credits.")
    for made in ("video", "music"):
        if made in prices:
            print(f"A minute of {made} costs {prices[made]:g} credits.")
    if prices.keys() & PRICES.keys():
        read, written = (prices.get(side, 0) for side in PRICES)
        print(f"A million tokens cost {read:g} credits, and {written:g} if written.")


def not_taken(node: Row) -> None:
    if node["taken"]:
        message = "Its owner is using the machine. Its engine will start when they end."
        raise ValueError(message)


async def find_managed(settings: Settings, pool: Pool, name: str) -> Row:
    node = await find(settings, pool, name)
    if not node["managed"]:
        message = f"The engine of {name} is of its owner. Add a node with --managed."
        raise ValueError(message)
    return node


async def follow_recipe(args: argparse.Namespace, settings: Settings, node: Row) -> Row:
    """Write in the options what a recipe says, if the administrator accepts it."""
    if args.engine or args.model or args.weights:
        message = "With --from, the engine and its model are the ones of the recipe."
        raise ValueError(message)
    recipe = recipes.read(await recipes.fetch(args.source))
    kind = args.type or recipe.type
    if not kind:
        message = "The recipe does not say what the model is for in a known way: write it, --type"
        raise ValueError(message)
    machine: list[recipes.Gpu] = []
    if not args.no_gpu:
        print("Looking at the GPU of the machine...", flush=True)
        async with managed.connect(settings) as komodo:
            machine = recipes.read_gpus(await managed.look_at_gpus(settings, komodo, node))
    if args.gpus and machine:
        chosen = [int(number) for number in args.gpus.split(",")]
        if max(chosen) >= len(machine):
            message = f"The machine has {len(machine)} GPUs, from 0 to {len(machine) - 1}."
            raise ValueError(message)
        machine = [machine[number] for number in chosen]
    print(recipes.describe(recipe))
    warnings = recipes.differences(recipe, machine)
    if not args.source.startswith(settings.recipes):
        site = "/".join(args.source.split("/")[:3])
        warnings.insert(0, f"You have not said that you trust {site}. The recipe says that it is"
                        f" of {recipe.publisher}, and nobody has checked it.")  # fmt: skip
    if recipe.runs_code:
        warnings.append("It runs code that comes with the model, on that machine.")
    for warning in warnings:
        print(f"WARNING: {warning}")
    if not args.yes:
        print("Start it? (y/n) ", end="", flush=True)
        if sys.stdin.readline().strip().lower() not in {"y", "yes"}:
            message = "Nothing has changed."
            raise ValueError(message)
    args.engine, args.model, args.type = recipe.engine, recipe.model, kind
    args.name = args.name or recipe.name
    args.image = args.image or recipe.image
    args.args = " ".join(filter(None, [recipe.arguments, args.args]))  # the last one wins
    args.env = [*(recipe.environment | dict(args.env)).items()]
    if not args.gpus and len(machine) > recipe.gpus:
        args.gpus = ",".join(map(str, range(recipe.gpus)))
        print(f"It uses the GPU {args.gpus}, of {len(machine)}. Choose others with --gpus.")
    args.files = recipe.files
    return dict(recipe.can) if args.can is None else {}


async def show_recipes(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    node = await find_managed(settings, pool, args.node)
    try:
        offers, others = await recipes.fetch_offers(settings.recipes)
    except ValueError as problem:
        message = (
            f"There are no recipes in {settings.recipes}: {problem} To read them from another site,"
            " write its address in .env, in RECIPES_URL, and run ./queve-nano start"
        )
        raise ValueError(message) from problem
    async with managed.connect(settings) as komodo:
        machine = recipes.read_gpus(await managed.look_at_gpus(settings, komodo, node))
    if not machine:
        message = f"The machine of {args.node} has no NVIDIA GPU, or Docker cannot use it."
        raise ValueError(message)
    own = machine[0]
    print(f"{args.node} has {len(machine)} x {own.name}, of {own.memory:g} GB.")
    found = [
        offer for offer in recipes.for_machine(offers, machine) if args.type in {None, offer.type}
    ]
    if not found:
        print(f"{settings.recipes} has no recipe for it. You can start any other model.")
        return
    if not recipes.same_gpu(found[0].gpu, own):
        print("There is none for this GPU. These ones are of a similar one, and may not work.")
    shown = found if args.all else [offer for offer in found if offer.uses] or found
    for offer in shown:
        uses = f" - recommended for {', '.join(offer.uses)}" if offer.uses else ""
        number = f", {offer.gpus} GPUs" if offer.gpus > 1 else ""
        print(f"\n{offer.title} ({offer.type}, {offer.engine}{number}){uses}\n  {offer.source}")
    if len(shown) < len(found):
        print(f"\nThere are {len(found) - len(shown)} more, with --all.")
    if left := sum(recipes.same_gpu(gpu, own) for gpu in others):
        print(f"\nThe site has {left} more for it, of engines or types that cannot start here.")
    print(f"\nTo start one: ./queve-nano node engine {args.node} --from <address>")


async def start_engine(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    """Change what a managed node runs, without cutting the answers of what it had."""
    node = await find_managed(settings, pool, args.node)
    not_taken(node)
    known_of_it: Row = {}
    if args.source:
        known_of_it = await follow_recipe(args, settings, node)
    elif not (args.engine and args.model and args.name):
        message = "Write the engine, --model and --name, or the address of a recipe with --from."
        raise ValueError(message)
    if args.no_gpu and args.engine != "llama-cpp":
        message = "Without a GPU, choose llama-cpp."
        raise ValueError(message)
    unpriced = args.engine in {"vllm-omni", "audio-cpp", "sd-cpp"} or (
        args.source and args.type in PRICED.values()
    )
    if unpriced and not given_prices(args):
        message = "Say what it costs, with the option of its price: see `node engine --help`."
        raise ValueError(message)
    if args.engine in {"audio-cpp", "sd-cpp"} and args.weights:
        message = f"{args.engine} downloads its models: it cannot use the ones of the machine."
        raise ValueError(message)
    given = given_prices(args)
    choice = {
        "engine": args.engine, "model": args.model, "name": args.name, "args": args.args,
        "image": args.image, "gpu": not args.no_gpu, "gpus": args.gpus or "",
        "weights": args.weights or "", "files": args.files, "env": dict(args.env),
        "type": args.type or next((PRICED[side] for side in given if side in PRICED), ""),
        "hf_token": ask("Token of Hugging Face") if args.hf_token else "",
    }  # fmt: skip
    tunnel = client_options(settings, node, managed.ADDRESSES[args.engine])
    config = managed.stack(settings, node, choice, tunnel)
    async with managed.connect(settings) as komodo:
        print("Its machine downloads the image, if it does not have it...", flush=True)
        await managed.prepare(komodo, node, config)
        if (await find(settings, pool, node["name"]))["present"]:
            print("It downloads the model, and the previous one goes on...", flush=True)
            await managed.fetch(komodo, node, choice)
            await drain(settings, pool, node, 600)
        print("Starting it...", flush=True)
        await managed.save(komodo, managed.stack_name(node["name"]), config)
        await managed.deploy(komodo, node["name"])
        if "invitation" in node:
            await managed.end_invitation(komodo, node["invitation"])
    await forget(pool, node)
    node["engine"] = managed.ENGINES[args.engine]
    async with administer(settings) as gateway:
        old = await deployments(gateway, node["name"])
        model = SD_MODEL if args.engine == "sd-cpp" else args.name
        # A request to change an image stops the whole engine with this model.
        falls = args.engine == "sd-cpp" and "z-image-turbo" in args.model.replace("_", "-")
        limits = {"no_edits": True} if falls else known_of_it
        prices = await publish(settings, gateway, node, model, args, limits)
        for item in old:
            await gateway.post("/model/delete", {"id": item["model_info"]["id"]})
    await set_paused(pool, node, paused=False)
    print(f"{node['name']} will serve {args.name} when it has downloaded and loaded the model.")
    show_prices(prices)


async def stop(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    node = await find_managed(settings, pool, args.node)
    if args.now:  # an engine that hangs never ends its answers
        await set_paused(pool, node, paused=True)
        await follow(settings, pool)
    else:
        await drain(settings, pool, node, args.timeout)
    async with managed.connect(settings) as komodo:
        await managed.stop(komodo, args.node)
    await forget(pool, node)
    print("Its engine is stopped.")


async def start(settings: Settings, pool: Pool, name: str) -> None:
    node = await find_managed(settings, pool, name)
    not_taken(node)
    if node["present"]:  # it would cut its answers
        message = f"The engine of {name} is already running."
        raise ValueError(message)
    async with managed.connect(settings) as komodo:
        await managed.deploy(komodo, name)
    await set_paused(pool, node, paused=False)
    print(f"The engine of {name} is starting.")


async def set_paused(pool: Pool, node: Row, *, paused: bool) -> None:
    async with pool.connection() as connection:
        await connection.execute("UPDATE nodes SET paused = %s WHERE id = %s", (paused, node["id"]))


async def set_access(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    node = await find(settings, pool, args.node)
    async with administer(settings) as gateway:
        for project in filter(None, [*args.project, args.first]):
            await gateway.get("/team/info", team_id=project)
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE nodes SET projects = %s, trusted = %s, first = %s WHERE id = %s",
            (json.dumps(args.project), args.trusted, args.first, node["id"]),
        )
    await follow(settings, pool)
    print(f"{args.node} serves {', '.join(args.project) or 'every project'}.")


async def set_hours(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    hold.parse(args.hours)
    node = await find(settings, pool, args.node)
    if node["managed"]:
        async with managed.connect(settings) as komodo:
            await managed.set_hours(komodo, args.node, args.hours)
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE nodes SET hours = %s WHERE id = %s", (args.hours, node["id"])
        )
    await follow(settings, pool)
    print(f"{args.node} can be used {args.hours or 'always'}, in the time of {settings.timezone}.")


async def forget(pool: Pool, node: Row) -> None:
    """Do not trust the last answer of an engine that is no longer there."""
    async with pool.connection() as connection:
        await connection.execute(
            "UPDATE nodes SET seen_at = now() - make_interval(secs => %s), engine = NULL,"
            " models = '[]' WHERE id = %s",
            (AWAY, node["id"]),
        )


async def drain(settings: Settings, pool: Pool, node: Row, timeout: int) -> None:
    """Pause a node, and wait until its engine has nothing left."""
    await set_paused(pool, node, paused=True)
    await follow(settings, pool)
    print(f"{node['name']} receives nothing new. Waiting for its answers...", flush=True)
    await wait_for_answers(settings, pool, node, timeout)


async def wait_for_answers(settings: Settings, pool: Pool, node: Row, timeout: int) -> None:
    deadline = time.monotonic() + timeout
    # A request can be on its way, and other processes of the gateway do not know it yet.
    quiet, enough = 0, 2 if settings.gateway_workers == 1 else SPREAD
    async with engine_client(settings, node) as client:
        while quiet < enough:
            await asyncio.sleep(1)
            try:
                left = await in_progress(client, node)
            except httpx2.TransportError:
                if not (await find(settings, pool, node["name"]))["present"]:
                    print("It is away.")
                    return
                left = 1
            if left is None:
                message = "It is paused, but its engine does not say if it has requests."
                raise ValueError(message)
            quiet = 0 if left else quiet + 1
            if time.monotonic() > deadline:
                message = "It is paused, but it still has requests."
                raise ValueError(message)
    print("It has nothing left.")


async def remove(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    name = args.node
    node = await find(settings, pool, name)
    others = [
        other["name"] for other in await read(settings, pool)
        if other["machine"] == name and other["name"] != name
    ]  # fmt: skip
    if others:
        message = f"Remove first the others of its machine: {', '.join(others)}"
        raise ValueError(message)
    if node["present"] and not args.now:
        try:
            await drain(settings, pool, node, args.timeout)
        except ValueError as problem:
            message = f"{problem} To remove it anyway, add --now."
            raise ValueError(message) from None
    if node["managed"]:
        async with managed.connect(settings) as komodo:
            await managed.remove(komodo, node)
            if "invitation" in node:
                await managed.end_invitation(komodo, node["invitation"])
    async with pool.connection() as connection:
        await connection.execute("DELETE FROM nodes WHERE id = %s", (node["id"],))
    async with administer(settings) as gateway:
        for item in await deployments(gateway, name):
            await gateway.post("/model/delete", {"id": item["model_info"]["id"]})
    if node["managed"] and node["machine"] != name:
        print(f"Node removed: {name}. The machine is still the one of {node['machine']}.")
        return
    print(f"Node removed: {name}. On its machine, run also:")
    if node["managed"]:
        print(f"  docker compose --project-name {managed.agent_name(name)} down --volumes")
        print("Its owner can also delete the models that it downloaded:")
        print("  docker volume ls --filter name=queve-nano-")
    else:
        print(f"  docker rm --force queve-nano-{name}")


async def execute(args: argparse.Namespace, settings: Settings) -> None:
    async with create_pool(settings.database_url) as pool:
        if args.action not in ALONE:
            await act(args, settings, pool)
            return
        async with changing(pool, args.node) as free:
            if not free:
                message = (
                    f"Another command is changing {args.node}. Wait until it ends, or cancel it"
                    " with Ctrl+C. If its terminal is closed: docker compose restart nodes"
                )
                raise ValueError(message)
            await act(args, settings, pool)


async def act(args: argparse.Namespace, settings: Settings, pool: Pool) -> None:
    actions = {
        "add": add, "approve": approve, "access": set_access, "hours": set_hours,
        "engine": start_engine, "recipes": show_recipes, "stop": stop, "remove": remove,
    }  # fmt: skip
    if args.action in actions:
        await actions[args.action](args, settings, pool)
        return
    match args.action:
        case "start":
            await start(settings, pool, args.node)
        case "owner":
            await show_owner(settings, pool, args.node)
        case "renew":
            await renew(settings, pool, args.node)
        case "list":
            await show_list(settings, pool)
        case "pause":
            await drain(settings, pool, await find(settings, pool, args.node), args.timeout)
            print("Its engine can be stopped.")
        case "logs":
            await find_managed(settings, pool, args.node)
            async with managed.connect(settings) as komodo:
                print(await managed.logs(komodo, args.node, args.lines))
        case "resume":
            await set_paused(pool, await find(settings, pool, args.node), paused=False)
            await follow(settings, pool)
            print(f"{args.node} is in use again.")
        case "update":
            node = await find_managed(settings, pool, args.node)
            async with managed.connect(settings) as komodo:
                machine = await find(settings, pool, node["machine"])
                await managed.update(settings, komodo, machine["name"], machine["label"])
            print(f"{args.node} replaces its agent, and its engine goes on.")


def run(args: argparse.Namespace) -> None:
    try:
        asyncio.run(execute(args, Settings()))
    except (ValueError, httpx2.HTTPError) as problem:
        sys.exit(f"nano: {problem}")
    except KeyboardInterrupt:
        print("Cancelled. ./queve-nano node list says what each node runs.", file=sys.stderr)
        sys.exit(CANCELLED)
