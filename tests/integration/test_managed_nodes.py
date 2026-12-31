"""A machine that only runs the agent, and receives its engine from the platform.

The agent uses the Docker of the tests, so this machine is also the node.
"""

import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from .conftest import Stack, chat
from .test_nodes import wait

HAS_GPU = shutil.which("nvidia-smi") is not None
Nano = Callable[..., str]


# The image has no `pkill`. The first process is the service.
KILL = """
import os, pathlib, signal
for path in pathlib.Path("/proc").glob("[0-9]*/cmdline"):
    number = int(path.parent.name)
    if number not in {1, os.getpid()} and b"changing(pool" in path.read_bytes():
        os.kill(number, signal.SIGKILL)
"""


def docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)  # noqa: S607
    return done.stdout


def guard_image(node: str) -> str:
    """One that the machine already has."""
    found = json.loads(docker("inspect", f"queve-nano-agent-{node}-guard-1"))
    return str(found[0]["Config"]["Image"])


def owner_label(node: str) -> str:
    """The one of this platform, as the guide reads it."""
    shown = """{{index .Config.Labels "com.sockguard.owner"}}"""
    return docker("inspect", "--format", shown, f"queve-nano-agent-{node}-agent-1").strip()


def tunnel(node: str) -> str:
    return f"queve-nano-{node}-tunnel-1"


def reach(name: str, machine: str = "") -> None:
    """The entry point of the platform is in the network of the agent: here it has no address."""
    docker("network", "connect", f"queve-nano-agent-{machine or name}_default", tunnel(name))
    docker("restart", tunnel(name))  # if not, it can wait half a minute to try again


@pytest.fixture
def node(stack: Stack, nano: Nano, name: str) -> Iterator[str]:
    output = nano("nodes", "add", name, "--managed")
    project = f"queve-nano-agent-{name}"
    caddy = stack.compose("ps", "--quiet", "caddy").strip()
    try:
        command = output[output.index("docker compose") :]
        subprocess.run(["bash", "-c", command], check=True, capture_output=True)  # noqa: S607
        docker("network", "connect", "--alias", "caddy", f"{project}_default", caddy)
        yield name
    finally:
        nano("nodes", "remove", name)
        docker("network", "disconnect", f"{project}_default", caddy)
        docker("compose", "--project-name", project, "down", "--volumes")
        left = docker("ps", "--all", "--quiet", "--filter", f"name={name}")
        docker("volume", "rm", *docker("volume", "ls", "-q", "--filter", f"name={name}").split())
        assert not left


def test_the_platform_chooses_the_engine(
    node: str, nano: Nano, admin: httpx2.Client, public: httpx2.Client
) -> None:
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    wait(lambda: "without engine" in nano("nodes", "list"))
    model = "unsloth/SmolLM2-135M-Instruct-GGUF:Q4_K_M"
    options = ["--model", model, "--no-gpu", "--name"]
    nano("nodes", "engine", node, "llama-cpp", *options, f"{node}-a", "--input-price", "1000")
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=f"{node}-a").status_code == 200, 60)
    container = f"queve-nano-{node}-llama-cpp-1"
    assert not json.loads(docker("inspect", container))[0]["HostConfig"]["PortBindings"]

    # Another one, with an option that has quotes, an image that is only on the machine, and the
    # models that its owner lends: here, the ones that it has just downloaded.
    arguments = """--chat-template-kwargs '{"enable_thinking":false}'"""
    image, lent = f"only-here:{node}", f"lent-{node}"
    docker("commit", "--change", "VOLUME /its-own", container, image)
    volume = json.loads(docker("volume", "inspect", f"queve-nano-{node}_models"))[0]["Mountpoint"]
    bind = ["type=none", "o=bind,ro", f"device={volume}/huggingface/hub"]
    label = ["--label", f"com.sockguard.owner={owner_label(node)}"]
    docker("volume", "create", *label, *(f"--opt={item}" for item in bind), lent)
    local = ["--image", image, "--weights", lent, f"--args={arguments}"]
    nano("nodes", "engine", node, "llama-cpp", *options, f"{node}-b", *local[:-1])
    # The same image again: the platform cannot use the volume that Docker made for it.
    nano("nodes", "engine", node, "llama-cpp", *options, f"{node}-b", *local)
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=f"{node}-b").status_code == 200, 60)
    found = json.loads(docker("inspect", container))[0]
    assert '{"enable_thinking":false}' in found["Args"]
    assert found["Config"]["Image"] == image
    assert not next(item for item in found["Mounts"] if item.get("Name") == lent)["RW"]
    assert chat(public, key, "Hello", model=f"{node}-a").status_code == 400  # it no longer exists

    nano("nodes", "stop", node)
    assert "ready" not in nano("nodes", "list")
    assert not docker("ps", "--quiet", "--filter", f"name={container}")
    assert chat(public, key, "Hello", model=f"{node}-b").status_code == 503
    nano("nodes", "start", node)
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=f"{node}-b").status_code == 200, 60)

    # A new agent, without its owner, and with the same engine.
    agent = f"queve-nano-agent-{node}-agent-1"
    before, running = (
        docker("inspect", "-f", "{{.Id}}", agent),
        docker("ps", "-q", "-f", f"name={container}"),
    )
    nano("nodes", "update", node)
    wait(lambda: docker("inspect", "-f", "{{.Id}}", agent) not in {before, ""}, 60)
    wait(lambda: "machine not connected" not in nano("nodes", "list"), 60)
    assert docker("ps", "-q", "-f", f"name={container}") == running

    # The machine restarts, and its owner does nothing.
    docker("restart", f"queve-nano-agent-{node}-guard-1", agent)
    wait(lambda: "machine not connected" not in nano("nodes", "list"), 60)
    nano("nodes", "stop", node, "--now")
    nano("nodes", "start", node)

    if HAS_GPU:
        docker("rm", "--force", "--volumes", container)
    else:
        another_engine(node, nano, container)
    docker("volume", "rm", lent)
    docker("rmi", image)


