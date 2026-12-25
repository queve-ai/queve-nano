"""The last release, with data, is upgraded to this version."""

from pathlib import Path

from .browser import Chat
from .conftest import ROOT, Keycloak
from .test_pages import enter
from .test_release import IMAGE, Release, free_port, run

PREVIOUS = "0.4.0"


def test_upgrade_from_the_last_release(tmp_path: Path) -> None:
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    deployment = Release(tmp_path)
    deployment.environment["COMPOSE_PROJECT_NAME"] = "nano-upgrade-test"
    deployment.environment["QUEVE_NANO_VERSION"] = PREVIOUS
    volume = ["--volume", f"{tmp_path}:/config", "--workdir", "/config"]
    user = f"{tmp_path.stat().st_uid}:{tmp_path.stat().st_gid}"
    options = ["--deployment", "trial", "--base-url", f"https://127.0.0.1:{free_port()}"]
    image = f"queveai/queve-nano:{PREVIOUS}"
    # It writes the script of that release, which is the one that upgrades.
    run("docker", "run", "--rm", "--user", user, *volume, image, "init", *options)
    try:
        deployment.script("start")
        deployment.compose("exec", "-T", "nano", "nano", "examples")
        with_data(deployment)
        assert version(deployment) == PREVIOUS

        deployment.environment["QUEVE_NANO_VERSION"] = "test"
        deployment.script("upgrade", "test")
        del deployment.secrets

        check(deployment)
    finally:
        deployment.compose("--profile", "*", "down", "--volumes", "--remove-orphans")


def version(deployment: Release) -> str:
    return deployment.compose("exec", "-T", "nano", "nano", "--version").split()[-1]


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
    images = deployment.compose("ps", "--format", "{{.Image}}", "nano")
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
