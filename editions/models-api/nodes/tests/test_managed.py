import argparse
import asyncio
import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import httpx2
import pytest
from nano_nodes import managed, nodes
from nano_nodes.managed import (
    ENGINES,
    FETCHERS,
    LABEL,
    UPDATE,
    agent,
    command,
    compose_file,
    fetching,
    old,
    own_label,
    public_key,
    quote,
    restarts,
    stack,
)
from nano_nodes.nodes import add_arguments
from nano_nodes.settings import Settings

ROOT = Path(__file__).parents[4]
IMAGE = "tunnel:1"


def test_with_hours_docker_does_not_start_it() -> None:
    file = "    restart: unless-stopped\n    image: a\n    restart: unless-stopped\n"
    closed = restarts(file, "sun 0-24")
    assert closed == '    restart: "no"\n    image: a\n    restart: "no"\n'
    assert restarts(closed, "") == file


@pytest.mark.parametrize(
    "own", [{}, {"CUDA_CACHE_MAXSIZE": "1", "CUDA_CACHE_PATH": "/root/.cache/cuda"}]
)
def test_llama_cpp_keeps_what_it_compiles(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, own: dict[str, str]
) -> None:
    """The variables of the administrator win, and are not there twice."""
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "password": "p", "engine_key": "k", "machine": "m", "hours": ""}
    choice = {
        "engine": "llama-cpp", "model": "a/b:Q4", "name": "a", "args": "", "image": "", "gpu": True,
        "gpus": "", "weights": "", "hf_token": "", "env": own,
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    service = read(config["file_contents"], tmp_path)["services"]["llama-cpp"]
    assert service["environment"]["CUDA_CACHE_PATH"] == "/root/.cache/cuda"
    size = service["environment"]["CUDA_CACHE_MAXSIZE"]
    assert size == own.get("CUDA_CACHE_MAXSIZE", "4294967296")
    assert any(volume["target"] == "/root/.cache" for volume in service["volumes"])


CHOICE: dict[str, Any] = {
    "engine": "vllm", "model": "lab/Big", "name": "a", "args": "", "image": "", "gpu": True,
    "gpus": "", "weights": "", "hf_token": "", "env": {}, "files": [],
}  # fmt: skip


@pytest.mark.parametrize(
    ("change", "place", "says"),
    [
        ({"args": "--jinja --revision abc"}, "/root/.cache/huggingface", "snapshot_download"),
        ({"engine": "llama-cpp"}, "/root/.cache", "/app/llama download"),
        ({"engine": "llama-cpp", "files": ["https://a|/b|-"]}, "/root/.cache", "curl"),
    ],
)
def test_it_downloads_the_model_before(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: dict[str, Any], place: str, says: str,
) -> None:  # fmt: skip
    """In the volume where the engine looks for it, and with the same image."""
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    file = fetching("lab", CHOICE | change | {"hf_token": "a$b"})
    (tmp_path / ".env").write_text("")
    found = read(file, tmp_path)
    service = found["services"]["download"]
    assert "@sha256:" in service["image"]
    script = service["entrypoint"][2].replace("$$", "$")
    assert says in script
    subprocess.run(["bash", "-n", "-c", script], check=True)  # noqa: S607
    assert [volume["target"] for volume in service["volumes"]] == [place]
    assert found["volumes"]["models"]["name"] == "queve-nano-lab_models"
    assert service["environment"]["HF_TOKEN"].replace("$$", "$") == "a$b"
    assert service["environment"]["REVISION"] == ("abc" if "args" in change else "")
    assert service["cap_drop"] == ["ALL"]


@pytest.mark.parametrize(
    "change", [{"weights": "lent"}, {"engine": "sd-cpp"}, {"model": "/root/.cache/huggingface/a"}]
)
def test_there_is_nothing_to_download(change: dict[str, Any]) -> None:
    assert not fetching("lab", CHOICE | change)


@pytest.mark.parametrize(
    ("engine", "says"), [("audio-cpp", "./audiocpp_server --model"), ("sd-cpp", "/sd-cli -M dgl")]
)
def test_the_files_of_a_recipe_of_audio_and_images(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, engine: str, says: str
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "password": "p", "engine_key": "k", "machine": "m", "hours": ""}
    files = [f"https://example.org/a|/models/a|{'a' * 64}"]
    choice = CHOICE | {"engine": engine, "model": "/models/a", "files": files, "args": "--x 1"}
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    service = read(config["file_contents"], tmp_path)["services"][engine]
    assert service["environment"]["FILES"].split() == files
    script = service["entrypoint"][2].replace("$$", "$")
    assert says in script
    # Not the one that looks for a package by its name.
    assert "model_manager" not in script
    assert "flux2-klein-4b" not in script
    subprocess.run(["bash", "-n", "-c", script], check=True)  # noqa: S607
    assert service["command"][-2:] == ["--x", "1"]


def test_the_files_of_a_recipe(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "password": "p", "engine_key": "k", "machine": "m", "hours": ""}
    files = ["https://example.org/a.gguf|/models/a.gguf|-", "https://example.org/b|/models/b|-"]
    choice = {
        "engine": "llama-cpp", "model": "/models/a.gguf", "name": "a", "args": "--jinja",
        "image": "a", "gpu": True, "gpus": "", "weights": "", "hf_token": "", "env": {},
        "files": files,
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    service = read(config["file_contents"], tmp_path)["services"]["llama-cpp"]
    assert service["environment"]["FILES"].split() == files
    assert service["entrypoint"][:2] == ["bash", "-ec"]
    assert service["command"][:2] == ["--model", "/models/a.gguf"]
    # Only what the recipe says: with more at the same time, each conversation is shorter.
    assert "--parallel" not in service["command"]


@pytest.mark.parametrize(
    ("kind", "task"), [("transcription", "asr"), ("speech", "tts"), ("music", "gen"), ("", "gen")]
)
def test_audio_cpp_knows_its_task(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, kind: str, task: str
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "password": "p", "engine_key": "k", "machine": "m", "hours": ""}
    choice = {
        "engine": "audio-cpp", "model": "a", "name": "a", "args": "", "image": "", "gpu": True,
        "gpus": "", "weights": "", "hf_token": "", "env": {}, "type": kind,
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    service = read(config["file_contents"], tmp_path)["services"]["audio-cpp"]
    assert service["command"][service["command"].index("--task") + 1] == task
    # What it compiles is in the volume of the models.
    kept = service["volumes"][0]["target"]
    assert service["environment"]["CUDA_CACHE_PATH"].startswith(f"{kept}/")


def test_engines_that_take_turns_in_a_node(tmp_path: Path) -> None:
    """The one of audio.cpp has another user, and cannot write in the volume of the others."""
    volumes = {}
    for engine in ENGINES:
        recipe = (ROOT / "editions/models-api/engines" / engine / "compose.yaml").read_text("utf-8")
        file = compose_file(recipe, IMAGE, ["client"], gpu=True)
        (tmp_path / ".env").write_text("MODEL=a\nMODEL_NAME=a\nENGINE_API_KEY=k\nNODE_PASSWORD=p\n")
        config = read(file, tmp_path)
        volumes[engine] = config["services"][engine]["volumes"][0]["source"]
        # Without the network of outside, a change of engine goes on if it has the images.
        assert {service["pull_policy"] for service in config["services"].values()} == {"missing"}
    others = {volume for engine, volume in volumes.items() if engine != "audio-cpp"}
    assert volumes["audio-cpp"] not in others


def test_the_filter_waits_for_a_large_image() -> None:
    """Creating the container of an engine of 18 GB took more than its 30 seconds."""
    policy = (ROOT / "editions/models-api/nodes/sockguard/managed-node.yaml").read_text("utf-8")
    for name in ("response_header_timeout", "request_timeout"):
        assert re.search(rf"^  {name}: 30m$", policy, re.MULTILINE), name


def test_the_agent_knows_the_key_of_the_platform() -> None:
    assert public_key("a" * 32) == public_key("a" * 32) != public_key("b" * 32)
    # The start of any X25519 key.
    assert public_key("a" * 32).startswith("MCowBQYDK2VuAyEA")


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api/nodes"))
    for name in (
        "DATABASE_URL",
        "LITELLM_MASTER_KEY",
        "NANO_CLIENT_SECRET",
        "BASE_URL",
        "BASE_URL",
        "NANO_ENCRYPTION_KEY",
        "NANO_BATCH_TOKEN",
        "NANO_SERVICE_TOKEN",
    ):
        monkeypatch.setenv(name, "x")
    return Settings(
        komodo_key="a" * 32, agent_image="agent:2.4.0@sha256:0", guard_image="guard:1",
        tunnel_image=IMAGE,
        nodes_url="https://ai.example.org",
    )  # fmt: skip


def read(file: str, folder: Path) -> dict[str, Any]:
    (folder / "compose.yaml").write_text(file)
    done = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],  # noqa: S607
        cwd=folder, check=True, capture_output=True, text=True,
    )  # fmt: skip
    config: dict[str, Any] = json.loads(done.stdout)
    return config


def test_only_the_filter_reaches_docker(settings: Settings, tmp_path: Path) -> None:
    text = command(settings, "lab", "queve-nano-1", {"key": "invited"})
    config = read(text[text.index("services:") : text.rindex("END")], tmp_path)
    guard, agent = config["services"]["guard"], config["services"]["agent"]
    assert "/var/run/docker.sock" in str(guard["volumes"])
    assert "docker.sock" not in str(agent["volumes"])
    assert agent["environment"]["PERIPHERY_ONBOARDING_KEY"] == "invited"
    # They come back after a restart of the machine.
    assert guard["restart"] == agent["restart"] == "unless-stopped"
    assert guard["logging"] == agent["logging"] == {"driver": "local"}
    # The platform can replace the agent, and not the filter.
    assert "labels" in agent
    assert "labels" not in guard
    assert "cap_add" not in guard
    assert "cap_add" not in agent


def test_the_update_does_not_have_the_invitation(settings: Settings, tmp_path: Path) -> None:
    assert "ONBOARDING" not in agent(settings, "lab", "queve-nano-1")
    file = json.dumps(agent(settings, "lab", "queve-nano-1").replace("$", "$$"))
    config = read(UPDATE.format(image="agent:1", project="p", file=file), tmp_path)
    assert config["services"]["update"]["environment"]["FILE"] == agent(
        settings, "lab", "queve-nano-1"
    )


@pytest.mark.parametrize(
    ("state", "version", "expected"),
    [("Ok", "2.4.0", False), ("Ok", "2.3.4", True), ("NotOk", "2.3.4", False)],
)
def test_old_agents(settings: Settings, state: str, version: str, expected: bool) -> None:
    assert old(settings, {"info": {"state": state, "version": version}}) is expected


@pytest.mark.parametrize("gpu", [True, False])
@pytest.mark.parametrize(
    "engine", ["vllm", "vllm-omni", "sglang", "llama-cpp", "audio-cpp", "sd-cpp"]
)
def test_the_recipe_with_the_tunnel(engine: str, gpu: bool, tmp_path: Path) -> None:
    recipe = (ROOT / "editions/models-api/engines" / engine / "compose.yaml").read_text(
        encoding="utf-8"
    )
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
    # Without it, the logs grow until they fill the disk.
    assert all(service["logging"] == {"driver": "local"} for service in services.values())
    # The filter of the node does not allow either of them.
    assert all("ports" not in service for service in services.values())
    assert all("network_mode" not in service for service in services.values())
    # The Docker of the node may not have the runtime of NVIDIA in its configuration.
    assert all("runtime" not in service for service in services.values())
    assert [gpu["driver"] for gpu in services[engine].get("gpus", [])] == ["nvidia"] * gpu
    words = services[engine]["command"]
    # An image made from the one of vLLM can start in another way.
    if engine == "vllm":
        assert services[engine]["entrypoint"] == ["vllm", "serve"]
    assert words[words.index("--limit") + 1] == '{"image":0}'
    assert re.search(r"@sha256:", services[engine]["image"])


@pytest.mark.parametrize(("chosen", "expected"), [("", {"count": -1}), ("2,5", ["2", "5"])])
def test_the_gpus_of_each_node(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, chosen: str, expected: Any
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "machine": "lab", "password": "p", "engine_key": "k", "hours": ""}
    choice = {
        "engine": "vllm", "model": "a/b", "name": "b", "args": "", "image": "", "gpu": True,
        "gpus": chosen, "weights": "", "hf_token": "", "env": {},
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    engine = read(config["file_contents"], tmp_path)["services"]["vllm"]
    (gpu,) = engine["gpus"]
    assert gpu["driver"] == "nvidia"
    assert (gpu.get("device_ids") or {"count": gpu["count"]}) == expected
    # The recipe says it too, and both have to agree.
    assert engine["environment"]["NVIDIA_VISIBLE_DEVICES"] == (chosen or "all")


@pytest.mark.parametrize("engine", ["vllm", "vllm-omni", "sglang", "llama-cpp"])
def test_the_weights_of_the_machine(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, engine: str
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "machine": "lab", "password": "p", "engine_key": "k", "hours": ""}
    choice = {
        "engine": engine, "model": "a/b", "name": "b", "args": "", "image": "", "gpu": True,
        "gpus": "", "weights": "owner-models", "hf_token": "", "env": {},
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    found = read(config["file_contents"], tmp_path)
    assert found["volumes"]["weights"] == {"external": True, "name": "owner-models"}
    service = found["services"][engine]
    (mount,) = [item for item in service["volumes"] if item["source"] == "weights"]
    assert mount["target"] == "/root/.cache/huggingface/hub"
    assert mount["read_only"]
    # They are all there: it does not ask anybody.
    names = ("LLAMA_ARG_OFFLINE", "HF_HUB_OFFLINE")
    assert service["environment"][names[engine != "llama-cpp"]] == "1"


@pytest.mark.parametrize("engine", ["vllm", "vllm-omni", "sglang", "llama-cpp"])
@pytest.mark.parametrize("model", ["a/b", "/root/.cache/huggingface/hub/b.gguf"])
def test_a_model_can_be_a_file_of_the_machine(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, engine: str, model: str
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "machine": "lab", "password": "p", "engine_key": "k", "hours": ""}
    choice = {
        "engine": engine, "model": model, "name": "b", "args": "", "image": "", "gpu": True,
        "gpus": "", "weights": "", "hf_token": "", "env": {},
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    command = read(config["file_contents"], tmp_path)["services"][engine]["command"]
    downloaded = engine == "llama-cpp" and model == "a/b"
    assert command[command.index(model) - 1].startswith("--hf-repo" if downloaded else "--model")


def test_the_variables_of_an_engine(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("nano_nodes.managed.SHARE", str(ROOT / "editions/models-api"))
    node = {"name": "lab", "machine": "lab", "password": "p", "engine_key": "k", "hours": ""}
    variables = {"SOME_MODE": "1", "WITH_SIGNS": """a "b" 'c' $HOME ${X} \\ # d: e"""}
    choice = {
        "engine": "vllm", "model": "a/b", "name": "b", "args": "", "image": "", "gpu": True,
        "gpus": "", "weights": "", "hf_token": "", "env": variables,
    }  # fmt: skip
    config = stack(settings, node, choice, ["client"])
    (tmp_path / ".env").write_text(config["environment"])
    service = read(config["file_contents"], tmp_path)["services"]["vllm"]
    # Compose writes each $ twice in this file.
    found = {name: value.replace("$$", "$") for name, value in service["environment"].items()}
    assert variables.items() <= found.items()
    assert service["environment"]["VLLM_API_KEY"] == "k"


def test_only_one_line() -> None:
    with pytest.raises(ValueError, match="several lines"):
        quote("a\nPRIVILEGED=yes")


@pytest.mark.parametrize("page", ["language-models", "one-task-models", "images-and-audio"])
def test_the_commands_of_the_guide(page: str) -> None:
    """Whoever copies them does not have to correct anything."""
    guide = (ROOT / f"docs/product/administrators/{page}.md").read_text(encoding="utf-8")
    commands = re.findall(r"(?m)^ *\./queve-nano node (engine .*)", guide.replace("\\\n", ""))
    assert len(commands) > 3
    parser = argparse.ArgumentParser()
    add_arguments(parser)
    for text in commands:
        choice = parser.parse_args(shlex.split(text))
        for option in shlex.split(choice.args):
            if option.startswith("{"):
                json.loads(option)


def test_each_platform_has_its_label(settings: Settings) -> None:
    label = own_label(settings)
    assert re.fullmatch(r"queve-nano-[0-9a-f]{8}", label)
    text = command(settings, "lab", label, {"key": "invited"})
    assert f"owner: {label}," in text  # what the filter lets pass
    assert f"com.sockguard.owner: {label} " in text
    assert "owner: queve-nano," not in text
    # Whoever joined before still has the filter of then, and only its owner can change it.
    assert "com.sockguard.owner: queve-nano }" in agent(settings, "lab", LABEL)


def test_the_reason_of_a_download_is_one_line(tmp_path: Path) -> None:
    """The library writes several, with empty ones."""
    error = "OSError('401 Client Error\\n\\nRepository Not Found')"
    library = f"def snapshot_download(*a, **b): raise {error}"
    (tmp_path / "huggingface_hub.py").write_text(library)
    script, _ = FETCHERS["vllm"]
    done = subprocess.run(
        ["bash", "-ec", script],  # noqa: S607
        env={**os.environ, "PYTHONPATH": str(tmp_path), "MODEL": "a/b", "REVISION": ""},
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 1
    assert done.stderr == "OSError: 401 Client Error Repository Not Found\n"


def test_ctrl_c_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def execute(*_: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(nodes, "execute", execute)
    monkeypatch.setattr(nodes, "Settings", lambda: None)
    with pytest.raises(SystemExit) as error:
        nodes.run(argparse.Namespace())
    assert error.value.code == 130
    assert capsys.readouterr().err.startswith("Cancelled.")


@pytest.mark.parametrize(
    ("log", "said"),
    [
        ('<span style="color: red">ERROR</span>: Resource is busy', "Wait a moment"),
        ('<span style="color: red">ERROR</span>: no space left', "do it:\nERROR: no space left"),
    ],
)
def test_what_komodo_says_is_for_a_terminal(log: str, said: str) -> None:
    logs = [{"success": False, "stderr": log, "stdout": ""}]
    update = {"status": "Complete", "success": False, "logs": logs}
    answers = httpx2.MockTransport(lambda _: httpx2.Response(200, json=update))

    async def deploy() -> None:
        async with httpx2.AsyncClient(transport=answers, base_url="http://komodo") as client:
            await managed.Komodo(client).execute("DeployStack", "one")

    with pytest.raises(ValueError, match=re.escape(said)) as error:
        asyncio.run(deploy())
    assert "span" not in str(error.value)
