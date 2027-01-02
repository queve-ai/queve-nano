"""A release, with data, is upgraded to this version, while people use it."""

import re
import threading
import time
from pathlib import Path

import httpx2
import pytest

from .browser import Chat
from .conftest import ROOT, Keycloak
from .test_applications import OUTSIDE, Application
from .test_pages import enter
from .test_production import certificate
from .test_release import IMAGE, Release, free_port, run

# The first one of the previous minor version, and the last one that is published.
# The ones before cannot be upgraded. Afterwards, the first one of the previous minor version.
FIRST_WITH_EDITIONS = (0, 10, 0)
LATEST = "https://github.com/queve-ai/queve-nano/releases/latest"
# Seconds without an answer: what the entry takes to be created again, if it changes.
CUT = 10
# Without the model, only if its engine changes: it loads the model again.
ENGINE_CUT = 60
ANSWERS = "/api/openai/v1/chat/completions"
CHAT = "the chat"
# Seconds in which nobody can sign in and write in the chat: all of its many steps have to work.
CHAT_CUT = 45
REST = 0.05  # up to 20 requests a second to each part


class People:
    """They ask each part without a rest, sign in, and write in the chat. One can wait for a long
    answer."""

    def __init__(self, deployment: Release, *, long: bool) -> None:
        self.deployment = deployment
        admin = {"Authorization": f"Bearer {deployment.secrets['LITELLM_MASTER_KEY']}"}
        url = f"{deployment.url('litellm', 4000)}/key/generate"
        key = httpx2.post(url, headers=admin, json={}, timeout=60).raise_for_status().json()["key"]
        self.key = {"Authorization": f"Bearer {key}"}
        self.cuts: dict[str, float] = {}
        self.failures: list[str] = []
        self.long = ""
        self.long_seconds = 0.0
        self.conversations = 0
        self.stop = threading.Event()
        parts = ("/", "/healthz", "/auth/realms/nano", "/api/openai/v1/models", ANSWERS)
        self.threads = [threading.Thread(target=self.ask, args=(part,)) for part in parts]
        self.threads.append(threading.Thread(target=self.write_in_the_chat))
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
                failing = self.note(path, problem, failing or asked)
                time.sleep(REST)

    def note(self, part: str, problem: str, since: float) -> float:
        """Since when it fails, or 0."""
        if not problem:
            return 0
        self.failures.append(f"{part}: {problem[:200]}")
        self.cuts[part] = max(self.cuts[part], time.monotonic() - since)
        return since

    def write_in_the_chat(self) -> None:
        """Somebody who enters each time, with their password."""
        self.cuts[CHAT] = 0
        failing = 0.0
        while not self.stop.is_set():
            asked = time.monotonic()
            try:
                person = Chat(self.deployment, "bob")
                kind = person.send("Hello")["type"]
                person.http.close()
                problem = "" if kind == "text" else f"the answer is of type {kind}"
                self.conversations += not problem
            # Any step can fail, also the ones that check what arrives.
            except (Exception, pytest.fail.Exception) as error:
                problem = repr(error)
            failing = self.note(CHAT, problem, failing or asked)
            time.sleep(1)

    def wait_for_a_long_answer(self) -> None:
        body = self.body(max_tokens=2000, ignore_eos=True, stream=True)
        started = time.monotonic()
        with (
            self.deployment.client() as client,
            client.stream("POST", ANSWERS, headers=self.key, json=body) as answer,
        ):
            for line in answer.iter_lines():
                self.long = line or self.long
                self.long_seconds = time.monotonic() - started

    def waited_little(self, *, same_engine: bool) -> None:
        print(self.cuts, self.conversations, "the same engine:", same_engine)
        assert self.conversations, self.failures[-5:]
        limits = {CHAT: CHAT_CUT, ANSWERS: CUT if same_engine else ENGINE_CUT}
        for part, cut in self.cuts.items():
            assert cut < limits.get(part, CUT), (part, self.cuts, self.failures[-5:])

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


