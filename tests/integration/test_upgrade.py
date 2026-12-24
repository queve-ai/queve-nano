"""The last release, with data, is upgraded to this version."""

import json
import re
import shutil
from pathlib import Path

from .browser import Chat
from .conftest import MODEL, ROOT, Keycloak
from .test_pages import enter
from .test_release import IMAGE, Release, free_port, run

PREVIOUS = "queveai/queve-nano:0.2.0"


class Upgraded(Release):
    """It has the external provider that 0.2.0 simulated in its trial."""

    realm = "organization"
    model = MODEL


def test_upgrade_from_the_last_release(tmp_path: Path) -> None:
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    deployment = Upgraded(tmp_path)
    deployment.environment["COMPOSE_PROJECT_NAME"] = "nano-upgrade-test"
    volume = ["--volume", f"{tmp_path}:/config", "--workdir", "/config"]
    address = f"https://127.0.0.1:{free_port()}"
    user = f"{tmp_path.stat().st_uid}:{tmp_path.stat().st_gid}"
    run("docker", "run", "--rm", "--user", user, *volume, PREVIOUS, "init", "--base-url", address)
    try:
        deployment.compose("up", "--detach", "--wait", "--wait-timeout", "300")
        with_data(deployment)

        # A trial is not upgraded: from here on, it is a deployment with an external provider.
        text = deployment.env_file.read_text(encoding="utf-8")
        text = re.sub(r"(?m)^SETUP=.*$", "SETUP=external", text)
        deployment.env_file.write_text(text, encoding="utf-8")
        shutil.copy(ROOT / "queve-nano", tmp_path)
        deployment.script("upgrade", "test")
        del deployment.secrets

        check(deployment)
    finally:
        deployment.compose("down", "--volumes", "--remove-orphans")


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
    assert deployment.secrets["DEPLOYMENT"] == "production"
    person = Chat(deployment, "alice")
    assert len(person.http.get("/api/convos").json()["conversations"]) == 1
    person.http.close()
    with enter(deployment, "alice") as browser:
        page = browser.http.get(f"{deployment.base_url}/portal").text
        assert "personal-" in page
        assert "physics-lab" not in page

    # What the administrator changed in Keycloak stays.
    admin = Keycloak(deployment).admin
    assert admin.get("").json()["displayName"] == "Our AI"
    clients = {item["clientId"]: item for item in admin.get("clients").json()}
    assert "wiki" in clients
    assert clients["chat"]["description"] == "Changed"
    assert json.dumps(clients["chat"]["redirectUris"]).count(deployment.base_url) == 1
