"""Starts the development Compose file under its own project name and on a random port."""

import json
import os
import subprocess
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


def compose(*args: str) -> str:
    return subprocess.run(
        ["docker", "compose", "--project-name", "nano-test", *args],  # noqa: S607
        cwd=ROOT,
        env={**os.environ, "HTTP_PORT": "0"},
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    ).stdout


@pytest.fixture(scope="module")
def base_url() -> Iterator[str]:
    try:
        compose("up", "--build", "--wait", "--wait-timeout", "90")
        yield f"http://{compose('port', 'caddy', '80').strip()}"
    finally:
        compose("down", "--volumes")


def test_health_through_caddy(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/healthz", timeout=10) as response:  # noqa: S310
        assert json.load(response)["status"] == "ok"


def test_ports_are_only_published_on_loopback() -> None:
    services = json.loads(compose("config", "--format", "json"))["services"]
    ports = [port for service in services.values() for port in service.get("ports", [])]
    assert ports
    assert {port.get("host_ip") for port in ports} == {"127.0.0.1"}