def test_upgrade(tmp_path: Path) -> None:  # noqa: PLR0915
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    previous = latest()
    deployment = Release(tmp_path)
    deployment.environment["COMPOSE_PROJECT_NAME"] = "nano-upgrade-test"
    deployment.environment["QUEVE_NANO_VERSION"] = previous
    volume = ["--volume", f"{tmp_path}:/config", "--workdir", "/config"]
    user = f"{tmp_path.stat().st_uid}:{tmp_path.stat().st_gid}"
    options = ["--deployment", "trial", "--base-url", f"https://127.0.0.1:{free_port()}"]
    # With the one of the organization, the entry has to be replaced as with the others.
    certificate(deployment)
    options += ["--certificate", "files"]
    image = f"queveai/queve-nano:{previous}"
    # It writes the script of that release, which is the one that upgrades.
    run("docker", "run", "--rm", "--user", user, *volume, image, "init", *options)
    # In a machine with many processors, it takes all of them and the long answer does not end.
    threads = "services: {llama-cpp: {environment: {LLAMA_ARG_THREADS: 8}}}\n"
    (tmp_path / "compose.override.yaml").write_text(threads, encoding="utf-8")
    try:
        deployment.script("start")
        deployment.model = deployment.secrets["MODEL_NAME"]  # an upgrade does not change it
        deployment.compose("exec", "-T", "web", "nano", "examples")
        with_data(deployment)
        key = member_key(deployment)
        application, its_key = with_an_application(deployment)
        assert version(deployment) == previous

        engine = deployment.compose("ps", "--quiet", "llama-cpp")
        assert engine
        with People(deployment, long=False) as people:
            deployment.environment["QUEVE_NANO_VERSION"] = "test"
            deployment.script("upgrade", "test")
        same_engine = deployment.compose("ps", "--quiet", "llama-cpp") == engine
        del deployment.secrets
        people.waited_little(same_engine=same_engine)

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
        assert people.conversations
        # The gateway waits ten minutes for it.
        assert people.long == "data: [DONE]", f"it was cut after {people.long_seconds:.0f} s"
        after = containers()
        assert {name for name in after if after[name] != before[name]} == {
            "batches",
            "litellm",
            "nodes",
            "web",
        }
        assert all(len(found.split()) == 1 for found in after.values())

        check(deployment)
        keeps_their_place(deployment, key)
        the_application_goes_on(deployment, application, its_key)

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


def gateway(deployment: Release) -> httpx2.Client:
    headers = {"Authorization": f"Bearer {deployment.secrets['LITELLM_MASTER_KEY']}"}
    return httpx2.Client(base_url=deployment.url("litellm", 4000), headers=headers, timeout=60)


def member_key(deployment: Release) -> str:
    """Bob is in the project of Alice, with a limit of 5 credits."""
    data = {"name": "before", "days": "30"}
    origin = {"Origin": deployment.base_url}
    with enter(deployment, "bob") as bob:
        page = bob.http.post("/portal/projects/physics-lab/keys", data=data, headers=origin)
    found = re.search(r'id="secret">([^<]+)<', page.raise_for_status().text)
    assert found
    return found[1].strip()


def with_an_application(deployment: Release) -> tuple[Application, str]:
    """With its own project, as an administrator registers it in the release. Bob uses it."""

    def nano(*args: str, **options: str) -> str:
        variables = [word for name, value in options.items() for word in ("-e", f"{name}={value}")]
        return deployment.compose("exec", "-T", *variables, "web", "nano", *args)

    limits = ("--each-user", "3", "--budget", "50", "--allow", "@example.org")
    options = ("--own-project", *limits, "--from", "any")
    # That release does not accept `--trusted` with its own project.
    application = Application(deployment, nano, "notes", "--third-party", *options)
    return application, the_key_of_bob(deployment, application)


def the_key_of_bob(deployment: Release, application: Application) -> str:
    token = {"X-Person-Token": application.token("bob")}
    with deployment.client() as client:
        client.auth = (application.name, application.secret)
        answer = client.put(f"{OUTSIDE}/projects/notes/key", headers=token).raise_for_status()
    return str(answer.json()["key"])


def the_application_goes_on(deployment: Release, application: Application, key: str) -> None:
    """Its project is now as the others: its people stay, and it can have an owner."""
    token = {"X-Person-Token": application.token("bob")}
    body = {"model": deployment.model, "messages": [{"role": "user", "content": "Hello"}]}
    with deployment.client() as client:
        credential = (application.name, application.secret)
        answer = client.get(f"{OUTSIDE}/projects", headers=token, auth=credential)
        (found,) = answer.raise_for_status().json()["projects"]
        assert (found["id"], found["role"], found["limit"]) == ("notes", "consumer", 3)
        for secret in (key, the_key_of_bob(deployment, application)):
            headers = {"Authorization": f"Bearer {secret}"}
            assert client.post(ANSWERS, headers=headers, json=body).status_code == 200
    application.nano("projects", "role", "notes", "alice@example.org", "owner")
    with enter(deployment, "alice") as alice:
        page = alice.http.get("/portal/projects/notes/members")
        assert page.status_code == 200
        assert "bob@example.org" in page.text


def keeps_their_place(deployment: Release, key: str) -> None:
    headers = {"Authorization": f"Bearer {key}"}
    with deployment.client() as client:
        found = client.get("/api/queve/v1/key", headers=headers).raise_for_status().json()["data"]
        body = {"model": deployment.model, "messages": [{"role": "user", "content": "Hello"}]}
        assert client.post(ANSWERS, headers=headers, json=body).status_code == 200
    assert (found["limit"], found["project"]["role"]) == (5, "editor")
    with enter(deployment, "bob") as bob:
        page = bob.http.get("/portal/projects/physics-lab", headers={"Accept-Language": "en"})
        assert "Editor" in page.text
    with enter(deployment, "alice") as alice:
        page = alice.http.get("/portal/projects/physics-lab/members")
        assert page.status_code == 200
        assert "bob@example.org" in page.text
    with gateway(deployment) as admin:  # it would count twice
        team = admin.get("/team/info", params={"team_id": "physics-lab"}).json()
        budgets = [member["litellm_budget_table"] or {} for member in team["team_memberships"]]
        assert not any(budget.get("max_budget") for budget in budgets)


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