def another_engine(node: str, nano: Nano, container: str) -> None:
    """It takes the place of this one. Without a GPU, it does not start."""
    other = ["--model", "a/b", "--name", "c", "--image", guard_image(node)]
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("nodes", "engine", node, "vllm", *other)
    assert "nvidia" in error.value.stderr
    assert not docker("ps", "--all", "--quiet", "--filter", f"name={container}")


RECIPE = {
    "format": "queve-recipe/1",
    "report": {"publisher": {"name": "Example lab"}},
    "model": {"name": "Small", "kind": "llm", "can": ["tools"]},
    "gpu": {"name": "RTX 1", "memory_gb": 24, "count": 1, "compute_capability": "12.0"},
    "engine": {
        "name": "llama.cpp",
        "version": "b13642",
        "image": "ghcr.io/ggml-org/llama.cpp:server-b13642",
        "digest": "sha256:f023d5250214d4f28efa3edba6d095d8fe60cd8717d18f195135bf51827c4170",
    },
    "weights": [
        {
            "role": "model",
            "repository": "unsloth/SmolLM2-135M-Instruct-GGUF",
            "revision": "9e6855bc4be717fca1ef21360a1db4b29d5c559a",
            "file": "SmolLM2-135M-Instruct-Q4_K_M.gguf",
            "sha256": "ed5fa30c487b282ec156c29062f1222e5c20875a944ac98289dbd242e947f747",
        }
    ],
    "options": ["--ctx-size", "2048", "--chat-template-kwargs", '{"enable_thinking":false}'],
    "environment": {},
}
# There is no other site with a certificate that the platform trusts: only the download changes.
PROGRAM = """
import sys
from nano import __main__
from nano_nodes import recipes

async def fetch(source):
    return RECIPE

recipes.fetch = fetch
__main__.main(sys.argv[1:])
"""


