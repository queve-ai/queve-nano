"""The installer, here because this is the only edition that has all the others."""

import base64
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from nano.__main__ import main

ROOT = Path(__file__).parents[4]
ISSUER = "https://login.example.org/realms/people"


@pytest.fixture(scope="session")
def published(tmp_path_factory):
    """The Compose files and the declarations of the modules, as they are in the image."""
    directory = tmp_path_factory.mktemp("published") / "editions"
    script = ROOT / "scripts/embed_configs.py"
    subprocess.run([sys.executable, script, "test", directory], check=True)
    return directory


@pytest.fixture(autouse=True)
def share(tmp_path_factory, monkeypatch, published):
    directory = tmp_path_factory.mktemp("share")
    shutil.copytree(published, directory / "editions")
    for engine in ("llama-cpp", "vllm", "sglang"):
        (directory / "engines" / engine).mkdir(parents=True)
        (directory / "engines" / engine / "compose.yaml").write_text(engine, encoding="utf-8")
    (directory / "queve-nano").write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setattr("nano_install.init.SHARE", directory)
    return directory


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
    assert len(base64.b64decode(values["KOMODO_ENCRYPTION_KEY"])) == 32
    assert len(values["KOMODO_PRIVATE_KEY"]) == 32
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600


TRIAL = ("--deployment", "trial")
PRODUCTION = ("--deployment", "production", "--base-url", "https://ai.example.org")
BY_EMAIL = (
    *TRIAL, "--alerts-to", "a@example.org",
    "--smtp-host", "smtp.example.org:587", "--smtp-from", "ai@example.org",
)  # fmt: skip
SMALL = ("--nodes", "no", "--monitoring", "no")
OF_ORGANIZATION = (*PRODUCTION, "--idp-issuer", ISSUER, "--idp-client-id", "platform")


@pytest.fixture
def asked(monkeypatch):
    """The provider of the organization, and how many times it has been asked."""
    monkeypatch.setenv("IDP_CLIENT_SECRET", "from-the-provider")
    endpoints = {
        "authorization_endpoint": f"{ISSUER}/auth",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/keys",
    }
    urls = []
    monkeypatch.setattr(
        "nano_install.init.fetch", lambda url: urls.append(url) or json.dumps(endpoints)
    )
    return urls


def change(directory, name, value):
    path = directory / ".env"
    text = path.read_text(encoding="utf-8")
    assert f"\n{name}=" in text
    path.write_text(re.sub(rf"(?m)^{name}=.*$", f"{name}={value}", text), encoding="utf-8")


def test_trial(tmp_path, capsys):
    values = init(tmp_path, *TRIAL)
    assert values["BASE_URL"] == "https://127.0.0.1:8443"
    assert values["SITE_ADDRESS"] == "https://127.0.0.1"
    assert values["HTTPS_PORT"] == "8443"
    assert values["BIND_ADDRESS"] == "127.0.0.1"
    assert values["SIGN_IN"] == "keycloak"
    assert values["TLS"] == "internal"
    assert values["COMPOSE_PROFILES"] == "managed-nodes,logs"
    files = (
        "models-api-database",
        "models-api-batches",
        "models-api-nodes",
        "models-api-monitoring",
        "web-admin",
        "web-admin-monitoring",
    )
    modules = ":".join(f"editions/{name}.yaml" for name in (*files, "ai-services-chat"))
    assert values["COMPOSE_FILE"] == f"compose.yaml:{modules}:engine.yaml"
    assert values["DATABASES"] == "postgres,komodo-database,documentdb"
    assert values["MODEL"] == "unsloth/granite-4.0-350m-GGUF:Q4_K_M"
    assert values["MODEL_NAME"] == "demo-model"
    assert values["ENGINE_RUNTIME"] == "runc"
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600
    assert (tmp_path / "compose.yaml").exists()
    assert stat.S_IMODE((tmp_path / "queve-nano").stat().st_mode) == 0o755
    output = capsys.readouterr().out
    assert not any(v and v in output for n, v in values.items() if "SECRET" in n or "KEY" in n)


