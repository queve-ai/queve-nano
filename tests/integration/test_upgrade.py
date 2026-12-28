"""A release, with data, is upgraded to this version, while people use it."""

import threading
import time
from pathlib import Path

import httpx2

from .browser import Chat
from .conftest import ROOT, Keycloak
from .test_pages import enter
from .test_release import IMAGE, Release, free_port, run

# The first one of the previous minor version, and the last one that is published.
# The ones before cannot be upgraded. Afterwards, the first one of the previous minor version.
FIRST_WITH_EDITIONS = (0, 8, 0)
LATEST = "https://github.com/queve-ai/queve-nano/releases/latest"
# Seconds without an answer: what the entry takes to be created again, if it changes.
CUT = 10


class People:
    """They ask each part twice a second, and one of them can wait for a long answer."""

    def __init__(self, deployment: Release, *, long: bool) -> None:
        self.deployment = deployment
        admin = {"Authorization": f"Bearer {deployment.secrets['LITELLM_MASTER_KEY']}"}
        url = f"{deployment.url('litellm', 4000)}/key/generate"
        key = httpx2.post(url, headers=admin, json={}, timeout=60).raise_for_status().json()["key"]
        self.key = {"Authorization": f"Bearer {key}"}
        self.cuts: dict[str, float] = {}
        self.failures: list[str] = []
        self.long = ""
        self.stop = threading.Event()
        parts = ("/", "/healthz", "/auth/realms/nano", "/v1/models", "/v1/chat/completions")
        self.threads = [threading.Thread(target=self.ask, args=(part,)) for part in parts]
        if long:
            self.threads.append(threading.Thread(target=self.wait_for_a_long_answer))

    def body(self, **options: object) -> dict[str, object]:
        messages = [{"role": "user", "content": "Hello"}]
        return {"model": self.deployment.model, "messages": messages, **options}

    def ask(self, path: str) -> None:
        self.cuts[path] = 0
        failing = 0.0  # since when
        with self.deployment.client() as client:
            while not self.stop.is_set():
                asked = time.monotonic()
                try:
                    if path.endswith("completions"):
                        answer = client.post(path, headers=self.key, json=self.body(max_tokens=2))
                    else:
                        answer = client.get(path, headers=self.key)
                    problem = (
                        "" if answer.status_code == 200 else f"{answer.status_code} {answer.text}"
                    )
                except httpx2.HTTPError as error:
                    problem = repr(error)
                if problem:
                    self.failures.append(f"{path}: {problem[:200]}")
                    failing = failing or asked
                    self.cuts[path] = max(self.cuts[path], time.monotonic() - failing)
                else:
                    failing = 0
                time.sleep(0.5)

    def wait_for_a_long_answer(self) -> None:
        body = self.body(max_tokens=2000, ignore_eos=True, stream=True)
        with (
            self.deployment.client() as client,
            client.stream("POST", "/v1/chat/completions", headers=self.key, json=body) as answer,
        ):
            for line in answer.iter_lines():
                self.long = line or self.long

    def __enter__(self) -> "People":
        for thread in self.threads:
            thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop.set()
        for thread in self.threads:
            thread.join()


def latest() -> str:
    """The latest release, or this same version while there is none with editions."""
    found = httpx2.get(LATEST).headers["location"].rpartition("/v")[2]
    return found if tuple(map(int, found.split("."))) >= FIRST_WITH_EDITIONS else "test"


def test_upgrade(tmp_path: Path) -> None:
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    previous = latest()
    deployment = Release(tmp_path)
    deployment.environment["COMPOSE_PROJECT_NAME"] = "nano-upgrade-test"
    deployment.environment["QUEVE_NANO_VERSION"] = previous
    volume = ["--volume", f"{tmp_path}:/config", "--workdir", "/config"]
    user = f"{tmp_path.stat().st_uid}:{tmp_path.stat().st_gid}"
    options = ["--deployment", "trial", "--base-url", f"https://127.0.0.1:{free_port()}"]
    image = f"queveai/queve-nano:{previous}"
    # It writes the script of that release, which is the one that upgrades.
    run("docker", "run", "--rm", "--user", user, *volume, image, "init", *options)
    try:
        deployment.script("start")
        deployment.model = deployment.secrets["MODEL_NAME"]  # an upgrade does not change it
        deployment.compose("exec", "-T", "web", "nano", "examples")
        with_data(deployment)
        assert version(deployment) == previous

        with People(deployment, long=False) as people:
            deployment.environment["QUEVE_NANO_VERSION"] = "test"
            deployment.script("upgrade", "test")
        del deployment.secrets
        print(people.cuts)
        assert max(people.cuts.values()) < CUT, people.cuts

        # The entry does not change now, so an answer in progress arrives complete.
        def containers() -> dict[str, str]:
            replaced = ("batches", "caddy", "keycloak", "litellm", "nodes", "web")
            return {name: deployment.compose("ps", "--quiet", name) for name in replaced}

        before = containers()
        with deployment.env_file.open("a", encoding="utf-8") as file:
            # One of the gateway, one of the web, and one of the batches and the nodes.
            file.write("FLEX_PRICE=0.4\nPEOPLE_CHECK_SECONDS=200\nTIMEZONE=Europe/Madrid\n")
        with People(deployment, long=True) as people:
            time.sleep(3)
            deployment.script("start")
        assert not people.failures
        assert people.long == "data: [DONE]"
        after = containers()
        assert {name for name in after if after[name] != before[name]} == {
            "batches",
            "litellm",
            "nodes",
            "web",
        }
        assert all(len(found.split()) == 1 for found in after.values())

        check(deployment)

        # And back, with the copy that the upgrade made: the files of that release are other ones.
        (copy,) = (tmp_path / "backups").iterdir()
        deployment.script("restore", str(copy), answer="restore\n")
        assert version(deployment) == previous
        person = Chat(deployment, "alice")
        assert len(person.http.get("/api/convos").json()["conversations"]) == 1
        person.http.close()
    finally:
        deployment.compose("--profile", "*", "down", "--volumes", "--remove-orphans")


def version(deployment: Release) -> str:
    """The one of the image. The code says its own, which is not `test`."""
    return deployment.compose("ps", "--format", "{{.Image}}", "web").strip().rpartition(":")[2]


def with_data(deployment: Release) -> None:
    person = Chat(deployment, "alice")
    assert person.send("Hello")["type"] == "text"
    person.http.close()
    admin = Keycloak(deployment).admin
    admin.put("", json={"displayName": "Our AI"}).raise_for_status()
    admin.post("clients", json={"clientId": "wiki"}).raise_for_status()
    (chat,) = admin.get("clients", params={"clientId": "chat"}).json()
    admin.put(f"clients/{chat['id']}", json={"description": "Changed"}).raise_for_status()


def check(deployment: Release) -> None:
    images = deployment.compose("ps", "--format", "{{.Image}}", "web")
    assert images.strip() == IMAGE
    person = Chat(deployment, "alice")
    assert len(person.http.get("/api/convos").json()["conversations"]) == 1
    person.http.close()
    with enter(deployment, "alice") as browser:
        page = browser.http.get(f"{deployment.base_url}/portal").text
        assert "personal-" in page
        assert "physics-lab" in page

    # What the administrator changed in Keycloak stays.
    admin = Keycloak(deployment).admin
    assert admin.get("").json()["displayName"] == "Our AI"
    clients = {item["clientId"]: item for item in admin.get("clients").json()}
    assert "wiki" in clients
    assert clients["chat"]["description"] == "Changed"
