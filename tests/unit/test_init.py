import json
import stat
from importlib.metadata import version

import pytest

from nano.__main__ import main

ISSUER = "https://login.example.org/realms/people"


def init(directory, *options):
    main(["init", "--directory", str(directory), *options])
    lines = (directory / ".env").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))


def test_generates_different_secrets_only_readable_by_the_owner(tmp_path):
    values = init(tmp_path, "--secrets-only")
    assert values["LITELLM_MASTER_KEY"].startswith("sk-")
    assert all(len(value) >= 32 for value in values.values())
    assert len(set(values.values())) == len(values)
    assert len(bytes.fromhex(values["CHAT_CREDS_KEY"])) == 32
    assert len(bytes.fromhex(values["CHAT_CREDS_IV"])) == 16
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600


def test_trial_on_this_machine_by_default(tmp_path, capsys):
    values = init(tmp_path)
    assert values["BASE_URL"] == "https://127.0.0.1:8443"
    assert values["SITE_ADDRESS"] == "https://127.0.0.1"
    assert values["HTTPS_PORT"] == "8443"
    assert values["BIND_ADDRESS"] == "127.0.0.1"
    assert values["SETUP"] == values["COMPOSE_PROFILES"] == "trial"
    compose = (tmp_path / "compose.yaml").read_text(encoding="utf-8")
    assert f"oci://docker.io/queveai/queve-nano-compose:{version('nano')}\n" in compose
    output = capsys.readouterr().out
    assert "docker compose up" in output
    assert not any(values[name] in output for name in values if "SECRET" in name or "KEY" in name)


def test_deployment_with_the_provider_of_the_organization(tmp_path, monkeypatch):
    monkeypatch.setenv("IDP_CLIENT_SECRET", "from-the-provider")
    asked = []
    endpoints = {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/auth",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/keys",
    }
    monkeypatch.setattr("nano.init.fetch", lambda url: asked.append(url) or json.dumps(endpoints))
    options = ["--base-url", "https://ai.example.org/", "--bind", "0.0.0.0"]
    options += ["--tls-email", "admin@example.org"]
    values = init(tmp_path, *options, "--idp-issuer", ISSUER, "--idp-client-id", "platform")
    assert asked == [f"{ISSUER}/.well-known/openid-configuration"]
    assert values["BASE_URL"] == values["SITE_ADDRESS"] == "https://ai.example.org"
    assert values["HTTPS_PORT"] == "443"
    assert values["BIND_ADDRESS"] == "0.0.0.0"
    assert values["TLS"] == "admin@example.org"
    assert values["IDP_TOKEN_URL"] == f"{ISSUER}/token"
    assert values["IDP_CLIENT_SECRET"] == "from-the-provider"
    assert values["IDP_LOGOUT_URL"] == ""
    assert values["SETUP"] == "external"
    assert values["COMPOSE_PROFILES"] == ""


def test_upgrade_only_changes_the_release(tmp_path):
    before = init(tmp_path, "--base-url", "https://ai.example.org")
    path = tmp_path / ".env"
    text = path.read_text(encoding="utf-8")
    text = text.replace(f"POSTGRES_PASSWORD={before['POSTGRES_PASSWORD']}\n", "")
    path.write_text(f"# My notes\n{text}PERSONAL_BUDGET=20", encoding="utf-8")

    compose = tmp_path / "compose.yaml"
    current = compose.read_text(encoding="utf-8")
    compose.write_text(current.replace(version("nano"), "0.0.1"), encoding="utf-8")

    after = init(tmp_path)
    assert compose.read_text(encoding="utf-8") == current
    assert after.pop("PERSONAL_BUDGET") == "20"
    assert after.pop("POSTGRES_PASSWORD") != before.pop("POSTGRES_PASSWORD")
    assert after == before
    assert path.read_text(encoding="utf-8").startswith("# My notes\n")


def test_does_not_replace_another_compose_file(tmp_path):
    (tmp_path / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"compose\.yaml"):
        init(tmp_path)
    assert not (tmp_path / ".env").exists()


def test_an_option_does_not_replace_a_saved_value(tmp_path):
    before = init(tmp_path)
    with pytest.raises(SystemExit, match="BASE_URL"):
        init(tmp_path, "--base-url", "https://ai.example.org")
    assert init(tmp_path) == before


@pytest.mark.parametrize(
    "options",
    [
        ["--base-url", "http://ai.example.org"],
        ["--base-url", "https://ai.example.org/path"],
        ["--idp-issuer", ISSUER],
        ["--bind", "0.0.0.0"],
    ],
    ids=["without TLS", "with a path", "without the client", "trial open to the network"],
)
def test_rejects_what_would_not_work_or_is_not_safe(tmp_path, options):
    with pytest.raises(SystemExit):
        init(tmp_path, *options)
    assert not (tmp_path / ".env").exists()