def test_a_recipe_that_somebody_publishes(
    stack: Stack, node: str, nano: Nano, admin: httpx2.Client, public: httpx2.Client
) -> None:
    wait(lambda: "without engine" in nano("nodes", "list"))
    program = f"RECIPE = {json.dumps(json.dumps(RECIPE))}\n{PROGRAM}"

    def start(*options: str, answer: str) -> str:
        return stack.compose(
            "exec", "-T", "nodes", "python", "-c", program, "nodes", "engine", node,
            "--from", "https://example.org/a.json", "--name", node, *options, answers=answer,
        )  # fmt: skip

    # It looks at the machine, that has no GPU, and nothing starts without a yes.
    with pytest.raises(subprocess.CalledProcessError) as error:
        start(answer="n\n")
    assert "Nothing has changed" in error.value.stderr
    said = error.value.stdout
    assert "you trust https://example.org" in said
    assert "Example lab" in said
    assert ("another generation" if HAS_GPU else "GPU of this machine is not known") in said
    assert "without engine" in nano("nodes", "list")
    assert not docker("ps", "--all", "--quiet", "--filter", f"name=agent-{node}-gpu")

    start("--no-gpu", answer="y\n")
    reach(node)
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    wait(lambda: chat(public, key, "Hello", model=node).status_code == 200, 60)
    headers = {"Authorization": f"Bearer {key}"}

    def model() -> dict[str, Any]:
        models = public.get("/api/queve/v1/models", headers=headers).json()["data"]
        return next(model for model in models if model["id"] == node)

    # The engine says it when it has loaded the model, after it was published.
    wait(lambda: model()["context_length"] == 2048, 30)
    assert (model()["type"], model()["tools"]) == ("chat", True)
    (found,) = json.loads(docker("inspect", f"queve-nano-{node}-llama-cpp-1"))
    assert found["Config"]["Image"].endswith(RECIPE["engine"]["digest"])
    assert '{"enable_thinking":false}' in found["Args"]

    # The next one has a wrong file. The one that there is goes on, without a cut.
    weights = {**RECIPE["weights"][0], "file": "SmolLM2-135M-Instruct-Q8_0.gguf"}
    other = {**RECIPE, "weights": [{**weights, "sha256": "0" * 64}]}
    program = program.replace(json.dumps(json.dumps(RECIPE)), json.dumps(json.dumps(other)))
    with pytest.raises(subprocess.CalledProcessError) as error:
        start("--no-gpu", "--yes", answer="")
    assert "is not the file of the recipe" in error.value.stderr
    assert "nothing has changed" in error.value.stderr
    assert json.loads(docker("inspect", found["Name"][1:]))[0]["Id"] == found["Id"]
    assert chat(public, key, "Hello", model=node).status_code == 200
    # Neither an image that does not exist, nor that file, are what starts later.
    missing = ("llama-cpp", "--model", "a/b", "--no-gpu", "--name", "b", "--image")
    with pytest.raises(subprocess.CalledProcessError):
        nano("nodes", "engine", node, *missing, "127.0.0.1:1/missing")
    nano("nodes", "stop", node)
    nano("nodes", "start", node)
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=node).status_code == 200, 60)
    assert f"as {node}" in nano("nodes", "list")

    # And with the right one, it is already there when the engine starts.
    program = program.replace("0" * 64, "")
    said = start("--no-gpu", "--yes", answer="")
    assert said.index("downloads the model") < said.index("receives nothing new")
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=node).status_code == 200, 60)
    assert "Downloading" not in docker("logs", f"queve-nano-{node}-llama-cpp-1")
    assert not docker("ps", "--all", "--quiet", "--filter", f"name=agent-{node}-download")


def test_an_engine_leaves_the_machine_to_its_hours_and_its_owner(
    node: str,
    nano: Nano,
    admin: httpx2.Client,
    public: httpx2.Client,
    owner_script: Callable[[str], Path],
) -> None:
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    wait(lambda: "without engine" in nano("nodes", "list"))
    options = ["--model", "unsloth/SmolLM2-135M-Instruct-GGUF:Q4_K_M", "--no-gpu", "--name", node]
    nano("nodes", "engine", node, "llama-cpp", *options)
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=node).status_code == 200, 60)
    container = f"queve-nano-{node}-llama-cpp-1"

    now = datetime.now(UTC)
    today, other = now.strftime("%a").lower(), (now.hour + 12) % 24
    nano("nodes", "hours", node, f"{today} {other}-{other + 1}")
    assert "outside its hours" in nano("nodes", "list")
    wait(lambda: not docker("ps", "--quiet", "--filter", f"name={container}"), 60)
    assert chat(public, key, "Hello", model=node).status_code == 503
    nano("nodes", "hours", node, "mon-sun 0-24")
    wait(lambda: docker("ps", "--quiet", "--filter", f"name={container}"), 60)
    # If the machine is turned on at another time, Docker does not start it.
    found = json.loads(docker("inspect", container))[0]
    assert found["HostConfig"]["RestartPolicy"]["Name"] == "no"
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=node).status_code == 200, 60)

    # While its owner uses it, the engine is not there. Then it comes back.
    program = [owner_script(node), "docker", "ps", "--quiet", "--filter", f"name={container}"]
    done = subprocess.run(program, check=True, capture_output=True, text=True)
    assert done.stdout.splitlines() == [
        "The machine is yours.",
        "The platform uses the machine again. Thank you.",
    ]
    assert docker("ps", "--quiet", "--filter", f"name={container}")
    reach(node)
    wait(lambda: chat(public, key, "Hello", model=node).status_code == 200, 60)