def test_production_with_people_in_keycloak(tmp_path):
    values = init(tmp_path, *PRODUCTION, *SMALL, "--chat", "no")
    assert values["BASE_URL"] == values["SITE_ADDRESS"] == "https://ai.example.org"
    assert values["HTTPS_PORT"] == "443"
    assert values["BIND_ADDRESS"] == "0.0.0.0"
    assert values["SIGN_IN"] == "keycloak"
    assert values["COMPOSE_FILE"] == (
        "compose.yaml:editions/models-api-database.yaml:editions/models-api-batches.yaml"
        ":editions/web-admin.yaml"
    )
    assert not {name for name in values if name.startswith("CHAT_")} - {"CHAT_HASH"}


def test_everything_of_the_edition_is_on(tmp_path):
    for name in "ab":
        (tmp_path / name).mkdir()
    trial, production = init(tmp_path / "a", *TRIAL), init(tmp_path / "b", *PRODUCTION)
    for name in ("COMPOSE_PROFILES", "DATABASES", "REPLACE"):
        assert production[name] == trial[name]
    assert f"{production['COMPOSE_FILE']}:engine.yaml" == trial["COMPOSE_FILE"]


def test_production_with_the_provider_of_the_organization(tmp_path, asked):
    values = init(tmp_path, *OF_ORGANIZATION, "--certificate-email", "admin@example.org")
    assert values["SIGN_IN"] == "organization"
    assert values["CERTIFICATE"] == "letsencrypt"
    assert values["TLS"] == "admin@example.org"
    assert values["IDP_TOKEN_URL"] == f"{ISSUER}/token"
    assert values["IDP_CLIENT_SECRET"] == "from-the-provider"
    # Starting again does not depend on it.
    assert init(tmp_path) == values
    assert asked == [f"{ISSUER}/.well-known/openid-configuration"]


def test_the_options_are_first_and_explained(tmp_path):
    init(tmp_path, *TRIAL)
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    options, generated = text.split("# Generated.")
    assert "# yes | no: the web chat, in the edition ai-services\nCHAT=yes\n" in options
    assert "# yes | no: metrics, dashboards and alerts\nMONITORING=yes\n" in options
    assert "CHAT_DB_PASSWORD" not in options
    assert "COMPOSE_PROFILES" in generated


def test_changes_of_the_options_are_applied(tmp_path, asked):
    before = init(tmp_path, *PRODUCTION)
    path = tmp_path / ".env"
    path.write_text(f"# My notes\n{path.read_text(encoding='utf-8')}BATCH_PRICE=0.5", "utf-8")
    for name, value in {
        "BASE_URL": "https://new.example.org:444",
        "CHAT": "no",
        "SIGN_IN": "organization",
        "IDP_ISSUER": ISSUER,
        "IDP_CLIENT_SECRET": r"with \1 and $",
    }.items():
        change(tmp_path, name, value.replace("\\", "\\\\"))
    after = init(tmp_path)
    assert after["SITE_ADDRESS"] == "https://new.example.org"
    assert after["HTTPS_PORT"] == "444"
    assert "chat" not in after["COMPOSE_FILE"]
    assert after["IDP_JWKS_URL"] == f"{ISSUER}/keys"
    assert after["IDP_CLIENT_SECRET"] == r"with \1 and $"
    assert after["BATCH_PRICE"] == "0.5"
    assert after["LITELLM_SALT_KEY"] == before["LITELLM_SALT_KEY"]
    assert path.read_text(encoding="utf-8").startswith("# My notes\n")
    assert len(asked) == 1


def test_certificate_of_the_organization(tmp_path):
    options = (*PRODUCTION, "--certificate", "files")
    with pytest.raises(SystemExit, match=r"certificates/tls\.crt"):
        init(tmp_path, *options)
    (tmp_path / "certificates").mkdir()
    for name in ("tls.crt", "tls.key"):
        (tmp_path / "certificates" / name).touch()
    values = init(tmp_path, *options)
    assert values["TLS"] == "/certificates/tls.crt /certificates/tls.key"
    # The entry only reads it when it starts: a new one has to replace it, and only that.
    assert init(tmp_path)["CADDY_HASH"] == values["CADDY_HASH"]
    os.utime(tmp_path / "certificates" / "tls.crt", (1, 1))
    after = init(tmp_path)
    changed = {name for name in after if after[name] != values[name]}
    assert changed == {"CADDY_HASH"}


