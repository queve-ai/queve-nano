"""What a person does with a release: configure it, start it, restart it and upgrade it.

Everything is done with the script `queve-nano`, in a directory with nothing else.
"""

import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest

from .browser import Chat
from .conftest import ROOT, Stack
from .test_dashboards import enter as enter_dashboards
from .test_pages import enter

IMAGE = "queveai/queve-nano:test"
PROJECT = "nano-release-test"


def run(*command: str | Path, **options: Any) -> str:
    done = subprocess.run(command, capture_output=True, text=True, check=False, **options)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def quiet_port() -> int:
    """Not one that the system gives: another program could take it until it is used."""
    while True:
        port = secrets.choice(range(20000, 30000))
        with contextlib.suppress(OSError), socket.create_server(("127.0.0.1", port)):
            return port


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
        return port


class Release(Stack):
    """The directory of a deployment, which starts with only the script."""

    realm = "nano"
    model = "demo-model"
    installed = ""  # what the installation says

    def __init__(self, directory: Path) -> None:
        super().__init__(directory / ".env")
        self.directory = directory
        # What could be in use on this machine.
        ports = ("HTTP_PORT", "KEYCLOAK_PORT", "KOMODO_PORT", "LITELLM_PORT", "PROMETHEUS_PORT")
        self.environment = {**os.environ, **dict.fromkeys(ports, "0")}
        self.environment |= {"ENGINE_PORT": "0", "LOGS_PORT": "0"}
        self.environment |= {"LOGS_SYSLOG_PORT": str(quiet_port())}
        self.environment |= {"COMPOSE_PROJECT_NAME": PROJECT, "QUEVE_NANO_VERSION": "test"}

    @property
    def base_url(self) -> str:
        return self.secrets["BASE_URL"]

    def compose(self, *args: str) -> str:
        return run("docker", "compose", *args, cwd=self.directory, env=self.environment)

    def script(self, *args: str, answer: str = "") -> str:
        # From another directory: it has to find its own.
        script = self.directory / "queve-nano"
        return run(script, *args, env=self.environment, input=answer, cwd="/")

    def change(self, name: str, value: str) -> None:
        text = self.env_file.read_text(encoding="utf-8")
        text = re.sub(rf"(?m)^{name}=.*$", f"{name}={value}", text)
        self.env_file.write_text(text, encoding="utf-8")


@pytest.fixture(scope="module")
def release(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Release]:
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    deployment = Release(tmp_path_factory.mktemp("deployment"))
    shutil.copy(ROOT / "queve-nano", deployment.directory)
    try:
        deployment.installed = deployment.script(
            "install", "--deployment", "trial", "--base-url", f"https://127.0.0.1:{free_port()}"
        )
        assert f"Ready: {deployment.base_url}" in deployment.installed
    except AssertionError:
        # Which service has failed, and what it said.
        print(deployment.compose("ps", "--all"), deployment.compose("logs", "--tail", "40"))
        deployment.script("uninstall", "--delete-data", answer="delete\n")
        raise
    try:
        yield deployment
    finally:
        deployment.script("uninstall", "--delete-data", answer="delete\n")
        project = f"label=com.docker.compose.project={PROJECT}"
        assert not run("docker", "ps", "--all", "--quiet", "--filter", project)
        assert not run("docker", "volume", "ls", "--quiet", "--filter", project)


def conversations(release: Release) -> int:
    person = Chat(release, "alice")
    found: list[Any] = person.http.get("/api/convos").json()["conversations"]
    person.http.close()
    return len(found)


def test_trial_has_examples(release: Release) -> None:
    projects = {"alice": "physics-lab", "bob": "library-assistant"}
    for person, own in projects.items():
        with enter(release, person) as browser:
            page = browser.http.get(f"{release.base_url}/portal").text
            assert all(
                f'href="/portal/projects/{project}"' in page for project in projects.values()
            )
            members = f"{release.base_url}/portal/projects/{own}/members"
            assert browser.http.get(members).status_code == 200


def test_the_dashboards_of_a_trial_are_for_its_administrator(release: Release) -> None:
    for person, status in {"admin": 200, "alice": 401}.items():
        with enter_dashboards(release, person) as browser:
            assert browser.http.get("/grafana/api/user").status_code == status


def test_trial_has_a_key(release: Release) -> None:
    key = {"Authorization": f"Bearer {release.secrets['DEMO_KEY']}"}
    body = {"model": release.model, "messages": [{"role": "user", "content": "Hello"}]}
    with release.client() as client:
        answer = client.post(
            "/api/openai/v1/chat/completions", headers=key, json={**body, "max_tokens": 5}
        )
        assert answer.status_code == 200, answer.text
        credit = client.get("/api/queve/v1/key", headers=key).json()["data"]
    assert (credit["label"], credit["limit"]) == ("demo", 20)


