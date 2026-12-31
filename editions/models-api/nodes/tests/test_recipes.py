import asyncio
import copy
import json
import shlex
from typing import Any

import httpx2
import pytest
from nano_nodes import recipes
from nano_nodes.recipes import Gpu, differences, read, read_gpus

DIGEST = "sha256:" + "a" * 64
REVISION = "b" * 40
LLAMA: dict[str, Any] = {
    "format": "queve-recipe/1",
    "id": "a-gpu/a-model/a-recipe",
    "report": {"publisher": {"name": "Example lab", "url": "https://example.org"}},
    "model": {"name": "Big Model 35B", "kind": "llm", "can": ["tools", "something new"]},
    "gpu": {"name": "NVIDIA RTX 1", "memory_gb": 24, "count": 1, "compute_capability": "12.0"},
    "engine": {
        "name": "llama.cpp", "version": "b1", "image": "ghcr.io/ggml-org/llama.cpp:server",
        "digest": DIGEST, "platform": "linux/amd64",
    },
    "weights": [
        {"role": "model", "repository": "lab/Big-GGUF", "revision": REVISION, "file": "big.gguf"}
    ],
    "options": ["--jinja", "--parallel", "4", "--port", "99", "--ctx-size", "4096"],
    "environment": {"LLAMA_API_KEY": "known", "LLAMA_X": "1"},
    "a field of the future": True,
}  # fmt: skip
SPECULATIVE = """{"method":"mtp","tokens":4}"""
VLLM: dict[str, Any] = {
    **LLAMA,
    "engine": {**LLAMA["engine"], "name": "1cat-vllm", "image": "example/vllm:1"},
    "gpu": {**LLAMA["gpu"], "count": 2},
    "options": [
        "--trust-remote-code",
        "--speculative-config",
        SPECULATIVE,
        "--api-key",
        "known",
        "--scheduling-policy",
        "priority",
    ],
}


def changed(recipe: dict[str, Any], path: str, value: Any) -> str:
    recipe = copy.deepcopy(recipe)
    *way, last = path.split(".")
    place: Any = recipe
    for step in way:
        place = place[int(step) if step.isdigit() else step]
    place[last] = value
    return json.dumps(recipe)


def test_llama_cpp() -> None:
    found = read(json.dumps(LLAMA))
    assert (found.engine, found.type, found.name) == ("llama-cpp", "chat", "big-model-35b")
    assert found.image == f"ghcr.io/ggml-org/llama.cpp:server@{DIGEST}"
    # Always the same file, whatever is published later in that repository.
    place = f"/root/.cache/recipes/lab/Big-GGUF/{REVISION}"
    address = f"https://huggingface.co/lab/Big-GGUF/resolve/{REVISION}"
    assert found.model == f"{place}/big.gguf"
    assert found.files == [f"{address}/big.gguf|{place}/big.gguf|-"]
    # Without what the platform chooses.
    assert found.arguments == "--jinja --parallel 4 --ctx-size 4096"
    assert found.environment == {"LLAMA_X": "1"}
    assert found.can == {"supports_function_calling": True}
    assert not found.runs_code
    assert "Example lab" in recipes.describe(found)


def test_several_files() -> None:
    whole = LLAMA["weights"][0]
    recipe = {
        **LLAMA,
        "options": ["--mmproj", "see.gguf", "--spec-draft-model=small.gguf", "--jinja"],
    }
    recipe["weights"] = [
        {**whole, "file": "q4/big-00001-of-00003.gguf", "sha256": "c" * 64},
        {**whole, "role": "projector", "file": "see.gguf", "sha256": "d" * 64},
        {**whole, "role": "draft", "repository": "lab/Small", "file": "MTP/small.gguf"},
    ]
    found = read(json.dumps(recipe))
    place = f"/root/.cache/recipes/lab/Big-GGUF/{REVISION}"
    draft = f"/root/.cache/recipes/lab/Small/{REVISION}/MTP/small.gguf"
    assert found.model == f"{place}/q4/big-00001-of-00003.gguf"
    assert found.options == [
        "--jinja", "--mmproj", f"{place}/see.gguf", "--spec-draft-model", draft,
    ]  # fmt: skip
    files = [file.split("|") for file in found.files]
    assert [path.rpartition("/")[2] for _, path, _ in files] == [
        "big-00001-of-00003.gguf", "big-00002-of-00003.gguf", "big-00003-of-00003.gguf",
        "see.gguf", "small.gguf",
    ]  # fmt: skip
    # A model in several files only has one sum in the recipe.
    assert [known for _, _, known in files] == ["-", "-", "-", "d" * 64, "-"]