def test_upgrade_only_adds_what_is_missing(tmp_path, share):
    before = init(tmp_path, *PRODUCTION)
    path = tmp_path / ".env"
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r"(?m)^NANO_DB_PASSWORD=.*\n", "", text), encoding="utf-8")
    new = "# `nano init` writes this file, 2\n"
    (share / "editions/models-api.yaml").write_text(new, encoding="utf-8")
    after = init(tmp_path)
    assert (tmp_path / "compose.yaml").read_text(encoding="utf-8") == new
    assert after.pop("NANO_DB_PASSWORD") != before.pop("NANO_DB_PASSWORD")
    hashes = ("CONFIG_HASH", "CADDY_HASH")
    assert {**after, **dict.fromkeys(hashes)} == {**before, **dict.fromkeys(hashes)}


def test_does_not_replace_another_compose_file(tmp_path):
    (tmp_path / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"compose\.yaml"):
        init(tmp_path, *TRIAL)
    assert not (tmp_path / ".env").exists()


def test_the_engine_of_a_trial_uses_little_memory(tmp_path):
    assert init(tmp_path, *TRIAL)["ENGINE_ARGS"] == "--kv-unified"
    change(tmp_path, "ENGINE_ARGS", "--ctx-size 8192")
    assert init(tmp_path)["ENGINE_ARGS"] == "--ctx-size 8192"


def test_a_parameter_does_not_replace_a_saved_value(tmp_path):
    before = init(tmp_path, *PRODUCTION)
    with pytest.raises(SystemExit, match="BASE_URL"):
        init(tmp_path, "--base-url", "https://other.example.org")
    assert init(tmp_path) == before


@pytest.mark.parametrize(
    ("options", "name"),
    [
        ([], "--deployment"),
        (["--deployment", "production"], "--base-url"),
        (["--deployment", "production", "--base-url", "http://ai.example.org"], "BASE_URL"),
        (["--deployment", "production", "--base-url", "https://a.example/path"], "BASE_URL"),
        ([*PRODUCTION, "--idp-issuer", ISSUER], "IDP_CLIENT_SECRET"),
        ([*PRODUCTION, "--certificate", "letsencrypt"], "--certificate-email"),
        ([*PRODUCTION, "--personal-budget", "many"], "PERSONAL_BUDGET"),
        ([*TRIAL, "--bind-address", "0.0.0.0"], "BIND_ADDRESS"),
        ([*TRIAL, "--idp-issuer", ISSUER], "SIGN_IN"),
        ([*PRODUCTION, *SMALL, "--alerts-to", "a@example.org"], "MONITORING"),
        ([*TRIAL, "--alerts-to", "a@example.org"], "--smtp-host"),
        ([*TRIAL, "--alerts", "slack", "--alerts-to", "a@example.org"], "ALERTS_TO"),
        ([*BY_EMAIL, "--smtp-user", "platform"], "SMTP_PASSWORD"),
    ],
)
def test_names_the_option_that_is_wrong_and_changes_nothing(tmp_path, monkeypatch, options, name):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(SystemExit, match=name):
        init(tmp_path, *options)
    assert not list(tmp_path.iterdir())


def test_a_wrong_change_changes_nothing(tmp_path):
    init(tmp_path, *PRODUCTION)
    change(tmp_path, "CHAT", "maybe")
    before = (tmp_path / ".env").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="CHAT must be one of: yes, no"):
        init(tmp_path)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == before


def test_trial_with_a_gpu(tmp_path):
    values = init(tmp_path, *TRIAL, "--engine-gpu", "yes")
    assert values["MODEL"] == "unsloth/granite-4.0-micro-GGUF:Q4_K_M"
    assert values["MODEL_NAME"] == "demo-model"
    assert values["ENGINE_RUNTIME"] == "nvidia"
    assert ":server-cuda-" in values["ENGINE_IMAGE"]


