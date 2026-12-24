"""What a person does with a release: configure it, start it, restart it and upgrade it.

The Compose file is published in a registry of the test, and it starts from a
directory with nothing else.
"""

import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from .browser import Chat
from .conftest import ROOT, Keycloak, Stack
from .test_pages import enter

IMAGE = "queveai/queve-nano:test"
REGISTRY_IMAGE = (
    "registry:2@sha256:a3d8aaa63ed8681a604f1dea0aa03f100d5895b6a58ace528858a7b332415373"
)


def run(*command: str | Path, **options: Any) -> str:
    done = subprocess.run(command, capture_output=True, text=True, check=False, **options)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
        return port


class Release(Stack):
    """The directory of a deployment, with the two files that `nano init` creates."""

    def __init__(self, directory: Path, certificate: Path) -> None:
        super().__init__(directory / ".env")
        self.environment = {**os.environ, "SSL_CERT_FILE": str(certificate)}

    @property
    def base_url(self) -> str:
        return self.secrets["BASE_URL"]

    def compose(self, *args: str) -> str:
        command = ["docker", "compose", *args]
        return run(*command, cwd=self.env_file.parent, env=self.environment)


def init(directory: Path, *options: str) -> None:
    user = f"{os.getuid()}:{os.getgid()}"
    volume = ["--volume", f"{directory}:/config", "--workdir", "/config"]
    run("docker", "run", "--rm", "--user", user, *volume, IMAGE, "init", *options)


@pytest.fixture(scope="module")
def registry(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, Path]]:
    """A registry with TLS, because Compose does not publish without it."""
    tls = tmp_path_factory.mktemp("tls")
    certificate = tls / "tls.crt"
    names = ["-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"]
    files = ["-keyout", tls / "tls.key", "-out", certificate]
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", *names, *files)
    port = free_port()
    options = ["--publish", f"127.0.0.1:{port}:5000", "--volume", f"{tls}:/tls:ro"]
    options += ["--env", "REGISTRY_HTTP_TLS_CERTIFICATE=/tls/tls.crt"]
    options += ["--env", "REGISTRY_HTTP_TLS_KEY=/tls/tls.key"]
    container = run("docker", "run", "--detach", "--rm", *options, REGISTRY_IMAGE).strip()
    try:
        time.sleep(1)
        yield f"localhost:{port}/queve-nano-compose", certificate
    finally:
        run("docker", "rm", "--force", container)


@pytest.fixture(scope="module")
def release(
    registry: tuple[str, Path], tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Release]:
    address, certificate = registry
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    environment = {**os.environ, "SSL_CERT_FILE": str(certificate)}
    script = ROOT / "scripts" / "publish_compose.sh"
    run(script, "test", f"{address}:test", env=environment)

    directory = tmp_path_factory.mktemp("deployment")
    init(directory, "--base-url", f"https://127.0.0.1:{free_port()}")
    # What the test changes: the registry, and what could be in use on this machine.
    compose = directory / "compose.yaml"
    text = compose.read_text(encoding="utf-8")
    assert "docker.io/queveai/queve-nano-compose:test\n" in text
    text = text.replace("docker.io/queveai/queve-nano-compose", address)
    compose.write_text(text, encoding="utf-8")
    with (directory / ".env").open("a", encoding="utf-8") as file:
        file.write("COMPOSE_PROJECT_NAME=nano-release-test\n")
        file.write("HTTP_PORT=0\nKEYCLOAK_PORT=0\nLITELLM_PORT=0\nPROMETHEUS_PORT=0\n")
    deployment = Release(directory, certificate)
    try:
        deployment.compose("up", "--detach", "--wait", "--wait-timeout", "300")
        yield deployment
    finally:
        deployment.compose("down", "--volumes")


def test_configuration_and_data_persist(release: Release) -> None:
    person = Chat(release, "alice")
    assert person.send("Hello")["type"] == "text"
    person.http.close()

    # The command again changes nothing, and neither do the containers from nothing.
    directory = release.env_file.parent
    compose = (directory / "compose.yaml").read_text(encoding="utf-8")
    before = release.env_file.read_text(encoding="utf-8")
    (directory / "compose.yaml").unlink()
    init(directory)
    assert release.env_file.read_text(encoding="utf-8") == before
    (directory / "compose.yaml").write_text(compose, encoding="utf-8")
    release.compose("down")
    release.compose("up", "--detach", "--wait", "--wait-timeout", "300")

    person = Chat(release, "alice")
    assert len(person.http.get("/api/convos").json()["conversations"]) == 1
    person.http.close()


