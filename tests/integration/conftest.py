"""One environment for all the tests, with its own project name, secrets and ports.

With KEEP_STACK=1 it is not removed, and the next run uses it again.
"""

import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from functools import cached_property
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any

import httpx2
import pytest

ROOT = Path(__file__).parents[2]
KEEP = "KEEP_STACK" in os.environ
MODEL = "smollm2-135m-instruct"
# Several can run at once in a large machine, each one with its copy of the repository.
PROJECT = os.environ.get("TEST_PROJECT", "nano-test")
PORTS = (
    "HTTP_PORT", "HTTPS_PORT", "KEYCLOAK_PORT", "KOMODO_PORT", "LITELLM_PORT", "PROMETHEUS_PORT",
    "WEB_PORT",
)  # fmt: skip


def free_ports() -> dict[str, int]:
    """Docker without root does not see the ports that other programs of the machine have."""
    servers = [socket.create_server(("127.0.0.1", 0)) for _ in PORTS]
    ports = [server.getsockname()[1] for server in servers]
    for server in servers:
        server.close()
    return dict(zip(PORTS, ports, strict=True))


class Stack:
    # Where people type their password.
    realm = "organization"
    model = MODEL
    # The one of the organization, if it has one.
    certificate: Path | None = None

    def __init__(self, env_file: Path) -> None:
        self.env_file = env_file

    @cached_property
    def secrets(self) -> dict[str, str]:
        lines = self.env_file.read_text(encoding="utf-8").splitlines()
        return dict(line.split("=", 1) for line in lines if line and line[0] != "#")

    def compose(self, *args: str, answers: str | None = None) -> str:
        # An included file cannot be changed by another one, so they are given one by one.
        included = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        names = re.findall(r"(?m)^      - (\S+)$", included)
        files = [f"--file={name}" for name in (*names, "tests/integration/compose.tests.yaml")]
        variables = ["--env-file", str(self.env_file), "--env-file", "compose.dev.env"]
        project = ["--project-directory", ".", "--project-name", PROJECT, *variables, *files]
        return subprocess.run(
            ["docker", "compose", *project, *args],  # noqa: S607
            cwd=ROOT,
            env={**os.environ, **{name: self.secrets.get(name, "0") for name in PORTS}},
            check=True,
            capture_output=True,
            text=True,
            input=answers,
        ).stdout

    def url(self, service: str, port: int) -> str:
        """The administration of these is behind the entry."""
        behind = {"litellm": 4000, "keycloak": 8081}
        service, port = ("caddy", behind[service]) if service in behind else (service, port)
        return f"http://{self.compose('port', service, str(port)).strip()}"

    @property
    def base_url(self) -> str:
        return f"https://127.0.0.1:{self.secrets['HTTPS_PORT']}"

    def client(self) -> httpx2.Client:
        """A client of the platform, with its own cookies, that trusts its certificate."""
        root = "/data/caddy/pki/authorities/local/root.crt"
        own = self.certificate and self.certificate.read_text(encoding="utf-8")
        context = ssl.create_default_context(
            cadata=own or self.compose("exec", "-T", "caddy", "cat", root)
        )
        return httpx2.Client(
            base_url=self.base_url, verify=context, cookies=CookieJar(), timeout=60
        )

    def config(self) -> dict[str, Any]:
        config: dict[str, Any] = json.loads(self.compose("config", "--format", "json"))
        return config


def chat(client: httpx2.Client, key: str, text: str, model: str = MODEL) -> httpx2.Response:
    return client.post(
        "/api/openai/v1/chat/completions",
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
    env_file = ROOT / ".test-stack" / ".env" if KEEP else tmp_path_factory.mktemp("stack") / ".env"
    env_file.parent.mkdir(exist_ok=True)
    if not env_file.exists():
        # Fixed beforehand, because the addresses of the sign-in include it.
        ports = "".join(f"{name}={port}\n" for name, port in free_ports().items())
        alerts = "ALERTS=webhook\nALERTS_TO=http://fake-engine:8000/alerts\n"
        env_file.write_text(ports + alerts, encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "nano", "init", "--secrets-only"], cwd=env_file.parent, check=True
    )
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
    with stack.client() as client:
        yield client


@pytest.fixture(scope="session")
def admin(stack: Stack) -> Iterator[httpx2.Client]:
    """The administration API of the gateway."""
    headers = {"Authorization": f"Bearer {stack.secrets['LITELLM_MASTER_KEY']}"}
    url = stack.url("litellm", 4000)
    with httpx2.Client(base_url=url, headers=headers, timeout=60) as client:
        yield client


@pytest.fixture
def name() -> str:
    return f"p{time.time_ns()}"


@pytest.fixture
def nano(stack: Stack) -> Callable[..., str]:
    def run(*args: str, **options: str) -> str:
        service = "nodes" if args[0] == "nodes" else "web"
        variables = [word for key, value in options.items() for word in ("-e", f"{key}={value}")]
        return stack.compose("exec", "-T", *variables, service, "nano", *args)

    return run


@pytest.fixture
def owner_script(stack: Stack, nano: Callable[..., str], tmp_path: Path) -> Callable[[str], Path]:
    """What the administrator gives to an owner. The address is the one of this machine."""

    def create(node: str) -> Path:
        output = nano("nodes", "owner", node).replace("https://caddy", stack.base_url)
        text = output[output.index("cat >") :].replace("--config -", "--config - --insecure")
        subprocess.run(["bash", "-c", text], cwd=tmp_path, check=True)  # noqa: S607
        return tmp_path / "queve-nano-mine"

    return create


class Keycloak:
    """What an administrator does in the console."""

    def __init__(self, stack: Stack) -> None:
        self.url = stack.url("keycloak", 8080) + "/auth"
        self.secret = stack.secrets.get("NANO_CLIENT_SECRET", "")
        password = stack.secrets["KEYCLOAK_ADMIN_PASSWORD"]
        self.admin = self.connect(
            "master", grant_type="password", client_id="admin-cli", username="admin",
            password=password,
        )  # fmt: skip

    def connect(self, realm: str, **credentials: str) -> httpx2.Client:
        path = f"{self.url}/realms/{realm}/protocol/openid-connect/token"
        token = httpx2.post(path, data=credentials).raise_for_status().json()["access_token"]
        return httpx2.Client(
            base_url=f"{self.url}/admin/realms/nano/", headers={"Authorization": f"Bearer {token}"}
        )

    def person(self, name: str, domain: str = "example.org") -> str:
        body = {"username": name, "email": f"{name}@{domain}", "enabled": True}
        answer = self.admin.post("users", json=body).raise_for_status()
        return str(answer.headers["Location"].rpartition("/")[2])

    def role(self, name: str, role: str, *, given: bool) -> None:
        """To somebody who has already signed in."""
        (person,) = self.admin.get("users", params={"username": name, "exact": True}).json()
        body = [self.admin.get(f"roles/{role}").raise_for_status().json()]
        path = f"users/{person['id']}/role-mappings/realm"
        method = "POST" if given else "DELETE"
        self.admin.request(method, path, json=body).raise_for_status()

    def enable(self, person: str, *, enabled: bool) -> None:
        self.admin.put(f"users/{person}", json={"enabled": enabled}).raise_for_status()


@pytest.fixture
def keycloak(stack: Stack) -> Iterator[Keycloak]:
    client = Keycloak(stack)  # its token only lasts a minute
    yield client
    client.admin.close()