def test_engine_on_this_machine(tmp_path):
    options = (*PRODUCTION, "--engine", "vllm")
    with pytest.raises(SystemExit, match="--model"):
        init(tmp_path, *options)
    values = init(tmp_path, *options, "--model", "Qwen/Qwen3-8B", "--model-name", "qwen3-8b")
    assert (tmp_path / "engine.yaml").read_text(encoding="utf-8") == "vllm"
    assert values["MODEL_ADDRESS"] == "vllm:8000"
    assert values["MODEL_PROVIDER"] == "hosted_vllm"
    assert values["MODEL_INPUT_COST"] == "0.000001000000"
    assert not values["ENGINE_IMAGE"]

    # The engines of other machines are not in the configuration, but in LiteLLM.
    change(tmp_path, "ENGINE", "none")
    (tmp_path / "compose.override.yaml").touch()
    values = init(tmp_path)
    assert values["COMPOSE_FILE"].endswith(":editions/ai-services-chat.yaml:compose.override.yaml")
    assert values["MODELS"] == "external"


def test_logs_in_one_place(tmp_path, share):
    recipe = share / "engines/llama-cpp/compose.yaml"
    recipe.write_text(
        (ROOT / "editions/models-api/engines/llama-cpp/compose.yaml").read_text(encoding="utf-8")
    )
    init(tmp_path, *TRIAL, "--logs", "no", "--nodes", "no")
    before = [
        (tmp_path / name).read_text()
        for name in ("compose.yaml", "engine.yaml", "editions/web-admin.yaml")
    ]
    assert all("driver: syslog" not in text and "driver: local" in text for text in before)
    change(tmp_path, "LOGS", "yes")
    assert init(tmp_path)["COMPOSE_PROFILES"] == "logs"
    after = [
        (tmp_path / name).read_text()
        for name in ("compose.yaml", "engine.yaml", "editions/web-admin.yaml")
    ]
    assert all("driver: syslog" in text and "driver: local" not in text for text in after)


def test_alerts(tmp_path, monkeypatch):
    monkeypatch.setenv("SMTP_PASSWORD", "of-the-server")
    values = init(tmp_path, *BY_EMAIL, "--smtp-user", "platform")
    assert values["ALERTS"] == "email"
    assert values["SMTP_PASSWORD"] == "of-the-server"
    # Another one that does not need it.
    change(tmp_path, "ALERTS", "webhook")
    change(tmp_path, "ALERTS_TO", "https://hooks.example.org/1")
    assert init(tmp_path)["ALERTS"] == "webhook"


def test_a_module_turns_off_what_it_has(tmp_path):
    values = init(tmp_path, *PRODUCTION, "--monitoring", "no", "--chat", "no")
    assert values["COMPOSE_PROFILES"] == "managed-nodes"
    assert values["DATABASES"] == "postgres,komodo-database"
    assert values["LOGS"] == "yes"
    assert "driver: syslog" not in (tmp_path / "compose.yaml").read_text(encoding="utf-8")
    change(tmp_path, "NODES", "no")
    values = init(tmp_path)
    assert values["COMPOSE_PROFILES"] == ""
    assert values["DATABASES"] == "postgres"


def test_only_the_models(tmp_path):
    """Nothing of the larger editions: neither services, nor secrets, nor what they need."""
    values = init(tmp_path, *PRODUCTION, *SMALL, "--edition", "models-api", "--batches", "no")
    assert values["CHAT"] == "yes"  # for when the edition has it
    assert values["COMPOSE_FILE"] == "compose.yaml"
    assert values["REPLACE"] == "litellm"
    assert [path.name for path in (tmp_path / "editions").iterdir()] == []
    secrets = {name for name in values if re.search("SECRET|PASSWORD|KEY|TOKEN", name)}
    assert not {name for name in secrets if values[name] and name.startswith(("CHAT", "KEYCLOAK"))}
    # An edition can be added later.
    change(tmp_path, "EDITION", "web-admin")
    after = init(tmp_path)
    assert (
        after["COMPOSE_FILE"]
        == "compose.yaml:editions/models-api-database.yaml:editions/web-admin.yaml"
    )
    assert after["KEYCLOAK_DB_PASSWORD"]
    assert after["POSTGRES_PASSWORD"] == values["POSTGRES_PASSWORD"]