def test_vllm() -> None:
    found = read(json.dumps(VLLM))
    assert (found.engine, found.model, found.gpus) == ("vllm", "lab/Big-GGUF", 2)
    assert found.runs_code
    assert shlex.split(found.arguments) == [
        "--trust-remote-code", "--speculative-config", SPECULATIVE, "--revision", REVISION,
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("path", "value", "said"),
    [
        ("format", "queve-recipe/2", "this version reads"),
        ("engine.name", "mine", "cannot be started"),
        ("engine.digest", "latest", "the digest"),
        ("engine.image", "a b", "the image"),
        ("weights.0.repository", "../secret", "the repository"),
        ("weights.0.revision", "main", "the revision"),
        ("weights.0.file", "../../etc/passwd", "a file"),
        ("weights", [*LLAMA["weights"], {**LLAMA["weights"][0], "role": "vae"}], "needs vae"),
        ("weights", [], "one model"),
        ("options", ["--a\n--b"], "its options"),
        ("environment", {"A\nB": "1"}, "its environment"),
        ("model", None, "not a recipe"),
    ],
)
def test_what_is_not_accepted(path: str, value: Any, said: str) -> None:
    with pytest.raises(ValueError, match=said):
        read(changed(LLAMA, path, value))


def test_nobody_writes_in_the_terminal() -> None:
    found = read(changed(LLAMA, "model.name", "a\x1b[2Jb"))
    assert "\x1b" not in recipes.describe(found)


def test_the_gpu_of_the_machine() -> None:
    same = read_gpus("RTX 1, 24576, 12.0\n")
    assert same == [Gpu("RTX 1", 24, "12.0")]
    # As four real machines answer. The GB10 has the memory of its machine.
    machine = "MemTotal:       127506432 kB\n"
    assert read_gpus(f"NVIDIA GB10, [N/A], 12.1\n{machine}") == [Gpu("NVIDIA GB10", 122, "12.1")]
    assert read_gpus(f"NVIDIA H100 NVL, 95830, 9.0\n{machine}") == [
        Gpu("NVIDIA H100 NVL", 94, "9.0")
    ]
    assert len(read_gpus("Tesla V100S-PCIE-32GB, 32768, 7.0\n" * 8 + machine)) == 8
    found = read(json.dumps(LLAMA))
    assert differences(found, same) == []
    (unknown,) = differences(found, read_gpus("nvidia-smi: not found"))
    assert "not known" in unknown
    near = differences(found, [Gpu("RTX 2", 24, "12.0")])
    assert len(near) == 1  # almost the same one
    other = " ".join(differences(found, [Gpu("Tesla V100", 16, "7.0")]))
    assert "another generation: 12.0 and 7.0" in other
    assert "less memory" in other
    (few,) = differences(read(json.dumps(VLLM)), same)
    assert "needs 2 GPUs" in few


def test_fetch() -> None:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/large":
            return httpx2.Response(200, content=b"a" * (recipes.LARGEST + 1))
        status = {"/good": 200, "/moved": 302}.get(request.url.path, 404)
        return httpx2.Response(status, text="{}", headers={"Location": "http://192.0.2.1/"})

    def fetch(path: str) -> str:
        transport = httpx2.MockTransport(answer)
        return asyncio.run(recipes.fetch(f"https://example.org{path}", transport))

    assert fetch("/good") == "{}"
    for path, said in (("/large", "too large"), ("/moved", "302"), ("/nothing", "404")):
        with pytest.raises(ValueError, match=said):
            fetch(path)
    for wrong in ("http://example.org/a", "https://a@example.org/", "file:///etc/passwd", "a"):
        with pytest.raises(ValueError, match=r".*"):
            recipes.address(wrong)


EDITIONS = {"format": "queve-editions/1", "editions": [{"version": "2.0"}, {"version": "1.0"}]}
OFFER = {"file": "recipes/a/b/c.json", "gpu": "one", "gpus": 1, "model": "Big", "kind": "llm",
         "engine": "llama.cpp"}  # fmt: skip
LIST = {
    "format": "queve-recipes/1",
    "gpus": {
        "one": {"name": "NVIDIA RTX 1", "memory_gb": 24, "compute_capability": "12.0"},
        "old": {"name": "Tesla V100S", "memory_gb": 32, "compute_capability": "7.0"},
    },
    "recipes": [
        OFFER,
        {**OFFER, "model": "Better", "chosen": {"first": ["agents"], "others": []}},
        {**OFFER, "model": "Pair", "gpus": 2},
        {**OFFER, "model": "Old", "gpu": "old"},
        {**OFFER, "engine": "pyannote", "kind": "diarization"},
    ],
}