def test_upgrade_of_keycloak(release: Release) -> None:
    """A release adds what it needs, and keeps what an administrator changed."""
    admin = Keycloak(release).admin
    # As in 0.2.0, which did not have this client.
    (client,) = admin.get("clients", params={"clientId": "nano"}).json()
    admin.delete(f"clients/{client['id']}").raise_for_status()
    realm = admin.get("").json()
    kept = {
        k: "" if "config-cli" in k or "adorsys" in k else v for k, v in realm["attributes"].items()
    }
    assert kept != realm["attributes"]
    changes = {"displayName": "Our AI", "attributes": kept}
    admin.put("", json=changes).raise_for_status()
    admin.post("clients", json={"clientId": "wiki"}).raise_for_status()
    (chat,) = admin.get("clients", params={"clientId": "chat"}).json()
    admin.put(f"clients/{chat['id']}", json={"description": "Changed"}).raise_for_status()

    release.compose("down")
    release.compose("up", "--detach", "--wait", "--wait-timeout", "300")

    enter(release, "alice").http.close()
    admin = Keycloak(release).admin
    assert admin.get("").json()["displayName"] == "Our AI"
    clients = {item["clientId"]: item for item in admin.get("clients").json()}
    assert "wiki" in clients
    assert clients["chat"]["description"] == "Changed"
    assert clients["chat"]["redirectUris"] == chat["redirectUris"]


def test_metrics_of_the_release(release: Release) -> None:
    query = ["promtool", "query", "instant", "http://127.0.0.1:9090", "up == 1"]
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        output = release.compose("exec", "-T", "prometheus", *query)
        if "litellm" in output and "engines" in output:
            return
        time.sleep(2)
    pytest.fail(output)


def resolved(directory: Path, env_file: Path) -> dict[str, Any]:
    text = run(ROOT / "scripts" / "embed_configs.py", "test")
    (directory / "compose.yaml").write_text(text, encoding="utf-8")
    command = ["docker", "compose", "--env-file", str(env_file), "--file", "compose.yaml"]
    environment = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    output = run(*command, "config", "--format", "json", cwd=directory, env=environment)
    config: dict[str, Any] = json.loads(output)
    return config


def test_only_needs_the_registry(tmp_path: Path, configured: Stack) -> None:
    env_file = tmp_path / ".env"
    shutil.copy(configured.env_file, env_file)
    with env_file.open("a", encoding="utf-8") as file:
        file.write("BASE_URL=https://ai.example.org\nSETUP=external\n")
    config = resolved(tmp_path, env_file)
    services = config["services"]
    # Publishing ignores a local file, and it would be missing on the other machine.
    assert all("content" in entry for entry in config["configs"].values())
    volumes = [volume for service in services.values() for volume in service.get("volumes", [])]
    assert {volume["type"] for volume in volumes} == {"volume"}
    assert not any("build" in service for service in services.values())
    # A deployment has neither test people nor the test model.
    assert not any("llama" in name for name in services)
    targets = [entry["target"] for entry in services["keycloak"]["configs"]]
    assert "/opt/keycloak/data/import/organization-realm.json" not in targets


def test_same_images_as_in_development(tmp_path: Path, configured: Stack) -> None:
    env_file = tmp_path / ".env"
    shutil.copy(configured.env_file, env_file)
    with env_file.open("a", encoding="utf-8") as file:
        file.write("BASE_URL=https://ai.example.org\nSETUP=trial\nCOMPOSE_PROFILES=trial\n")
    images = {n: s.get("image") for n, s in resolved(tmp_path, env_file)["services"].items()}
    assert images.pop("nano") == images.pop("batch") == IMAGE
    development = {n: s.get("image") for n, s in configured.config()["services"].items()}
    for built in ("nano", "batch", "fake-engine"):
        development.pop(built)
    assert images == development