def test_a_project_without_the_larger_editions(tmp_path, share):
    """Somebody has removed their directories in a fork."""
    for path in (share / "editions").glob("*"):
        if path.stem.startswith(("web-admin", "ai-services")):
            path.unlink()
    values = init(tmp_path, *TRIAL)
    assert values["EDITION"] == "models-api"
    assert values["COMPOSE_FILE"].startswith("compose.yaml:editions/models-api-database.yaml:")


def test_the_options_can_be_written_before(tmp_path):
    options = "DEPLOYMENT=production\nEDITION=models-api\nBASE_URL=https://ai.example.org\n"
    (tmp_path / ".env").write_text(options, encoding="utf-8")
    after = init(tmp_path)
    assert after["EDITION"] == "models-api"
    assert after["BASE_URL"] == "https://ai.example.org"
    assert after["LITELLM_MASTER_KEY"].startswith("sk-")


def test_the_secrets_of_development_can_be_completed(tmp_path):
    before = init(tmp_path, "--secrets-only")
    assert "DEPLOYMENT" not in before
    assert init(tmp_path, "--secrets-only") == before


def test_a_deployment_without_editions_is_not_upgraded(tmp_path):
    before = "DEPLOYMENT=production\nBASE_URL=https://ai.example.org\nCHAT=yes\n"
    before += "LITELLM_MASTER_KEY=sk-1\n"
    (tmp_path / ".env").write_text(before, encoding="utf-8")
    with pytest.raises(SystemExit, match="cannot be upgraded"):
        init(tmp_path)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == before
    assert [path.name for path in tmp_path.iterdir()] == [".env"]


def test_compose_notices_a_change_in_its_files(tmp_path, share):
    """It does not compare their content, and would leave the previous one."""
    compose = share / "editions/models-api.yaml"
    compose.write_text(f"{compose.read_text()}\n  a: ${{MODEL_INPUT_COST}}\n")
    before = init(tmp_path, *TRIAL)["CONFIG_HASH"]
    change(tmp_path, "PERSONAL_BUDGET", "7")
    assert init(tmp_path)["CONFIG_HASH"] == before  # it is not in those files
    change(tmp_path, "MODEL_INPUT_PRICE", "7")
    price = init(tmp_path)["CONFIG_HASH"]
    assert price != before
    compose.write_text(f"{compose.read_text()}  b: new\n")
    assert init(tmp_path)["CONFIG_HASH"] != price


def test_the_entry_only_changes_with_its_own_files(tmp_path, share):
    before = init(tmp_path, *TRIAL)
    for text, module, same in (
        ("GET /api/v1/key", "models-api", True),  # credit.py
        ("max_size 25MB", "models-api", False),  # Caddyfile
        ("<title>queve-nano", "models-api", False),  # the start page
        ("redir * /portal", "web-admin", False),  # the routes of the web
    ):
        path = share / f"editions/{module}.yaml"
        path.write_text(path.read_text().replace(text, f"{text} #"))
        after = init(tmp_path)
        assert after["CONFIG_HASH"] != before["CONFIG_HASH"], text
        assert (after["CADDY_HASH"] == before["CADDY_HASH"]) == same, text
        before = after


def test_every_service_with_files_has_their_hash(published):
    found: dict[str, str] = {}
    for path in published.glob("*.yaml"):
        text = path.read_text().partition("\nservices:\n")[2]
        text = re.split(r"\n(?:volumes|configs):\n", text)[0]
        for name, body in re.findall(r"(?m)^  ([\w-]+):\n((?:(?:    .*)?\n)+)", f"{text}\n"):
            found[name] = found.get(name, "") + body
    with_files = {name for name, body in found.items() if "- source:" in body}
    a_hash = re.compile(r"\$\{(CONFIG|CADDY|CHAT)_HASH")
    labelled = {name for name, body in found.items() if a_hash.search(body)}
    # It only reads them the first time.
    assert labelled == with_files - {"keycloak"}


