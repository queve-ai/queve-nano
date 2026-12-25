import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from nano.managed import compose_file, public_key, quote

ROOT = Path(__file__).parents[2]
IMAGE = "tunnel:1"


def test_the_agent_knows_the_key_of_the_platform() -> None:
    assert public_key("a" * 32) == public_key("a" * 32) != public_key("b" * 32)
    # The start of any X25519 key.
    assert public_key("a" * 32).startswith("MCowBQYDK2VuAyEA")


@pytest.mark.parametrize("gpu", [True, False])
@pytest.mark.parametrize("engine", ["vllm", "sglang", "llama-cpp"])
def test_the_recipe_with_the_tunnel(engine: str, gpu: bool, tmp_path: Path) -> None:
    recipe = (ROOT / "engines" / engine / "compose.yaml").read_text(encoding="utf-8")
    arguments = """--limit '{"image":0}' --path $HOME\\x"""
    variables = {
        "MODEL": "a/b", "MODEL_NAME": "b", "ENGINE_API_KEY": "key", "ENGINE_BIND": "127.0.0.1",
        "NODE_PASSWORD": "lab:secret", "ENGINE_ARGS": arguments, "ENGINE_IMAGE": "", "HF_TOKEN": "",
    }  # fmt: skip
    (tmp_path / "compose.yaml").write_text(compose_file(recipe, IMAGE, ["client", "a b"], gpu=gpu))
    env = "".join(f"{name}={quote(value)}\n" for name, value in variables.items())
    (tmp_path / ".env").write_text(env)
    command = ["docker", "compose", "config", "--format", "json"]
    done = subprocess.run(command, cwd=tmp_path, check=True, capture_output=True, text=True)
    services: dict[str, Any] = json.loads(done.stdout)["services"]
    assert set(services) == {"tunnel", engine}
    assert services["tunnel"]["command"] == ["client", "a b"]
    assert services["tunnel"]["environment"]["AUTH"] == "lab:secret"
    # The filter of the node does not allow either of them.
    assert all("ports" not in service for service in services.values())
    assert all("network_mode" not in service for service in services.values())
    # The Docker of the node may not have the runtime of NVIDIA in its configuration.
    assert all("runtime" not in service for service in services.values())
    assert [gpu["driver"] for gpu in services[engine].get("gpus", [])] == ["nvidia"] * gpu
    words = services[engine]["command"]
    assert words[words.index("--limit") + 1] == '{"image":0}'
    assert re.search(r"@sha256:", services[engine]["image"])


def test_only_one_line() -> None:
    with pytest.raises(ValueError, match="several lines"):
        quote("a\nPRIVILEGED=yes")
