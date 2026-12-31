import json
import os
import re
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest

from .conftest import PROJECT, ROOT, chat

ENGINES = ROOT / "editions/models-api/engines"
REQUIRED = {
    "MODEL": "example/model",
    "MODEL_NAME": "example",
    "ENGINE_API_KEY": "engine-key",
    "ENGINE_BIND": "127.0.0.1",
}


def compose(engine: str, options: dict[str, str], *args: str) -> str:
    command = ["docker", "compose", "--project-name", f"{PROJECT}-{engine}", *args]
    return subprocess.run(
        command,
        cwd=ENGINES / engine,
        env={**os.environ, **options},
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def service(engine: str, options: dict[str, str]) -> dict[str, Any]:
    config = json.loads(compose(engine, options, "config", "--format", "json"))
    found: dict[str, Any] = config["services"][engine]
    return found


@pytest.mark.parametrize(
    "engine", ["vllm", "vllm-omni", "sglang", "llama-cpp", "audio-cpp", "sd-cpp"]
)
def test_only_options_change_between_machines(engine: str) -> None:
    options = {"ENGINE_RUNTIME": "other", "ENGINE_GPUS": "2,3", "ENGINE_ARGS": "--one 1 --two"}
    found = service(engine, REQUIRED | options)
    assert found["command"][-3:] == ["--one", "1", "--two"]
    assert found["runtime"] == "other"
    assert found["environment"]["NVIDIA_VISIBLE_DEVICES"] == "2,3"
    assert "@sha256:" in found["image"]
    assert "healthcheck" in found
    assert [port["host_ip"] for port in found["ports"]] == ["127.0.0.1"]


@pytest.mark.parametrize("engine", ["vllm", "vllm-omni", "sglang", "llama-cpp", "sd-cpp"])
@pytest.mark.parametrize("missing", ["ENGINE_API_KEY", "ENGINE_BIND"])
def test_neither_open_nor_without_a_key(engine: str, missing: str) -> None:
    with pytest.raises(subprocess.CalledProcessError) as error:
        service(engine, REQUIRED | {missing: ""})
    assert missing in error.value.stderr


@pytest.fixture
def llama_cpp(admin: httpx2.Client) -> Iterator[str]:
    """The recipe, on the private network of the tests, as if it was another machine."""
    assert admin.get("/health/liveliness").status_code == 200  # the network exists
    network = "{{(index .IPAM.Config 0).Gateway}}"
    command = ["docker", "network", "inspect", f"{PROJECT}_default", "--format", network]
    address = subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()
    options = {
        "MODEL": "unsloth/SmolLM2-135M-Instruct-GGUF:Q4_K_M",
        "MODEL_NAME": "engine-test",
        "ENGINE_API_KEY": "engine-key",
        "ENGINE_BIND": address,
        "ENGINE_PORT": "0",
    }
    try:
        compose("llama-cpp", options, "up", "--detach", "--wait", "--wait-timeout", "180")
        yield compose("llama-cpp", options, "port", "llama-cpp", "8080").strip()
    finally:
        compose("llama-cpp", options, "down", "--volumes")


def test_llama_cpp_behind_the_gateway(
    admin: httpx2.Client, public: httpx2.Client, llama_cpp: str
) -> None:
    name = f"engine-{uuid.uuid4().hex[:8]}"
    parameters = {
        "model": "openai/engine-test",
        "api_base": f"http://{llama_cpp}/v1",
        "api_key": "engine-key",
        "input_cost_per_token": 0.01,
        "output_cost_per_token": 0.01,
    }
    model = {"model_name": name, "litellm_params": parameters, "model_info": {}}
    identifier = admin.post("/model/new", json=model).raise_for_status().json()["model_id"]
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    answer = chat(public, key, "Hello", model=name)
    admin.post("/model/delete", json={"id": identifier})
    assert answer.status_code == 200, answer.text
    assert answer.json()["usage"]["completion_tokens"] > 0
    assert float(answer.headers["x-litellm-response-cost"]) > 0


def test_every_recipe_is_in_the_guides() -> None:
    guide = (ROOT / "docs/product/administrators/engines.md").read_text(encoding="utf-8")
    development = (ROOT / "docs/development/environment.md").read_text(encoding="utf-8")
    for recipe in ENGINES.glob("*/compose.yaml"):
        assert f"`{recipe.parent.name}`" in guide
        assert Path("engines", recipe.parent.name, "compose.yaml").as_posix() in development


def test_the_guide_has_the_options_of_each_recipe() -> None:
    guide = (ROOT / "docs/product/administrators/engines.md").read_text(encoding="utf-8")
    for recipe in ENGINES.glob("*/compose.yaml"):
        (row,) = re.findall(rf"(?m)^\| `{recipe.parent.name}` \| (`--.*) \|$", guide)
        given = set(re.findall(r"(?m)^ +(--[a-z-]+)", recipe.read_text(encoding="utf-8")))
        # A person can change this one.
        assert given - {"--parallel"} <= set(re.findall(r"`(--[a-z-]+)`", row))
