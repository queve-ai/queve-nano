"""The nodes whose engine is chosen here: Komodo starts it on their machine.

What is started on each one is a recipe of `editions/models-api/engines/`, the same as on any other
machine, and the tunnel. The agent of Komodo on the node only reaches its Docker through a filter,
Sockguard, that denies whatever these recipes do not need: see `nodes/sockguard`, next to it.
"""

import asyncio
import hashlib
import json
import re
import shlex
import textwrap
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import x25519
from nano.release import LLAMA_CPP_GPU, SHARE

from nano_nodes.settings import Settings

ENGINES = {
    "vllm": "vLLM",
    "vllm-omni": "vLLM",
    "sglang": "SGLang",
    "llama-cpp": "llama.cpp",
    "audio-cpp": "audio.cpp",
    "sd-cpp": "stable-diffusion.cpp",
}
# Where each recipe listens, inside its network.
ADDRESSES = {
    "vllm": "vllm:8000",
    "vllm-omni": "vllm-omni:8000",
    "sglang": "sglang:8000",
    "llama-cpp": "llama-cpp:8080",
    "audio-cpp": "audio-cpp:8080",
    "sd-cpp": "sd-cpp:8000",
}
# What audio.cpp calls each type of model.
TASKS = {"transcription": "asr", "speech": "tts", "music": "gen"}
DAY = 86400
DEPLOY_SECONDS = 1800  # the image of an engine can be 20 GB
RUNTIME = re.compile(r"^    runtime: .*\n", re.MULTILINE)
# A volume that the owner of the machine has made. The engine only reads it, and asks nobody else.
WEIGHTS = {
    "    environment:\n": '      HF_HUB_OFFLINE: "1"\n      LLAMA_ARG_OFFLINE: "1"\n',
    "    volumes:\n": "      - weights:/root/.cache/huggingface/hub:ro\n",
    "\nvolumes:\n": "  weights:\n    external: true\n    name: {volume}\n",
}
RESTART = re.compile(r"\brestart: .*")
# The states of an engine in Komodo that its hours can change.
STOPPED, RUNNING = {"down", "stopped"}, {"running", "restarting", "unhealthy"}
PORTS = re.compile(r"^    ports:\n(?:      .*\n)+", re.MULTILINE)
# What only the owner of the machine can change. It has the same user as Docker, and nothing else.
GUARD = """\
  guard:
    image: {image}
    restart: unless-stopped
    logging: {{ driver: local }}
    user: "0:0"
    network_mode: none
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    configs:
      - {{ source: policy, target: /etc/sockguard/sockguard.yaml }}
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - guard:/guard
"""
POLICY = """\
configs:
  policy:
    content: |
{policy}
"""
# What the platform can change through the filter, that looks at the label.
AGENT = """\
services:
  agent:
    image: {image}
    restart: unless-stopped
    logging: {{ driver: local }}
    labels: &own {{ com.sockguard.owner: {label} }}
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    environment:
{environment}
    volumes:
      - guard:/guard
      - data:/etc/komodo
      - keys:/config/keys
volumes:
  data: {{ labels: *own }}
  guard: {{ labels: *own }}
  keys: {{ labels: *own }}
networks:
  default: {{ labels: *own }}
"""
# The files of a recipe that somebody publishes, before the engine starts.
DOWNLOAD = """\
    entrypoint:
      - bash
      - -ec
      - |
{files}        exec /app/llama-server "$$@"
      - llama-cpp
"""
# With the files of a recipe, these engines receive the ones of the model as options.
DOWNLOAD_AUDIO = """\
    entrypoint:
      - bash
      - -ec
      - |
{files}        exec ./audiocpp_server --model "$$MODEL" "$$@"
      - audio-cpp
"""
# Its image has nothing else to download with.
DOWNLOAD_IMAGES = """\
    entrypoint:
      - bash
      - -ec
      - |
        for file in $$FILES; do
          IFS="|" read -r url path sum <<< "$$file"
          echo "# model-source: path: \\"$$path\\", url: \\"$$url\\", sha256: $$sum"
        done > /tmp/files.dgl
        echo 'fn main() {{ }}' >> /tmp/files.dgl
        /sd-cli -M dgl --script /tmp/files.dgl --autodl on --allow-download-dir /models
        origins=$$(seq -s , -f 'http://tunnel:%g' 20000 21999)
        exec /sd-server --cors-origins "$$origins" "$$@"
      - sd-cpp
"""
DOWNLOADS = {"audio-cpp": DOWNLOAD_AUDIO, "sd-cpp": DOWNLOAD_IMAGES}
# The one of the engine, up to its options.
ENTRYPOINT = re.compile(r"^    entrypoint:\n.*?(?=^    command:)", re.MULTILINE | re.DOTALL)
FILES = """\
        for file in $$FILES; do
          IFS="|" read -r url path sum <<< "$$file"
          [ ! -e "$$path" ] || continue
          echo "Downloading $$path"
          mkdir -p "$${path%/*}"
          curl --fail --silent --show-error --location --retry 5 --continue-at - \\
            $${HF_TOKEN:+--header "Authorization: Bearer $$HF_TOKEN"} --output "$$path.part" "$$url"
          if [ "$$sum" != - ] && ! echo "$$sum  $$path.part" | sha256sum --check --quiet; then
            rm "$$path.part"
            echo "$$path is not the file of the recipe"
            exit 1
          fi
          mv "$$path.part" "$$path"
        done
"""
# The model of the next engine, while the previous one goes on. With the image of the engine, that
# has what it needs, and in the volume where the engine looks for it. Its last line is FETCHED.
FETCH = """\
services:
  download:
    image: {image}
    pull_policy: missing
    restart: "no"
    logging: {{ driver: local }}
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    environment:
{environment}
    entrypoint: [bash, -ec, {script}]
    volumes:
      - models:{place}
volumes:
  models: {{ name: {volume} }}
"""
FETCHED = "nano: the model is here"
HUB = """\
python3 -c 'import os, sys
from huggingface_hub import snapshot_download as get
try:
    get(os.environ["MODEL"], revision=os.environ["REVISION"] or None)
except Exception as problem:
    sys.exit(" ".join(f"{type(problem).__name__}: {problem}".split()))'
"""
# How to download with each image, and where. The others are small, or download in their own way.
FETCHERS = {
    "vllm": (HUB, "/root/.cache/huggingface"),
    "vllm-omni": (HUB, "/root/.cache/huggingface"),
    "sglang": (HUB, "/root/.cache/huggingface"),
    "llama-cpp": ('/app/llama download --hf-repo "$MODEL"\n', "/root/.cache"),
}
DEFAULT_IMAGE = re.compile(r"^    image: \$\{ENGINE_IMAGE:-(.+)\}$", re.MULTILINE)
FETCH_SECONDS = 6 * 3600
FETCH_LOOK = 5  # seconds between two looks
ENDED = 4  # looks without it running, and without its last line
# What the machine has. Its agent is already there, so nothing is downloaded.
LOOK = """\
services:
  gpu:
    image: {image}
    entrypoint:
      - sh
      - -c
      - >-
        nvidia-smi --query-gpu=name,memory.total,compute_cap --format=csv,noheader,nounits
        && grep MemTotal /proc/meminfo
    restart: "no"
    network_mode: none
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    gpus: [{{ driver: nvidia, count: all }}]
"""
LOOK_SECONDS = 20
# An agent cannot replace itself: this does it from outside, once.
UPDATE = """\
services:
  update:
    image: {image}
    entrypoint: [sh, -c]
    command:
      - |
        sleep 5
        printf %s "$$FILE" | docker compose --project-name {project} --file - up --detach agent
        docker rm --force "$$HOSTNAME"
    network_mode: none
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    environment:
      DOCKER_HOST: unix:///guard/docker.sock
      FILE: {file}
    volumes:
      - guard:/guard
volumes:
  guard: {{ external: true, name: {project}_guard }}
"""
# Of the machines that joined before each platform had its own. Their filter still looks for it.
LABEL = "queve-nano"
Row = dict[str, Any]


