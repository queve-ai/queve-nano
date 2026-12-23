"""One environment for all the tests, with its own project name, secrets and ports.

With KEEP_STACK=1 it is not removed, and the next run uses it again.
"""

import json
import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest

ROOT = Path(__file__).parents[2]
KEEP = "KEEP_STACK" in os.environ
MODEL = "smollm2-135m-instruct"


class Stack:
    def __init__(self, env_file: Path) -> None:
        self.env_file = env_file
        lines = env_file.read_text(encoding="utf-8").splitlines()
        self.secrets = dict(line.split("=", 1) for line in lines if line)

    def compose(self, *args: str) -> str:
        files = ["--file", "compose.yaml", "--file", "tests/integration/compose.tests.yaml"]
        project = ["--project-name", "nano-test", "--env-file", str(self.env_file), *files]
        return subprocess.run(
            ["docker", "compose", *project, *args],  # noqa: S607
            cwd=ROOT,
            env={
                **os.environ,
                "HTTP_PORT": self.secrets.get("HTTP_PORT", "0"),
                "KEYCLOAK_PORT": "0",
                "LITELLM_PORT": "0",
            },
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def url(self, service: str, port: int) -> str:
        return f"http://{self.compose('port', service, str(port)).strip()}"

    def config(self) -> dict[str, Any]:
        config: dict[str, Any] = json.loads(self.compose("config", "--format", "json"))
        return config


def chat(client: httpx2.Client, key: str, text: str, model: str = MODEL) -> httpx2.Response:
    return client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": text}],
            "max_tokens": 16,
        },
    )


@pytest.fixture(scope="session")
def configured(tmp_path_factory: pytest.TempPathFactory) -> Stack:
    """The Compose file with its secrets, without starting it."""
    env_file = ROOT / ".env.test" if KEEP else tmp_path_factory.mktemp("stack") / ".env"
    if not env_file.exists():
        # Fixed beforehand, because the addresses of the sign-in include it.
        with socket.create_server(("127.0.0.1", 0)) as server:
            env_file.write_text(f"HTTP_PORT={server.getsockname()[1]}\n", encoding="utf-8")
    subprocess.run([sys.executable, ROOT / "scripts" / "init_env.py", env_file], check=True)
    return Stack(env_file)


@pytest.fixture(scope="session")
def stack(configured: Stack) -> Iterator[Stack]:
    try:
        configured.compose("up", "--build", "--wait", "--wait-timeout", "300")
        yield configured
    except subprocess.CalledProcessError as error:
        print(error.stderr, configured.compose("logs", "--tail", "50"))
        raise
    finally:
        if not KEEP:
            configured.compose("down", "--volumes")


@pytest.fixture(scope="session")
def public(stack: Stack) -> Iterator[httpx2.Client]:
    """The platform as people see it."""
    with httpx2.Client(base_url=stack.url("caddy", 80), timeout=60) as client:
        yield client


@pytest.fixture(scope="session")
def admin(stack: Stack) -> Iterator[httpx2.Client]:
    """The administration API of the gateway."""
    headers = {"Authorization": f"Bearer {stack.secrets['LITELLM_MASTER_KEY']}"}
    url = stack.url("litellm", 4000)
    with httpx2.Client(base_url=url, headers=headers, timeout=60) as client:
        yield client