def test_what_the_installation_says_to_try_works(release: Release) -> None:
    """The first thing that somebody copies."""
    found = re.search(r"^  cd .+?\n\n", release.installed, re.DOTALL | re.MULTILINE)
    assert found, release.installed
    answer = run("bash", "-c", found[0].replace("curl ", "curl --fail-with-body --silent "))
    assert json.loads(answer)["choices"], answer


def test_configuration_and_data_persist(release: Release) -> None:
    person = Chat(release, "alice")
    assert person.send("Hello")["type"] == "text"
    person.http.close()

    # Neither removing it nor an upgrade to the same version change anything.
    before = release.env_file.read_text(encoding="utf-8")
    release.script("uninstall")
    assert not release.compose("ps", "--all", "--quiet")
    release.script("upgrade", "test")
    assert release.env_file.read_text(encoding="utf-8") == before
    assert conversations(release) == 1

    # The upgrade has copied the databases.
    (copy,) = (release.directory / "backups").iterdir()
    assert copy.stat().st_mode & 0o077 == 0
    files = {".env", "compose.yaml", "engine.yaml", "editions", "queve-nano"}
    assert files <= {file.name for file in copy.iterdir()}

    # And it is possible to go back to them.
    person = Chat(release, "alice")
    person.send("This will be lost")
    person.http.close()
    assert conversations(release) == 2
    with pytest.raises(AssertionError, match="Nothing has changed"):
        release.script("restore", str(copy), answer="yes\n")
    release.script("restore", str(copy), answer="restore\n")
    assert conversations(release) == 1
    with enter(release, "alice") as browser:
        assert "physics-lab" in browser.http.get(f"{release.base_url}/portal").text


def test_upgrade_needs_the_copy(release: Release, tmp_path: Path) -> None:
    """If it fails in the middle, the upgrade stops."""
    before = release.env_file.read_text(encoding="utf-8")
    copies = set((release.directory / "backups").iterdir())
    gzip = tmp_path / "gzip"
    gzip.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    gzip.chmod(0o755)
    path = release.environment["PATH"]
    release.environment["PATH"] = f"{tmp_path}:{path}"
    try:
        with pytest.raises(AssertionError, match="nothing has changed"):
            release.script("upgrade", "test")
    finally:
        release.environment["PATH"] = path
    assert release.env_file.read_text(encoding="utf-8") == before
    assert set((release.directory / "backups").iterdir()) == copies


def test_mistakes_with_the_script(release: Release) -> None:
    before = release.env_file.read_text(encoding="utf-8")
    for command, message in {
        ("install",): "already installed",
        ("uninstall", "--all"): "Unknown option",
        ("uninstall", "--delete-data"): "Nothing has been deleted",
        ("restart",): "Usage",
    }.items():
        with pytest.raises(AssertionError, match=message):
            release.script(*command, answer="yes\n")
    assert release.env_file.read_text(encoding="utf-8") == before
    assert "healthy" in release.script("status")
    assert "check" in release.script("people", "--help")


def test_without_chat(release: Release) -> None:
    """The conversations stay, for when the chat is chosen again."""
    count = conversations(release)
    release.change("CHAT", "no")
    release.script("start")
    running = release.compose("ps", "--services").split()
    assert "web" in running
    assert not {"chat", "ferretdb", "documentdb"} & set(running)
    person = enter(release, "alice")
    for path in ("/", "/c/new"):
        response = person.http.get(f"{release.base_url}{path}", follow_redirects=False)
        assert response.headers["location"] == "/portal"
    assert "/oauth/openid" not in person.http.get(f"{release.base_url}/portal").text
    person.http.close()

    release.change("CHAT", "yes")
    release.script("start")
    assert conversations(release) == count
    person = Chat(release, "alice")
    assert person.send("Hello")["type"] == "text"
    person.http.close()


def test_changes_of_the_configuration(release: Release) -> None:
    """A new address and a certificate of the organization, and then as it was."""
    before = release.env_file.read_text(encoding="utf-8")
    count = conversations(release)
    certificates = release.directory / "certificates"
    names = ["-subj", "/CN=Organization", "-addext", "subjectAltName=IP:127.0.0.1"]
    files = ["-keyout", certificates / "tls.key", "-out", certificates / "tls.crt"]
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", *names, *files)
    release.change("BASE_URL", f"https://127.0.0.1:{free_port()}")
    release.change("CERTIFICATE", "files")
    release.change("MODEL_INPUT_PRICE", "9")  # it is only in a file inside the Compose file
    release.script("start")
    assert "0.000009" in release.compose("exec", "-T", "litellm", "cat", "/etc/litellm/models.yaml")
    old = release.base_url
    del release.secrets  # to read them again
    assert release.base_url != old
    release.certificate = certificates / "tls.crt"
    assert conversations(release) == count
    enter(release, "alice").http.close()

    release.change("CHAT", "maybe")
    with pytest.raises(AssertionError, match="CHAT must be one of"):
        release.script("start")

    release.env_file.write_text(before, encoding="utf-8")
    release.script("start")
    del release.secrets
    release.certificate = None
    assert conversations(release) == count