BUSY = "Resource is busy"  # what Komodo says while it does something else with an engine


class Komodo:
    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def call(self, path: str, **options: Any) -> Any:
        answer = await self.client.post(path, json=options)
        return answer.raise_for_status().json()

    async def servers(self) -> dict[str, Row]:
        found = await self.call("/read/ListServers", query={}, limit=0)
        return {server["name"]: server for server in found}

    async def stacks(self) -> dict[str, str]:
        """The state of each one, such as `running` or `down`."""
        found = await self.call("/read/ListStacks", query={}, limit=0)
        return {item["name"]: str(item["info"]["state"]) for item in found}

    async def exists(self, stack: str) -> bool:
        return stack in await self.stacks()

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
            said = re.sub(r"</?span[^>]*>", "", "\n".join(logs))  # it is for a page
            message = (
                "Its machine is still ending the previous command. Wait a moment, and repeat it."
                if BUSY in said
                else f"The machine could not do it:\n{said}"
            )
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


def agent_name(node: str) -> str:
    return f"queve-nano-agent-{node}"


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


def own_label(settings: Settings) -> str:
    """What this platform creates on the machines. Another one, on the same machine, has its own."""
    return f"{LABEL}-{hashlib.sha256(public_key(settings.komodo_key).encode()).hexdigest()[:8]}"