def test_the_recipes_for_a_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {"editions.json": EDITIONS, "2.0/recipes.json": LIST}

    async def fetch(source: str) -> str:
        return json.dumps(pages[source.removeprefix("https://example.org/")])

    monkeypatch.setattr(recipes, "fetch", fetch)
    offers, others = asyncio.run(recipes.fetch_offers("https://example.org/"))
    assert others == [Gpu("NVIDIA RTX 1", 24, "12.0")]  # the one for telling voices apart
    assert [offer.title for offer in offers] == ["Big", "Better", "Pair", "Old"]
    assert offers[0].source == "https://example.org/2.0/recipes/a/b/c.json"

    def names(*machine: Gpu) -> list[str]:
        return [offer.title for offer in recipes.for_machine(offers, list(machine))]

    own = Gpu("NVIDIA RTX 1", 24, "12.0")
    assert names(own) == ["Better", "Big"]
    assert names(own, own) == ["Better", "Big", "Pair"]
    # One that nobody has tested: what fits in it, of the same generation.
    assert names(Gpu("RTX 9", 48, "12.0")) == ["Better", "Big"]
    assert names(Gpu("RTX 0", 12, "12.0")) == []

    pages["2.0/recipes.json"] = {
        **LIST,
        "recipes": [{**OFFER, "file": "https://other.example.org"}],
    }
    with pytest.raises(ValueError, match="the place of a recipe"):
        asyncio.run(recipes.fetch_offers("https://example.org/"))


def published(engine: str, kind: str, **changes: Any) -> dict[str, Any]:
    found = copy.deepcopy(LLAMA)
    found["engine"]["name"], found["model"]["kind"] = engine, kind
    return found | changes


def weight(role: str, repository: str, file: str) -> dict[str, str]:
    return {
        "role": role, "repository": repository, "revision": "a" * 40, "file": file,
        "sha256": "b" * 64,
    }  # fmt: skip


def test_audio_cpp() -> None:
    model = {"id": "x", "family": "ace_step", "path": "a/song.gguf", "task": "gen"}
    song = published(
        "audio.cpp", "music", weights=[weight("model", "who/songs", "a/song.gguf")],
        options=["server", "--config", "server.json"], environment={"CUDA_CACHE_PATH": "/cuda"},
        request={"options": {"shift": "3.0"}}, files={"server.json": {"models": [model]}},
    )  # fmt: skip
    found = recipes.read(json.dumps(song))
    path = f"/app/models/recipes/who/songs/{'a' * 40}/a/song.gguf"
    assert (found.engine, found.type, found.model) == ("audio-cpp", "music", path)
    assert found.options == [
        "--family", "ace_step", "--mode", "offline", "--request-option", "shift=3.0",
    ]  # fmt: skip
    address = f"https://huggingface.co/who/songs/resolve/{'a' * 40}/a/song.gguf"
    assert found.files == [f"{address}|{path}|{'b' * 64}"]
    # Here it is in the volume of the models.
    assert not found.environment
    with pytest.raises(ValueError, match="file of options"):
        recipes.read(json.dumps({**song, "files": None} | {"files": {}}))
    model["family"] = "ace; rm -rf /"
    with pytest.raises(ValueError, match="family"):
        recipes.read(json.dumps(song))


def test_stable_diffusion_cpp() -> None:
    weights = [
        weight("model", "who/images", "big.gguf"),
        weight("text_encoder", "who/texts", "folder/text.gguf"),
    ]
    options = ["--diffusion-model", "big.gguf", "--llm", "text.gguf", "--steps", "4"]
    image = published("sd.cpp", "image", weights=weights, options=options)
    found = recipes.read(json.dumps(image))
    start = f"/models/{'a' * 12}-"
    assert found.model == f"{start}big.gguf"
    assert found.options == [
        "--diffusion-model", f"{start}big.gguf", "--llm", f"{start}text.gguf", "--steps", "4",
    ]  # fmt: skip
    assert len(found.files) == 2
    with pytest.raises(ValueError, match="video cannot be started yet"):
        recipes.read(json.dumps(published("sd.cpp", "video", weights=weights, options=options)))


def test_the_draft_is_always_the_same_one() -> None:
    draft = {"role": "draft", "repository": "who/draft", "revision": "c" * 40}
    model = {"role": "model", "repository": "who/model", "revision": "a" * 40}
    options = ["--speculative-config", '{"method":"mtp","model":"who/draft"}', "--other", "{}"]
    found = recipes.read(
        json.dumps(published("vllm", "llm", weights=[model, draft], options=options))
    )
    assert json.loads(found.options[1])["revision"] == "c" * 40
    assert found.options[2:4] == ["--other", "{}"]