def test_new_container_that_does_not_work(release: Release) -> None:
    """The previous one goes on, and the administrator knows why and what to do."""
    override = release.directory / "compose.override.yaml"
    broken = "[sh, -c, 'echo broken on purpose; exit 1']"
    override.write_text(f"services: {{web: {{entrypoint: {broken}}}}}\n", encoding="utf-8")
    before = release.compose("ps", "--quiet", "web")
    with pytest.raises(AssertionError, match=r"(?s)broken on purpose.*restore backups"):
        release.script("start")
    assert release.compose("ps", "--all", "--quiet", "web") == before
    enter(release, "alice").http.close()
    # The script stops using it. Until then, Compose does not work without the file.
    override.unlink()
    release.script("start")


def test_logs_in_one_place(release: Release) -> None:
    def found(text: str) -> str:
        url = f"http://{release.compose('port', 'logs', '9428').strip()}/select/logsql/query"
        query = {"query": f'app_name:"web" "{text}"'}
        return httpx2.post(url, data=query).raise_for_status().text

    def arrives() -> str:
        """The log has the path of each request."""
        text = uuid.uuid4().hex
        with release.client() as person:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                person.get(f"/portal/{text}")
                time.sleep(1)
                if found(text):
                    return text
        pytest.fail("The logs do not arrive")

    first = arrives()
    # `docker compose logs` goes on working, and an upgrade does not lose them.
    assert first in release.compose("logs", "--no-color", "web")
    recreate = ("--force-recreate", "--no-deps", "--wait")
    release.compose("up", "--detach", *recreate, "logs", "web")
    arrives()
    assert found(first)

    # Docker does not start again a service that failed at the start, as with a full disk: the
    # alert of the services that do not answer has to know it.
    def wait_until(value: str) -> None:
        query = ["promtool", "query", "instant", "http://127.0.0.1:9090", 'up{job="logs"}']
        deadline = time.monotonic() + 60
        while True:
            output = release.compose("exec", "-T", "prometheus", *query)
            if f"=> {value} @" in output:
                return
            assert time.monotonic() < deadline, output
            time.sleep(2)

    wait_until("1")
    release.compose("stop", "logs")
    wait_until("0")
    release.change("LOGS", "no")
    release.script("start")
    assert "logs" not in release.compose("ps", "--services").split()
    # Without them, nothing asks: `up` still has the last answer for some minutes.
    targets = ["wget", "-qO-", "http://127.0.0.1:9090/api/v1/targets"]
    watched = release.compose("exec", "-T", "prometheus", *targets)
    assert "litellm:4000" in watched
    assert "logs:9428" not in watched


def test_metrics_of_the_release(release: Release) -> None:
    query = ["promtool", "query", "instant", "http://127.0.0.1:9090", "up == 1"]
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        output = release.compose("exec", "-T", "prometheus", *query)
        if "litellm" in output and "engines" in output:
            return
        time.sleep(2)
    pytest.fail(output)


def test_only_needs_the_images(tmp_path: Path, configured: Stack) -> None:
    """A local file would be missing on the other machine."""
    run(ROOT / "scripts" / "embed_configs.py", "test", tmp_path)
    files = [f"--file={path}" for path in sorted(tmp_path.glob("*.yaml"))]
    variables = [f"--env-file={configured.env_file}", f"--env-file={ROOT / 'compose.dev.env'}"]
    environment = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    command = ["docker", "compose", *variables, *files, "config", "--format", "json"]
    config = json.loads(run(*command, cwd=tmp_path, env=environment))
    services = config["services"]
    assert all("content" in entry for entry in config["configs"].values())
    volumes = [volume for service in services.values() for volume in service.get("volumes", [])]
    binds = [volume["target"] for volume in volumes if volume["type"] != "volume"]
    assert binds == ["/certificates"]
    assert not any("build" in service for service in services.values())
    assert {services[name]["image"] for name in ("batches", "nodes", "web")} == {IMAGE}
    # Without it, the logs grow until they fill the disk.
    stay = [service for service in services.values() if "restart" in service]
    assert stay
    assert all(service["logging"] == {"driver": "local"} for service in stay)
    # A deployment has neither test people nor an engine.
    assert not any("llama" in name for name in services)
    sources = [entry["source"] for entry in services["identity"]["configs"]]
    assert "identity-people-external" in sources