def agent(settings: Settings, name: str, label: str, invitation: str = "") -> str:
    """Its file of Docker Compose. After the invitation, it uses the key that it has."""
    variables = {
        "DOCKER_HOST": "unix:///guard/docker.sock",
        "PERIPHERY_CORE_ADDRESS": f"wss://{urlsplit(settings.nodes_url).netloc}",
        # It checks the key of the platform, so it does not need the certificate.
        "PERIPHERY_CORE_TLS_INSECURE_SKIP_VERIFY": "true",
        "PERIPHERY_CORE_PUBLIC_KEYS": public_key(settings.komodo_key),
        "PERIPHERY_CONNECT_AS": name,
        "PERIPHERY_SERVER_ENABLED": "false",
        "PERIPHERY_DISABLE_TERMINALS": "true",
        "PERIPHERY_DISABLE_CONTAINER_TERMINALS": "true",
    }
    if invitation:
        variables["PERIPHERY_ONBOARDING_KEY"] = invitation
    environment = "\n".join(f"      {key}: {json.dumps(text)}" for key, text in variables.items())
    return AGENT.format(image=settings.agent_image, environment=environment, label=label)


def command(settings: Settings, name: str, label: str, invitation: Row) -> str:
    """For the machine: the agent, which only reaches Docker through the filter."""
    policy = Path(SHARE, "sockguard", "managed-node.yaml").read_text(encoding="utf-8")
    policy = policy.replace(f"owner: {LABEL},", f"owner: {label},")
    lines = [f"      {x}" for x in policy.splitlines() if not x.lstrip().startswith("#")]
    guard = GUARD.format(image=settings.guard_image)
    services, mark, rest = agent(settings, name, label, invitation["key"]).partition("services:\n")
    file = "".join([services, mark, guard, rest, POLICY.format(policy="\n".join(lines))])
    return (
        f"docker compose --project-name {agent_name(name)} --file - up --detach <<'END'\n{file}END"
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


def devices(gpus: str) -> str:
    """All the GPUs of the machine, or only these ones, such as 0,1."""
    chosen = f"device_ids: {json.dumps(gpus.split(','))}" if gpus else "count: all"
    return f"    gpus: [{{ driver: nvidia, {chosen} }}]\n"


def with_weights(recipe: str, volume: str) -> str:
    for section, more in WEIGHTS.items():
        recipe = recipe.replace(section, section + more.format(volume=volume), 1)
    return recipe


def compose_file(
    recipe: str, tunnel_image: str, tunnel: list[str], *, gpu: bool, gpus: str = ""
) -> str:
    """The recipe of the engine, without ports of the machine, and the tunnel next to it.

    It asks Docker for the GPU, and not for the runtime of NVIDIA, that the machine may not have in
    its configuration.
    """
    service = f"""services:
  tunnel:
    image: {tunnel_image}
    pull_policy: missing
    restart: unless-stopped
    logging: {{ driver: local }}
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
    # An image that is only on the machine cannot be downloaded.
    options = "    pull_policy: missing\n" + (devices(gpus) if gpu else "")
    rest = RUNTIME.sub(options, PORTS.sub("", rest))
    return f"{start}\n{service}{rest}"


def restarts(contents: str, hours: str) -> str:
    """With hours, only the platform starts it, and not Docker when the machine is turned on."""
    return RESTART.sub('restart: "no"' if hours else "restart: unless-stopped", contents)


async def set_hours(komodo: Komodo, node: str, hours: str) -> None:
    """For the next time that its engine starts."""
    name = stack_name(node)
    if await komodo.exists(name):
        contents = (await komodo.call("/read/GetStack", stack=name))["config"]["file_contents"]
        await save(komodo, name, {"file_contents": restarts(contents, hours)})


def stack(settings: Settings, node: Row, choice: Row, tunnel: list[str]) -> Row:
    image = choice["image"]
    if not image and choice["engine"] == "llama-cpp" and choice["gpu"]:
        image = LLAMA_CPP_GPU
    variables = {
        "MODEL": choice["model"],
        "MODEL_NAME": choice["name"],
        "ENGINE_ARGS": choice["args"],
        "ENGINE_TASK": TASKS.get(choice.get("type", ""), "gen"),
        "ENGINE_IMAGE": image,
        "ENGINE_GPUS": choice["gpus"],
        "ENGINE_API_KEY": node["engine_key"],
        "HF_TOKEN": choice["hf_token"],
        "NODE_PASSWORD": f"{node['name']}:{node['password']}",
    }
    recipe = Path(SHARE, "engines", choice["engine"], "compose.yaml").read_text(encoding="utf-8")
    if choice["model"].startswith("/"):  # the other engines have one option for both
        recipe = recipe.replace("--hf-repo ", "--model ")
    if choice.get("files"):
        # As it was tested: the ones at the same time share the length of the conversations.
        recipe = recipe.replace("      --parallel ${ENGINE_PARALLEL:-8}\n", "")
        variables["FILES"] = " ".join(choice["files"])
        download = DOWNLOADS.get(choice["engine"], DOWNLOAD).format(files=FILES)
        recipe = ENTRYPOINT.sub("", recipe)
        recipe = recipe.replace("    command: >-\n", f"{download}    command: >-\n", 1)
        recipe = recipe.replace(
            "    environment:\n", "    environment:\n      FILES: ${FILES}\n", 1
        )
    own = "".join(
        f"      {name}: {json.dumps(value.replace('$', '$$'))}\n"
        for name, value in choice["env"].items()
    )
    for name in choice["env"]:  # instead of the one of the recipe
        recipe = re.sub(rf"(?m)^      {re.escape(name)}: .*\n", "", recipe)
    recipe = recipe.replace("    environment:\n", f"    environment:\n{own}", 1)
    if choice["weights"]:
        recipe = with_weights(recipe, choice["weights"])
    contents = compose_file(
        recipe, settings.tunnel_image, tunnel, gpu=choice["gpu"], gpus=choice["gpus"]
    )
    return {
        "server": node["machine"],
        "file_contents": restarts(contents, node["hours"]),
        "environment": "".join(f"{key}={quote(value)}\n" for key, value in variables.items()),
        # The engine that it had is not in the new recipe, and it would keep the GPU.
        # The volumes that an image declares do not have the label to use them again.
        "extra_args": ["--remove-orphans", "--renew-anon-volumes"],
        # Only what an administrator decides.
        "poll_for_updates": False,
        "auto_update": False,
    }


async def save(komodo: Komodo, stack: str, config: Row) -> None:
    if await komodo.exists(stack):
        await komodo.call("/write/UpdateStack", id=stack, config=config)
    else:
        await komodo.call("/write/CreateStack", name=stack, config=config)


async def prepare(komodo: Komodo, node: Row, config: Row) -> None:
    """Download its image, while the node still serves what it had.

    In another stack: what is saved in the one of the node is what starts after a stop, or in its
    hours, so it only changes when everything is ready.
    """
    server = (await komodo.servers()).get(node["machine"])
    if server is None or server["info"]["state"] != "Ok":
        message = f"The machine of {node['name']} is not connected."
        raise ValueError(message)
    name = f"{agent_name(node['name'])}-image"
    await save(komodo, name, config)
    try:
        await komodo.execute("PullStack", name)
    finally:
        await komodo.call("/write/DeleteStack", id=name)


def fetching(node: str, choice: Row) -> str:
    """A file of Docker Compose that only downloads the model, or nothing if there is no way."""
    if (
        choice["engine"] not in FETCHERS
        or choice["weights"]
        or choice["model"].startswith("/root/.cache/h")
    ):
        return ""
    script, place = FETCHERS[choice["engine"]]
    if choice.get("files"):
        script = textwrap.dedent(FILES).replace("$$", "$")
    image = choice["image"] or (
        LLAMA_CPP_GPU if choice["engine"] == "llama-cpp" and choice["gpu"] else ""
    )
    if not image:
        recipe = Path(SHARE, "engines", choice["engine"], "compose.yaml").read_text(
            encoding="utf-8"
        )
        found = DEFAULT_IMAGE.search(recipe)
        if not found:
            return ""
        image = found[1]
    options = shlex.split(choice["args"])
    revision = options[options.index("--revision") + 1] if "--revision" in options[:-1] else ""
    variables = {
        "MODEL": choice["model"], "REVISION": revision,
        "FILES": " ".join(choice.get("files") or ()), "HF_TOKEN": choice["hf_token"],
        **choice["env"],
    }  # fmt: skip
    return FETCH.format(
        image=image,
        environment="\n".join(
            f"      {name}: {json.dumps(value.replace('$', '$$'))}"
            for name, value in variables.items()
        ),
        script=json.dumps(f"{script}echo '{FETCHED}'".replace("$", "$$")),
        place=place,
        volume=f"{stack_name(node)}_models",
    )


async def fetch(komodo: Komodo, node: Row, choice: Row) -> None:
    """Download the model of the next engine. If it fails, the one that there is goes on."""
    file = fetching(node["name"], choice)
    if not file:
        return
    name = f"{agent_name(node['name'])}-download"
    await save(komodo, name, {"server": node["machine"], "file_contents": file})
    try:
        await komodo.execute("DeployStack", name)
        deadline = time.monotonic() + FETCH_SECONDS
        away = 0  # Komodo takes some seconds to know that it has started
        while True:
            found = await komodo.call(
                "/read/GetStackLog", stack=name, services=[], tail=20, timestamps=False
            )
            if FETCHED in found["stdout"]:
                return
            away = 0 if (await komodo.stacks()).get(name) in RUNNING else away + 1
            if away == ENDED or time.monotonic() > deadline:
                said = "\n".join([found["stdout"], found["stderr"]]).strip()
                message = (
                    f"The model could not be downloaded, so nothing has changed:\n{said}\n"
                    f"To start it anyway: ./queve-nano node stop {node['name']}, and repeat it."
                )
                raise ValueError(message)
            await asyncio.sleep(FETCH_LOOK)
    except asyncio.CancelledError:
        print("Cancelling the download. The previous model goes on...", flush=True)
        raise
    finally:
        await komodo.execute("DestroyStack", name)
        await komodo.call("/write/DeleteStack", id=name)


async def deploy(komodo: Komodo, node: str) -> None:
    await komodo.execute("DeployStack", stack_name(node))


async def stop(komodo: Komodo, node: str) -> None:
    await komodo.execute("DestroyStack", stack_name(node))


async def logs(komodo: Komodo, node: str, lines: int) -> str:
    found = await komodo.call(
        "/read/GetStackLog", stack=stack_name(node), services=[], tail=lines, timestamps=True
    )
    return str(found["stdout"] or found["stderr"] or "It has not said anything.")


def old(settings: Settings, server: Row) -> bool:
    """If its agent is of another version than the platform."""
    version = settings.agent_image.partition("@")[0].rpartition(":")[2]
    return bool(server["info"]["state"] == "Ok" and server["info"]["version"] != version)


async def update(settings: Settings, komodo: Komodo, node: str, label: str) -> None:
    """Replace the agent of a node, without its owner. The engine goes on."""
    file = UPDATE.format(
        image=settings.agent_image,
        project=agent_name(node),
        file=json.dumps(agent(settings, node, label).replace("$", "$$")),
    )
    name = f"{agent_name(node)}-update"
    await save(komodo, name, {"server": node, "file_contents": file})
    try:
        await komodo.execute("DeployStack", name)
    finally:
        await komodo.call("/write/DeleteStack", id=name)


async def look_at_gpus(settings: Settings, komodo: Komodo, node: Row) -> str:
    """What nvidia-smi says on its machine, or nothing if it has no GPU for Docker."""
    name = f"{agent_name(node['name'])}-gpu"
    file = LOOK.format(image=settings.agent_image)
    await save(komodo, name, {"server": node["machine"], "file_contents": file})
    try:
        await komodo.execute("DeployStack", name)
        deadline = time.monotonic() + LOOK_SECONDS
        output = ""
        while not output and time.monotonic() < deadline:
            found = await komodo.call(
                "/read/GetStackLog", stack=name, services=[], tail=50, timestamps=False
            )
            output = str(found["stdout"])
            await asyncio.sleep(1)
    except ValueError:  # Docker has no GPU
        return ""
    else:
        # Each line has the name of its container before.
        return re.sub(r"(?m)^\S+\s+\| ", "", output)
    finally:
        await komodo.execute("DestroyStack", name)
        await komodo.call("/write/DeleteStack", id=name)


async def remove(komodo: Komodo, node: Row) -> None:
    """Its engine, and its machine if it is the one that joined."""
    name = stack_name(node["name"])
    server = (await komodo.servers()).get(node["machine"])
    if await komodo.exists(name):
        if server and server["info"]["state"] == "Ok":
            await komodo.execute("DestroyStack", name)
        await komodo.call("/write/DeleteStack", id=name)
    if server and node["machine"] == node["name"]:
        await komodo.call("/write/DeleteServer", id=server["id"])