def test_two_engines_on_a_machine(
    node: str, nano: Nano, admin: httpx2.Client, public: httpx2.Client
) -> None:
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    wait(lambda: "without engine" in nano("nodes", "list"))
    other = f"{node}-two"
    nano("nodes", "add", other, "--on", node)
    try:
        for name in (node, other):
            options = ["--model", "unsloth/SmolLM2-135M-Instruct-GGUF:Q4_K_M", "--no-gpu"]
            nano("nodes", "engine", name, "llama-cpp", *options, "--name", name)
            reach(name, node)
        for name in (node, other):
            wait(lambda name=name: chat(public, key, "Hello", model=name).status_code == 200, 60)
        with pytest.raises(subprocess.CalledProcessError):  # it does not cut its answers
            nano("nodes", "start", node)
        with pytest.raises(subprocess.CalledProcessError) as error:
            nano("nodes", "remove", node)
        assert other in error.value.stderr
    finally:
        nano("nodes", "remove", other)
    assert chat(public, key, "Hello", model=node).status_code == 200


def test_one_command_at_a_time(node: str, nano: Nano, stack: Stack) -> None:
    wait(lambda: "without engine" in nano("nodes", "list"))
    # It holds the node until it dies, as a command that downloads a model.
    program = (
        "import asyncio\n"
        "from nano.database import create_pool\n"
        "from nano_nodes.nodes import changing\n"
        "from nano_nodes.settings import Settings\n"
        "async def main():\n"
        "    async with create_pool(Settings().database_url) as pool:\n"
        f"        async with changing(pool, {node!r}) as free:\n"
        "            print(free, flush=True)\n"
        "            await asyncio.sleep(600)\n"
        "asyncio.run(main())\n"
    )
    container = stack.compose("ps", "--quiet", "nodes").strip()
    command = ["docker", "exec", container, "python", "-c", program]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as other:
        assert other.stdout
        assert other.stdout.readline() == "True\n"
        try:
            for action in ("stop", "start", "hours", "update", "remove"):
                options = ["mon-fri 20-24"] if action == "hours" else []
                with pytest.raises(subprocess.CalledProcessError) as error:
                    nano("nodes", action, node, *options)
                assert f"Another command is changing {node}" in error.value.stderr
            assert node in nano("nodes", "list")
        finally:
            docker("exec", container, "python", "-c", KILL)
    nano("nodes", "hours", node, "")


def test_what_the_machine_says(node: str, nano: Nano) -> None:
    wait(lambda: "without engine" in nano("nodes", "list"))
    options = ["--model", "a/b", "--no-gpu", "--name", "b", "--image", "127.0.0.1:1/missing"]
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("nodes", "engine", node, "llama-cpp", *options)
    assert "The machine could not do it" in error.value.stderr
    assert "127.0.0.1:1" in error.value.stderr
    # The engine starts, and ends because of an option that it does not have.
    nano("nodes", "engine", node, "llama-cpp", *options[:-2], "--args=--not-an-option")
    assert "starting" in nano("nodes", "list")
    wait(lambda: "--not-an-option" in nano("nodes", "logs", node), 60)


