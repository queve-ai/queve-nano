"""A production deployment, installed without questions, and what changes later in it."""

import shutil
from pathlib import Path

import httpx2
import pytest

from .browser import Chat
from .conftest import ROOT, Keycloak
from .test_pages import enter
from .test_release import IMAGE, Release, free_port, run

PASSWORD = "a-password-of-carol"


def test_production(tmp_path: Path) -> None:
    run("docker", "build", "--build-arg", "RELEASE=test", "--tag", IMAGE, ".", cwd=ROOT)
    deployment = Release(tmp_path)
    deployment.environment["COMPOSE_PROJECT_NAME"] = "nano-production-test"
    shutil.copy(ROOT / "queve-nano", tmp_path)
    certificate(deployment)
    options = {
        "--deployment": "production",
        "--base-url": f"https://127.0.0.1:{free_port()}",
        "--certificate": "files",
        "--sign-in": "keycloak",
        "--chat": "no",
        "--engine": "none",
    }
    try:
        words = [word for option in options.items() for word in option]
        without = [word for word in words if word not in ("--base-url", options["--base-url"])]
        with pytest.raises(AssertionError, match="BASE_URL"):
            deployment.script("install", *without)
        assert not deployment.env_file.exists()

        deployment.script("install", *words)
        nothing_else(deployment)
        person(deployment)
        engine_and_chat(deployment)
        managed_nodes(deployment)
    finally:
        deployment.compose("down", "--volumes", "--remove-orphans")


def certificate(deployment: Release) -> None:
    folder = deployment.directory / "certificates"
    folder.mkdir()
    names = ["-subj", "/CN=Organization", "-addext", "subjectAltName=IP:127.0.0.1"]
    files = ["-keyout", folder / "tls.key", "-out", folder / "tls.crt"]
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", *names, *files)
    deployment.certificate = folder / "tls.crt"


def nothing_else(deployment: Release) -> None:
    """Neither examples nor services that this configuration does not need."""
    running = set(deployment.compose("ps", "--services").split())
    assert "nano" in running
    assert not {"chat", "ferretdb", "documentdb", "llama-cpp", "vllm", "sglang"} & running
    assert Keycloak(deployment).admin.get("users").json() == []
    assert models(deployment) == []
    key = {"Authorization": f"Bearer {deployment.secrets['LITELLM_MASTER_KEY']}"}
    teams = httpx2.get(f"{deployment.url('litellm', 4000)}/team/list", headers=key, timeout=60)
    names = {team["team_alias"] for team in teams.raise_for_status().json()}
    assert not {"physics-lab", "library-assistant"} & names


def models(deployment: Release) -> list[str]:
    key = {"Authorization": f"Bearer {deployment.secrets['LITELLM_MASTER_KEY']}"}
    answer = httpx2.get(f"{deployment.url('litellm', 4000)}/v1/models", headers=key, timeout=60)
    return [model["id"] for model in answer.raise_for_status().json()["data"]]


def person(deployment: Release) -> None:
    """The administrator creates an account, and its owner signs in."""
    account = {
        "username": "carol",
        "email": "carol@example.org",
        "firstName": "Carol",
        "lastName": "Example",
        "enabled": True,
        "credentials": [{"type": "password", "value": PASSWORD}],
    }
    Keycloak(deployment).admin.post("users", json=account).raise_for_status()
    deployment.secrets["DEV_USER_PASSWORD"] = PASSWORD
    with enter(deployment, "carol") as browser:
        assert "personal-" in browser.http.get(f"{deployment.base_url}/portal").text


def engine_and_chat(deployment: Release) -> None:
    """They are added later, and the account stays."""
    for name, value in {
        "CHAT": "yes",
        "ENGINE": "llama-cpp",
        "ENGINE_GPU": "no",
        "MODEL": "unsloth/granite-4.0-350m-GGUF:Q4_K_M",
        "MODEL_NAME": deployment.model,
    }.items():
        deployment.change(name, value)
    deployment.environment["GATEWAY_WORKERS"] = "2"
    deployment.script("start")
    assert "2 worker(s)" in deployment.compose("logs", "litellm")
    assert deployment.model in models(deployment)
    carol = Chat(deployment, "carol")
    assert carol.send("Hello")["type"] == "text"
    carol.http.close()


def managed_nodes(deployment: Release) -> None:
    """What Komodo knows of the nodes is also in the copies."""
    deployment.change("MANAGED_NODES", "yes")
    deployment.script("start")
    assert "PERIPHERY_ONBOARDING_KEY" in deployment.script("node", "add", "lab", "--managed")
    deployment.script("backup")
    (copy,) = (deployment.directory / "backups").iterdir()
    assert (copy / "komodo-database.tar.gz").exists()
    deployment.script("node", "remove", "lab")
    deployment.script("restore", str(copy), answer="restore\n")
    assert "machine not connected" in deployment.script("node", "list")
    deployment.script("node", "remove", "lab")

    deployment.change("MANAGED_NODES", "no")
    deployment.script("start")
    assert not [name for name in deployment.compose("ps", "--services").split() if "komodo" in name]
