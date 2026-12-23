import subprocess
from pathlib import Path

import httpx2
import pytest

from .conftest import Stack


def test_health_through_caddy(public: httpx2.Client) -> None:
    assert public.get("/healthz").json()["status"] == "ok"


def test_ports_are_only_published_on_loopback(configured: Stack) -> None:
    services = configured.config()["services"]
    ports = [port for service in services.values() for port in service.get("ports", [])]
    assert ports
    assert {port.get("host_ip") for port in ports} == {"127.0.0.1"}


def test_third_party_images_are_pinned_by_digest(configured: Stack) -> None:
    services = configured.config()["services"]
    images = [service["image"] for service in services.values() if "build" not in service]
    assert images
    assert [image for image in images if "@sha256:" not in image] == []


def test_does_not_start_without_secrets(tmp_path: Path) -> None:
    empty = tmp_path / ".env"
    empty.touch()
    with pytest.raises(subprocess.CalledProcessError) as failure:
        Stack(empty).compose("config", "--quiet")
    assert "scripts/init_env.py" in failure.value.stderr


def test_model_with_a_wrong_checksum_is_discarded(stack: Stack) -> None:
    script = "sh /config/download-model.sh; echo exit=$?; ls /tmp"
    variables = ["-e", "MODEL_URL=file:///etc/hostname", "-e", "MODEL_PATH=/tmp/model.gguf"]
    run = ["run", "--rm", "--no-deps", "--entrypoint", "sh", *variables, "llama-cpp-model"]
    output = stack.compose(*run, "-c", script)
    assert "exit=1" in output
    assert "model.gguf" not in output
