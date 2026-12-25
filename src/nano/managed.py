"""The nodes whose engine is chosen here: Komodo starts it on their machine.

What is started on each one is a recipe of `engines/`, the same as on any other machine, and
the tunnel. The agent of Komodo on the node controls its Docker, and so the machine.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import x25519

from nano.init import LLAMA_CPP_GPU, SHARE
from nano.settings import Settings

ENGINES = {"vllm": "vLLM", "sglang": "SGLang", "llama-cpp": "llama.cpp"}
DAY = 86400
DEPLOY_SECONDS = 1800  # the image of an engine can be 20 GB
Row = dict[str, Any]


class Komodo:
    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def call(self, path: str, **options: Any) -> Any:
        answer = await self.client.post(path, json=options)
        return answer.raise_for_status().json()

    async def servers(self) -> dict[str, Row]:
        found = await self.call("/read/ListServers", query={}, limit=0)
        return {server["name"]: server for server in found}

    async def exists(self, stack: str) -> bool:
        found = await self.call("/read/ListStacks", query={}, limit=0)
        return any(item["name"] == stack for item in found)

    async def execute(self, action: str, stack: str) -> None:
        """Wait until it ends, and fail with what the machine said."""
        update = await self.call(f"/execute/{action}", stack=stack, services=[])
        deadline = time.monotonic() + DEPLOY_SECONDS
        while update["status"] != "Complete":
            if time.monotonic() > deadline:
                message = "The machine is still working. Look at it in Komodo."
                raise ValueError(message)
            await asyncio.sleep(1)
            update = await self.call("/read/GetUpdate", id=update["_id"]["$oid"])
        if not update["success"]:
            logs = [log["stderr"] or log["stdout"] for log in update["logs"] if not log["success"]]
            message = "\n".join(["The machine could not do it:", *logs])
            raise ValueError(message)


@asynccontextmanager
async def connect(settings: Settings) -> AsyncIterator[Komodo]:
    if not settings.komodo_password:
        message = "Choose MANAGED_NODES=yes in .env, and run ./queve-nano start"
        raise ValueError(message)
    async with httpx2.AsyncClient(base_url=settings.komodo_url, timeout=60) as client:
        credentials = {"username": "admin", "password": settings.komodo_password}
        answer = await client.post("/auth/login/LoginLocalUser", json=credentials)
        token = answer.raise_for_status().json()["data"]["jwt"]
        client.headers["Authorization"] = f"Bearer {token}"
        yield Komodo(client)


def public_key(private: str) -> str:
    """With it, an agent only obeys this platform."""
    key = x25519.X25519PrivateKey.from_private_bytes(private.encode()).public_key()
    text = key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    return "".join(text.splitlines()[1:-1])


async def invite(komodo: Komodo, name: str) -> Row:
    """A key with which its machine can join, during one day."""
    if name in await komodo.servers():
        message = f"Komodo already has a machine called {name}."
        raise ValueError(message)
    expires = int(time.time() + DAY) * 1000
    created = await komodo.call("/write/CreateOnboardingKey", name=name, expires=expires)
    return {"key": created["private_key"], "id": created["created"]["public_key"]}


async def end_invitation(komodo: Komodo, invitation: Row) -> None:
    keys = await komodo.call("/read/ListOnboardingKeys")
    if any(key["public_key"] == invitation["id"] for key in keys):
        await komodo.call("/write/DeleteOnboardingKey", public_key=invitation["id"])


def command(settings: Settings, name: str, invitation: Row) -> str:
    """For the machine. It checks the key of the platform, so it does not need the certificate."""
    variables = {
        "PERIPHERY_CORE_ADDRESS": f"wss://{urlsplit(settings.base_url).netloc}",
        "PERIPHERY_CORE_TLS_INSECURE_SKIP_VERIFY": "true",
        "PERIPHERY_CORE_PUBLIC_KEYS": public_key(settings.komodo_key),
        "PERIPHERY_CONNECT_AS": name,
        "PERIPHERY_ONBOARDING_KEY": invitation["key"],
        "PERIPHERY_SERVER_ENABLED": "false",
        "PERIPHERY_DISABLE_TERMINALS": "true",
        "PERIPHERY_DISABLE_CONTAINER_TERMINALS": "true",
    }
    return " \\\n  ".join(
        (
            f"docker run --detach --restart unless-stopped --name queve-nano-agent-{name}",
            "--network host --cap-drop ALL --security-opt no-new-privileges",
            "--volume /var/run/docker.sock:/var/run/docker.sock",
            f"--volume queve-nano-agent-{name}:/etc/komodo",
            f"--volume queve-nano-agent-{name}-keys:/config/keys",
            *(f"--env {variable}={value}" for variable, value in variables.items()),
            settings.agent_image,
        )
    )


def quote(value: str) -> str:
    """For the file of variables of Docker Compose."""
    if "\n" in value or "\r" in value:
        message = "A value cannot have several lines."
        raise ValueError(message)
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")
    return f'"{escaped}"'


def stack_name(node: str) -> str:
    return f"queve-nano-{node}"


def compose_file(recipe: str, tunnel_image: str, tunnel: list[str]) -> str:
    """The recipe of the engine, and the tunnel next to it."""
    service = f"""services:
  tunnel:
    image: {tunnel_image}
    restart: unless-stopped
    network_mode: host
    command: {json.dumps(tunnel)}
    environment:
      AUTH: ${{NODE_PASSWORD}}
    user: "65534:65534"
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
"""
    start, mark, rest = recipe.partition("\nservices:\n")
    if not mark:
        message = "The recipe has no services."
        raise ValueError(message)
    return f"{start}\n{service}{rest}"


def stack(settings: Settings, node: Row, choice: Row, tunnel: list[str]) -> Row:
    host, _, port = node["engine_address"].rpartition(":")
    image = choice["image"]
    if not image and choice["engine"] == "llama-cpp" and choice["gpu"]:
        image = LLAMA_CPP_GPU
    variables = {
        "MODEL": choice["model"],
        "MODEL_NAME": choice["name"],
        "ENGINE_ARGS": choice["args"],
        "ENGINE_IMAGE": image,
        "ENGINE_RUNTIME": "nvidia" if choice["gpu"] else "runc",
        "ENGINE_API_KEY": node["engine_key"],
        "ENGINE_BIND": host,
        "ENGINE_PORT": port,
        "HF_TOKEN": choice["hf_token"],
        "NODE_PASSWORD": f"{node['name']}:{node['password']}",
    }
    recipe = Path(SHARE, "engines", choice["engine"], "compose.yaml").read_text(encoding="utf-8")
    return {
        "server": node["name"],
        "file_contents": compose_file(recipe, settings.tunnel_image, tunnel),
        "environment": "".join(f"{key}={quote(value)}\n" for key, value in variables.items()),
        # Only what an administrator decides.
        "poll_for_updates": False,
        "auto_update": False,
    }


async def deploy(komodo: Komodo, node: str, config: Row) -> None:
    server = (await komodo.servers()).get(node)
    if server is None or server["info"]["state"] != "Ok":
        message = f"The machine of {node} is not connected."
        raise ValueError(message)
    name = stack_name(node)
    if await komodo.exists(name):
        await komodo.call("/write/UpdateStack", id=name, config=config)
    else:
        await komodo.call("/write/CreateStack", name=name, config=config)
    await komodo.execute("DeployStack", name)


async def remove(komodo: Komodo, node: str) -> None:
    name = stack_name(node)
    server = (await komodo.servers()).get(node)
    if await komodo.exists(name):
        if server and server["info"]["state"] == "Ok":
            await komodo.execute("DestroyStack", name)
        await komodo.call("/write/DeleteStack", id=name)
    if server:
        await komodo.call("/write/DeleteServer", id=server["id"])