def test_the_ai_services_are_optional(tmp_path):
    values = init(tmp_path, *PRODUCTION)
    assert "ai-services-services" not in values["COMPOSE_FILE"]
    assert "services" not in values["COMPOSE_PROFILES"]
    assert "SERVICES_SECRET" not in values
    for wrong, text in (("", "SERVICES_URL"), ("https://ai.example.org", "name or a port")):
        change(tmp_path, "SERVICES_MEDIA", "yes")
        change(tmp_path, "SERVICES_URL", wrong)
        with pytest.raises(SystemExit, match=text):
            init(tmp_path)
    change(tmp_path, "SERVICES_URL", "https://services.example.org")
    change(tmp_path, "SERVICES_MODELS", "chat=qwen")
    values = init(tmp_path)
    assert values["VOLUMES"] == "services:/data"
    assert "editions/ai-services-services.yaml" in values["COMPOSE_FILE"]
    assert values["SERVICES_CHOSEN"] == "media"
    assert values["SERVICES_EXECUTORS"] == "http://services-media:8000"
    assert values["SERVICES_TOOLS"] == ""
    # Also without their models: the page says that they are not there.
    assert values["SERVICES_OFFERED"] == "image,speech,transcription,music,video"
    assert values["SERVICES_ADDRESS"] == "https://services.example.org"
    assert values["SERVICES_PUBLISHED"] == "127.0.0.1:"  # the port of the platform is enough
    assert values["SERVICES_UPSTREAM"] == "services:8000"
    profiles = values["COMPOSE_PROFILES"].split(",")
    assert {"services-media"} == {name for name in profiles if name.startswith("services")}
    secret = values["SERVICES_SECRET"]

    # With all of them, one that is added later keeps what the others had.
    for name in ("SERVICES_CHAT", "SERVICES_DOCUMENTS", "SERVICES_FILES", "SERVICES_EXAMPLES"):
        change(tmp_path, name, "yes")
    change(tmp_path, "SERVICES_URL", "https://ai.example.org:8444")
    values = init(tmp_path)
    assert values["SERVICES_SECRET"] == secret
    assert values["SERVICES_CHOSEN"].startswith("chat,agentplugins,documents,media,hello")
    assert values["SERVICES_ADDRESS"] == "https://ai.example.org:8445"
    assert values["SERVICES_PUBLISHED"].endswith(":8444")
    assert values["SERVICES_UPSTREAM"] == "services-entry:8080"

    assert values["VOLUMES"].startswith("services:/data,librechat:/app/uploads,")
    for name, wrong, good, text in (
        ("SERVICES_DOCUMENTS", "no", "yes", "SERVICES_DOCUMENTS=yes"),
        ("SERVICES_MODELS", "embedding=bge-m3", "chat=qwen", "need a model to talk"),
    ):
        change(tmp_path, name, wrong)
        with pytest.raises(SystemExit, match=text):
            init(tmp_path)
        change(tmp_path, name, good)

    change(tmp_path, "SERVICES_CONTEXTS", "qwen=32768")  # its services would not start
    with pytest.raises(SystemExit, match="SERVICES_CONTEXTS must be like qwen:32768"):
        init(tmp_path)
    change(tmp_path, "SERVICES_CONTEXTS", "qwen:32768,org/gemma-3:8192")
    change(tmp_path, "SERVICES_MODELS", "chat=qwen,embedding=org/bge-m3")
    init(tmp_path)

    change(tmp_path, "CHAT", "no")
    with pytest.raises(SystemExit, match="CHAT=yes"):
        init(tmp_path)


def test_what_is_generated_can_be_joined_without_a_certificate():
    """With marks and no certificate, the long speeches, the music and the videos fail at the end."""
    services = (ROOT / "editions/ai-services/services/compose.yaml").read_text(encoding="utf-8")
    media = services.split("  services-media:\n")[1].split("\n\n")[0]
    assert 'CONTENT_MARKING_ENABLED: "false"' in media
