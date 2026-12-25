"""A machine that only runs the agent, and receives its engine from the platform.

The agent uses the Docker of the tests, so this machine is also the node.
"""

import json
import shlex
import subprocess
from collections.abc import Callable, Iterator

import httpx2
import pytest

from .conftest import chat
from .test_nodes import wait
from .test_release import free_port

Nano = Callable[..., str]


def docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)  # noqa: S607
    return done.stdout


@pytest.fixture
def node(nano: Nano, name: str) -> Iterator[str]:
    address = f"127.0.0.1:{free_port()}"
    output = nano("nodes", "add", name, "--managed", "--engine", address)
    command = shlex.split(output[output.index("docker run") :].replace("\\\n", " "))
    assert "--publish" not in command
    subprocess.run(command, check=True, capture_output=True)
    try:
        yield name
    finally:
        nano("nodes", "remove", name)
        docker("rm", "--force", f"queve-nano-agent-{name}")
        left = docker("ps", "--quiet", "--filter", f"name=queve-nano-{name}")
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
    wait(lambda: chat(public, key, "Hello", model=f"{node}-a").status_code == 200, 60)
    container = f"queve-nano-{node}-llama-cpp-1"
    ports = json.loads(docker("inspect", container))[0]["HostConfig"]["PortBindings"]
    assert [port["HostIp"] for ports_ in ports.values() for port in ports_] == ["127.0.0.1"]

    # Another one, with an option that has quotes.
    arguments = """--chat-template-kwargs '{"enable_thinking":false}'"""
    nano("nodes", "engine", node, "llama-cpp", *options, f"{node}-b", f"--args={arguments}")
    wait(lambda: chat(public, key, "Hello", model=f"{node}-b").status_code == 200, 60)
    assert '{"enable_thinking":false}' in json.loads(docker("inspect", container))[0]["Args"]
    assert chat(public, key, "Hello", model=f"{node}-a").status_code == 400  # it no longer exists

    nano("nodes", "stop", node)
    assert not docker("ps", "--quiet", "--filter", f"name={container}")
    assert chat(public, key, "Hello", model=f"{node}-b").status_code == 403
    nano("nodes", "start", node)
    wait(lambda: chat(public, key, "Hello", model=f"{node}-b").status_code == 200, 60)


def test_what_the_machine_says(node: str, nano: Nano) -> None:
    wait(lambda: "without engine" in nano("nodes", "list"))
    options = ["--model", "a/b", "--no-gpu", "--name", "b", "--image", "127.0.0.1:1/missing"]
    with pytest.raises(subprocess.CalledProcessError) as error:
        nano("nodes", "engine", node, "llama-cpp", *options)
    assert "The machine could not do it" in error.value.stderr
    assert "127.0.0.1:1" in error.value.stderr


def test_komodo_is_private(public: httpx2.Client) -> None:
    for path in ("/ws/periphery", "/ws/update", "/auth/login/LoginLocalUser"):
        assert public.get(path).status_code in {200, 404}
        assert "Komodo" not in public.get(path).text
