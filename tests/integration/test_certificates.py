"""The certificate that the entry asks for, from an ACME server as the one of Let's Encrypt.

Pebble is the server that Let's Encrypt publishes for these tests. Only its address is different.
"""

import json
import shutil
import socket
import ssl
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from .conftest import ROOT, Stack
from .test_release import run

PEBBLE = (
    "ghcr.io/letsencrypt/pebble:2.10.3"
    "@sha256:0c81f05db371f436c97fb894bd6d2ab8fc9c8e2ce40f8bef8a8e15941bcd75ef"
)
NAME = "nano-certificates-test"
HOST = "ai.example.org"


@pytest.fixture
def entry(tmp_path: Path, configured: Stack) -> Iterator[None]:
    """Caddy, with the options of `--certificate letsencrypt`, in a network with Pebble."""
    shutil.copy(ROOT / "editions/models-api/caddy/Caddyfile", tmp_path)
    caddyfile = tmp_path / "Caddyfile"
    text = caddyfile.read_text(encoding="utf-8")
    server = "\tacme_ca https://pebble:14000/dir\n\tacme_ca_root /test/pebble.pem\n"
    caddyfile.write_text(text.replace("{\n", "{\n" + server, 1), encoding="utf-8")
    # It looks for the server of the certificate where Let's Encrypt does.
    config = {
        "pebble": {
            "listenAddress": "0.0.0.0:14000",
            "managementListenAddress": "0.0.0.0:15000",
            "certificate": "test/certs/localhost/cert.pem",
            "privateKey": "test/certs/localhost/key.pem",
            "httpPort": 80,
            "tlsPort": 443,
        }
    }
    (tmp_path / "pebble.json").write_text(json.dumps(config), encoding="utf-8")
    image = configured.config()["services"]["caddy"]["image"]
    try:
        run("docker", "network", "create", NAME)
        run("docker", "run", "--detach", "--name", f"{NAME}-pebble", "--network", NAME,
            "--network-alias", "pebble", "--volume", f"{tmp_path}/pebble.json:/pebble.json:ro",
            PEBBLE, "-config", "/pebble.json")  # fmt: skip
        run("docker", "cp", f"{NAME}-pebble:/test/certs/pebble.minica.pem", tmp_path / "pebble.pem")
        run("docker", "run", "--detach", "--name", f"{NAME}-caddy", "--network", NAME,
            "--network-alias", HOST, "--publish", "127.0.0.1::443",
            "--cap-drop", "ALL", "--cap-add", "NET_BIND_SERVICE", "--cap-add", "DAC_OVERRIDE",
            "--security-opt", "no-new-privileges",
            "--env", f"SITE_ADDRESS=https://{HOST}", "--env", "TLS=admin@example.org",
            "--volume", f"{tmp_path}:/test:ro",
            "--volume", f"{caddyfile}:/etc/caddy/Caddyfile:ro", image)  # fmt: skip
        yield
    finally:
        containers = [f"{NAME}-caddy", f"{NAME}-pebble"]
        subprocess.run(["docker", "rm", "--force", "--volumes", *containers], check=False)  # noqa: S607
        subprocess.run(["docker", "network", "rm", NAME], check=False)  # noqa: S607


@pytest.mark.usefixtures("entry")
def test_a_public_certificate() -> None:
    """Without port 80, which only listens on the machine itself."""
    port = int(run("docker", "port", f"{NAME}-caddy", "443").rpartition(":")[2])
    # Pebble takes a moment to listen.
    fetch = """for i in $(seq 30); do
        wget -qO- --no-check-certificate https://pebble:15000/roots/0 && exit
        sleep 1
    done
    exit 1"""
    root = run("docker", "exec", f"{NAME}-caddy", "sh", "-c", fetch)
    context = ssl.create_default_context(cadata=root)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    deadline = time.monotonic() + 60
    while True:
        try:
            with (
                socket.create_connection(("127.0.0.1", port), timeout=10) as connection,
                context.wrap_socket(connection, server_hostname=HOST) as secure,
            ):
                found = secure.getpeercert()
            break
        except (OSError, ssl.SSLError):
            if time.monotonic() > deadline:
                pytest.fail(run("docker", "logs", f"{NAME}-caddy"))
            time.sleep(1)
    assert found
    assert found["subjectAltName"] == (("DNS", HOST),)


def test_a_platform_whose_address_is_an_ip(configured: Stack) -> None:
    """Browsers do not send the name of the server when it is an IP address."""
    service = configured.config()["services"]["caddy"]
    assert "SITE_HOST" in service["environment"]
    name = f"{NAME}-ip"
    try:
        run("docker", "run", "--detach", "--name", name, "--publish", "127.0.0.1::443",
            "--env", "SITE_ADDRESS=https://192.0.2.10",
            "--env", "SITE_HOST=192.0.2.10",
            "--volume", f"{ROOT}/editions/models-api/caddy/Caddyfile:/etc/caddy/Caddyfile:ro",
            service["image"])  # fmt: skip
        port = int(run("docker", "port", name, "443").rpartition(":")[2])
        context = ssl._create_unverified_context()  # noqa: S323 - it is of the platform
        deadline = time.monotonic() + 30
        while True:
            try:
                with (
                    socket.create_connection(("127.0.0.1", port), timeout=10) as connection,
                    context.wrap_socket(connection) as secure,
                ):
                    assert secure.getpeercert(binary_form=True)
                break
            except OSError:
                if time.monotonic() > deadline:
                    pytest.fail(run("docker", "logs", name))
                time.sleep(1)
    finally:
        subprocess.run(["docker", "rm", "--force", "--volumes", name], check=False)  # noqa: S607
