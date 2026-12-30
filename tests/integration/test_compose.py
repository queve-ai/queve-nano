import json
import re
import subprocess
from pathlib import Path

import httpx2
import pytest

from .conftest import Stack


def test_health_through_caddy(public: httpx2.Client) -> None:
    assert public.get("/healthz").status_code == 200


def test_only_the_api_without_tls(stack: Stack) -> None:
    with httpx2.Client(base_url=stack.url("caddy", 80), timeout=30) as client:
        assert client.get("/api/openai/v1/models").status_code == 401
        assert client.get("/").status_code == 404
        assert client.get("/start").status_code == 404
        assert client.get("/auth/realms/nano").status_code == 404


def test_ports_are_only_published_on_loopback(configured: Stack) -> None:
    services = configured.config()["services"]
    ports = [port for service in services.values() for port in service.get("ports", [])]
    assert ports
    assert {port.get("host_ip") for port in ports} == {"127.0.0.1"}


def test_the_page_of_the_nodes_does_not_need_ipv6(configured: Stack) -> None:
    """By default it listens on [::], and does not start if the machine has IPv6 disabled."""
    komodo = configured.config()["services"]["komodo"]
    assert komodo["environment"]["KOMODO_BIND_IP"] == "0.0.0.0"


def test_third_party_images_are_pinned_by_digest(configured: Stack) -> None:
    services = configured.config()["services"]
    images = [service["image"] for service in services.values() if "build" not in service]
    assert images
    assert [image for image in images if "@sha256:" not in image] == []


def test_no_container_has_more_privileges_than_it_needs(configured: Stack) -> None:
    services = configured.config()["services"]
    del services["fake-engine"]  # only of the tests
    extra = {name: service.get("cap_add", []) for name, service in services.items()}
    # Port 443, and the private key of the organization, that can belong to anybody.
    assert set(extra.pop("caddy")) == {"DAC_OVERRIDE", "NET_BIND_SERVICE"}
    assert extra.pop("certificate") == ["CHOWN"]
    assert not any(extra.values()), extra
    for name, service in services.items():
        assert service.get("cap_drop") == ["ALL"], name
        assert service.get("security_opt") == ["no-new-privileges:true"], name
        assert not service.get("privileged"), name


def test_no_volume_without_a_name(stack: Stack) -> None:
    """An image can ask for one. Nobody deletes it when the edition changes."""
    containers = stack.compose("ps", "--all", "--quiet").split()
    command = ["docker", "inspect", "--format", "{{json .Mounts}}", *containers]
    found = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    mounts = [mount for line in found.splitlines() for mount in json.loads(line)]
    volumes = {mount["Destination"]: mount["Name"] for mount in mounts if mount.get("Name")}
    assert volumes
    assert not {place for place, name in volumes.items() if re.fullmatch("[0-9a-f]{64}", name)}


def test_no_database_without_an_open_source_licence(configured: Stack) -> None:
    images = [service.get("image", "") for service in configured.config()["services"].values()]
    assert any("ferretdb" in image for image in images)
    assert not any(image.split(":")[0].split("/")[-1].startswith("mongo") for image in images)


def test_the_gateway_does_not_load_what_is_not_open_source(stack: Stack) -> None:
    """Its image has a package with a commercial licence, which it loads when it finds it."""
    program = (
        "import importlib\n"
        "for name in ('litellm_enterprise', 'litellm.enterprise.enterprise_hooks'):\n"
        "    try:\n"
        "        importlib.import_module(name)\n"
        "    except ImportError as error:\n"
        "        assert 'open source' in str(error), error\n"
        "    else:\n"
        "        raise SystemExit(name)\n"
    )
    stack.compose("exec", "-T", "litellm", "python3", "-c", program)


def test_does_not_start_without_secrets(tmp_path: Path) -> None:
    empty = tmp_path / ".env"
    empty.touch()
    with pytest.raises(subprocess.CalledProcessError) as failure:
        Stack(empty).compose("config", "--quiet")
    assert "nano init" in failure.value.stderr


def test_model_with_a_wrong_checksum_is_discarded(stack: Stack) -> None:
    script = "sh /config/download-model.sh; echo exit=$?; ls /tmp"
    variables = ["-e", "MODEL_URL=file:///etc/hostname", "-e", "MODEL_PATH=/tmp/model.gguf"]
    run = ["run", "--rm", "--no-deps", "--entrypoint", "sh", *variables, "llama-cpp-model"]
    output = stack.compose(*run, "-c", script)
    assert "exit=1" in output
    assert "model.gguf" not in output