def test_whoever_controls_the_agent_does_not_control_the_machine(
    node: str, stack: Stack, name: str
) -> None:
    agent = f"queve-nano-agent-{node}-agent-1"
    owner = stack.compose("ps", "--quiet", "redis").strip()  # a container that is not of the node
    image = guard_image(node)
    volume, network = f"owner-{name}", f"owner-net-{name}"

    def order(*args: str) -> subprocess.CompletedProcess[str]:
        command = ["docker", "exec", agent, "docker", *args]
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def create(*options: str) -> subprocess.CompletedProcess[str]:
        safe = ["--cap-drop", "ALL", "--security-opt", "no-new-privileges:true"]
        return order("create", *safe, *options, image)

    docker("volume", "create", volume)
    # The one that an owner makes for the models, as the guide says.
    folder = Path(tempfile.mkdtemp())
    (folder / "model").write_text("weights")
    bind = ["type=none", "o=bind,ro", f"device={folder}"]
    label = ["--label", f"com.sockguard.owner={owner_label(node)}"]
    docker("volume", "create", *label, *(f"--opt={item}" for item in bind), f"{volume}-models")
    docker("network", "create", network)
    # Of another platform that uses the same machine, and of the ones before each had its own label.
    assert re.fullmatch(r"queve-nano-[0-9a-f]{8}", owner_label(node))
    others = {f"{volume}-{number}": of for number, of in enumerate(("queve-nano-0", "queve-nano"))}
    for other, of in others.items():
        docker("volume", "create", "--label", f"com.sockguard.owner={of}", other)
    try:
        for options in (
            [],
            ["--gpus", "driver=nvidia,count=all"],
            ["--gpus", '"driver=nvidia","device=0,3"'],
            ["--volume", f"{volume}-models:/models:ro"],
            ["--volume", f"{volume}-models:/models"],
        ):
            allowed = create(*options)
            assert allowed.returncode == 0, allowed.stderr
            assert order("rm", allowed.stdout.strip()).returncode == 0
        for options in (
            ["--privileged"],
            ["--volume", "/:/machine"],
            ["--volume", "/var/run/docker.sock:/docker.sock"],
            ["--volume", f"{volume}:/data"],
            *(["--volume", f"{other}:/data"] for other in others),
            ["--mount", f"type=volume,src={volume},dst=/data"],
            [
                "--mount",
                "type=volume,dst=/d,volume-opt=type=none,volume-opt=o=bind,volume-opt=device=/",
            ],
            ["--volumes-from", owner],
            ["--device", "/dev/null"],
            ["--gpus", "driver=cdi,device=vendor.com/disk=0"],
            ["--gpus", "driver=nvidia,count=all", "--privileged"],
            ["--cap-add", "SYS_ADMIN"],
            ["--security-opt", "apparmor=unconfined"],
            ["--security-opt", "seccomp=unconfined"],
            ["--network", "host"],
            ["--network", network],
            ["--network", f"container:{owner}"],
            ["--pid", "host"],
            ["--ipc", "host"],
            ["--publish", "127.0.0.1:0:80"],
        ):
            answer = create(*options)
            assert answer.returncode, options
            assert "denied" in answer.stderr, (options, answer.stderr)
        for command in (
            ["stop", owner],
            ["stop", f"queve-nano-agent-{node}-guard-1"],
            ["rm", "--force", f"queve-nano-agent-{node}-guard-1"],
            ["rm", "--force", owner],
            ["logs", owner],
            ["inspect", "--type", "container", owner],
            ["exec", owner, "id"],
            ["volume", "rm", volume],
            ["volume", "rm", f"{volume}-models"],
            ["volume", "create", "--opt", "type=none", "--opt", "o=bind", "--opt", "device=/"],
        ):
            answer = order(*command)
            assert answer.returncode, command
        # Even without `ro`, it cannot write in the models.
        safe = ["--rm", "--user", "0", "--entrypoint", "sh", "--volume", f"{volume}-models:/m"]
        write = "cat /m/model; echo changed > /m/model"
        done = docker("run", *safe, "alpine", "-c", f"{write} || true")
        assert "weights" in done
        assert (folder / "model").read_text() == "weights"
        # What it can write next to the filter does not reach anything else.
        assert docker("exec", agent, "ls", "-A", "/guard").split() == ["docker.sock"]
        guard = f"queve-nano-agent-{node}-guard-1"
        for running in (owner, guard):
            state = docker("inspect", "--format", "{{.State.Running}}", running)
            assert state.strip() == "true"
        assert owner[:12] not in order("ps", "--all", "--quiet").stdout
    finally:
        docker("volume", "rm", volume, f"{volume}-models", *others)
        shutil.rmtree(folder)
        docker("network", "rm", network)


def test_komodo_is_private(public: httpx2.Client) -> None:
    for path in ("/ws/periphery", "/ws/update", "/auth/login/LoginLocalUser"):
        assert public.get(path).status_code in {200, 404}
        assert "Komodo" not in public.get(path).text
