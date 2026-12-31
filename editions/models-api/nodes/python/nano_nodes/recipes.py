"""Recipes that somebody publishes: how to run a model on a GPU, as they have tested it.

The format is `queve-recipe/1`, of https://github.com/queve-ai/queve. It only gains fields, so the
ones that are not known here are ignored. Everything in it is written by others: it is checked, and
an administrator sees it before anything starts.
"""

import json
import re
import shlex
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit

import httpx2

FORMAT = "queve-recipe/1"
LARGEST = 1_000_000  # bytes
# What each engine is here. The images that others make from vLLM start in the same way.
ENGINES = {
    "vllm": "vllm",
    "1cat-vllm": "vllm",
    "vllm-omni": "vllm-omni",
    "sglang": "sglang",
    "llama.cpp": "llama-cpp",
    "audio.cpp": "audio-cpp",
    "sd.cpp": "sd-cpp",
}
# It makes them with an interface of its own, that the platform does not know.
NOT_YET = {("sd-cpp", "video")}
TYPES = {
    "llm": "chat",
    "embeddings": "embedding",
    "reranker": "rerank",
    "classifier": "classification",
    "stt": "transcription",
    "tts": "speech",
    "image": "image",
    "video": "video",
    "music": "music",
    # They are asked for as in a chat, with an image.
    "ocr": "chat",
}
CAN = {
    "images": "supports_vision",
    "reasoning": "supports_reasoning",
    "tools": "supports_function_calling",
}
# The platform chooses these ones: the name, the key, where it listens and the priorities.
OURS = {
    "--model", "--model-path", "--served-model-name", "--revision", "--host", "--port", "--api-key",
    "--uds", "--scheduling-policy", "--omni", "--enable-priority-scheduling",
    "--schedule-low-priority-values-first", "--default-priority-value", "--enable-metrics",
    "--hf-repo", "--hf-file", "--model-url", "--alias", "--metrics", "--no-slots", "--slots",
}  # fmt: skip
# Here they are in the volume of the models.
CACHES = {"CUDA_CACHE_PATH", "CUDA_CACHE_MAXSIZE"}
OUR_VARIABLES = {"VLLM_API_KEY", "LLAMA_API_KEY", "HF_TOKEN", "NVIDIA_VISIBLE_DEVICES"}
IMAGE = re.compile(r"[a-z0-9][a-z0-9._/:-]{0,200}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REPOSITORY = re.compile(r"[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*")
REVISION = re.compile(r"[0-9a-f]{40}")
WORD = re.compile(r"[a-z0-9_]{1,60}")
FILE = re.compile(r"(?!.*\.\.)[A-Za-z0-9][\w./-]*")
SUM = re.compile(r"[0-9a-f]{64}")
SPLIT = re.compile(r"(.+)-00001-of-(\d{5})\.gguf")
# Where each engine keeps them, in the volume of its models.
FOLDER = "/root/.cache/recipes"
AUDIO_FOLDER = "/app/models/recipes"
IMAGE_FOLDER = "/models"
# The option of each file that is not the model.
ROLES = {"projector": "--mmproj", "draft": "--spec-draft-model"}
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
Row = dict[str, Any]


@dataclass(frozen=True)
class Gpu:
    name: str
    memory: float  # GB
    generation: str  # its compute capability, such as 12.0


@dataclass(frozen=True)
class Recipe:
    publisher: str
    title: str
    name: str
    engine: str
    engine_title: str
    image: str
    weights: str
    model: str
    options: list[str]
    files: list[str]  # the address, the place and the sum of each one
    environment: dict[str, str]
    type: str
    can: dict[str, bool]
    gpu: Gpu
    gpus: int
    runs_code: bool

    @property
    def arguments(self) -> str:
        return shlex.join(self.options)


def text(value: Any, longest: int = 200) -> str:
    """It is shown in a terminal."""
    return "".join(letter for letter in str(value or "") if letter.isprintable())[:longest]


def valid(pattern: re.Pattern[str], value: Any, what: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        message = f"The recipe is not valid: {what}."
        raise ValueError(message)
    return value


def without(options: list[str], names: set[str]) -> list[str]:
    """The name of each option is the long one, and its value is next to it."""
    kept: list[str] = []
    dropping = False
    for option in options:
        if option.startswith("--"):
            dropping = option.partition("=")[0] in names
        if not dropping:
            kept.append(option)
    return kept


def check_weights(weights: list[Row]) -> None:
    for item in weights:
        valid(REPOSITORY, item.get("repository"), "the repository of the model")
        valid(REVISION, item.get("revision"), "the revision of the model")
        if item.get("sha256"):
            valid(SUM, item["sha256"], "the sha256 of a file")
    if [item.get("role") for item in weights].count("model") != 1:
        message = "The recipe is not valid: it needs one model."
        raise ValueError(message)


def with_revision(option: str, draft: Row) -> str:
    """The options of the draft model are a JSON, that can say its version."""
    try:
        found = json.loads(option)
    except json.JSONDecodeError:
        return option
    if not isinstance(found, dict) or found.get("model") != draft["repository"]:
        return option
    return json.dumps({**found, "revision": draft["revision"]}, separators=(",", ":"))


def from_repository(weights: list[Row], options: list[str]) -> tuple[str, list[str]]:
    """The engine downloads it. Another model is only for one of its options, that says which."""
    (model,) = [item for item in weights if item["role"] == "model"]
    for item in weights:
        if item is not model and item["repository"] not in " ".join(options):
            message = f"This recipe needs {text(item['role'])}, and its options do not have it."
            raise ValueError(message)
        if item["role"] == "draft":
            options = [with_revision(option, item) for option in options]
    return model["repository"], [*options, "--revision", model["revision"]]


def from_files(weights: list[Row], options: list[str]) -> tuple[str, list[str], list[str]]:
    """The model, the options and what has to be downloaded: always the same files."""
    # The recipe only says their names, and here each one has its place.
    options = without(options, {*ROLES.values(), "--model-draft"})
    files, model = [], ""
    for item in weights:
        role, name = item.get("role"), valid(FILE, item.get("file"), "a file of the model")
        if role != "model" and role not in ROLES:
            message = f"This recipe needs {text(role)}, that cannot be used yet."
            raise ValueError(message)
        folder = f"{item['repository']}/{item['revision']}"
        # A large one is in several files, next to each other. Only the first one is named.
        parts = SPLIT.fullmatch(name)
        names = [name]
        if parts:
            total = int(parts[2])
            names = [f"{parts[1]}-{n:05}-of-{total:05}.gguf" for n in range(1, total + 1)]
        for each in names:
            address = f"https://huggingface.co/{item['repository']}/resolve/{item['revision']}"
            known = "-" if parts else item.get("sha256") or "-"
            files.append(f"{address}/{quote(each)}|{FOLDER}/{folder}/{each}|{known}")
        if role == "model":
            model = f"{FOLDER}/{folder}/{name}"
        else:
            options += [ROLES[role], f"{FOLDER}/{folder}/{name}"]
    return model, options, files


def address_of(item: Row) -> str:
    where = f"https://huggingface.co/{item['repository']}/resolve/{item['revision']}"
    return f"{where}/{quote(valid(FILE, item.get('file'), 'a file of the model'))}"


def for_audio(found: Row) -> tuple[str, list[str], list[str]]:
    """audio.cpp has a file with its options. The ones of the model can also be written to it."""
    (item,) = found["weights"]
    try:
        ((config,), request) = (
            found["files"]["server.json"]["models"],
            found.get("request") or {},
        )
    except KeyError:
        message = "This recipe does not have the file of options that its engine needs."
        raise ValueError(message) from None
    path = f"{AUDIO_FOLDER}/{item['repository']}/{item['revision']}/{item['file']}"
    options = ["--family", valid(WORD, config["family"], "the family of the model")]
    options += ["--mode", valid(WORD, config.get("mode") or "offline", "the mode of the engine")]
    for name, value in (request.get("options") or {}).items():
        valid(WORD, name, "an option of its requests")
        options += ["--request-option", f"{name}={value}"]
    file = f"{address_of(item)}|{path}|{item.get('sha256') or '-'}"
    return path, options, [file]


def for_images(weights: list[Row], options: list[str]) -> tuple[str, list[str], list[str]]:
    """stable-diffusion.cpp has a model in several files, and an option for each one."""
    files, model = [], ""
    for item in weights:
        name = valid(FILE, item.get("file"), "a file of the model").rpartition("/")[2]
        if name not in options:
            message = f"This recipe needs {text(item['role'])}, and its options do not have it."
            raise ValueError(message)
        # Its own tool downloads them, and does not make folders.
        path = f"{IMAGE_FOLDER}/{item['revision'][:12]}-{name}"
        options = [path if option == name else option for option in options]
        files.append(f"{address_of(item)}|{path}|{valid(SUM, item.get('sha256'), 'its sha256')}")
        model = path if item["role"] == "model" else model
    return model, options, files


def read(content: str) -> Recipe:
    try:
        return build(json.loads(content))
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as problem:
        message = f"It is not a recipe of the format {FORMAT}: {problem!r}"
        raise ValueError(message) from problem


def build(found: Row) -> Recipe:
    if found["format"] != FORMAT:
        message = f"Its format is {text(found['format'])}, and this version reads {FORMAT}."
        raise ValueError(message)
    engine, model, gpu = found["engine"], found["model"], found["gpu"]
    known = ENGINES.get(str(engine["name"]).casefold())
    if known is None:
        message = f"The engine {text(engine['name'])} cannot be started with a recipe."
        raise ValueError(message)
    # A digest is always the same image. A tag, whatever its author wants.
    image = valid(IMAGE, engine["image"], "the image of the engine")
    image += "@" + valid(DIGEST, engine.get("digest"), "the digest of the image")
    options, environment = found.get("options") or [], found.get("environment") or {}
    if not all(isinstance(item, str) and "\n" not in item for item in options):
        message = "The recipe is not valid: its options."
        raise ValueError(message)
    if not all(VARIABLE.fullmatch(name) for name in environment):
        message = "The recipe is not valid: its environment."
        raise ValueError(message)
    options = without(options, OURS)
    files: list[str] = []
    check_weights(found["weights"])
    if (known, model.get("kind")) in NOT_YET:
        message = f"A model of {text(model['kind'])} cannot be started yet with {engine['name']}."
        raise ValueError(message)
    if known == "llama-cpp":
        source, options, files = from_files(found["weights"], options)
    elif known == "audio-cpp":
        source, options, files = for_audio(found)
    elif known == "sd-cpp":
        source, options, files = for_images(found["weights"], options)
    else:
        source, options = from_repository(found["weights"], options)
    runs_code = bool(found.get("runs_code_of_the_model")) or "--trust-remote-code" in options
    publisher = (found.get("report") or {}).get("publisher") or {}
    return Recipe(
        publisher=text(publisher.get("name")) or "nobody",
        title=text(model["name"]),
        name=re.sub(r"[^a-z0-9._-]+", "-", text(model["name"], 100).lower()).strip("-._"),
        engine=known,
        engine_title=f"{text(engine['name'])} {text(engine.get('version'))}".strip(),
        image=image,
        weights=", ".join(
            f"{item['repository']} {text(item.get('file'))}".strip()
            + f" (revision {item['revision'][:8]})"
            for item in found["weights"]
        ),
        model=source,
        options=options,
        files=files,
        environment={
            name: str(value)
            for name, value in environment.items()
            if name not in OUR_VARIABLES
            and not (known in {"audio-cpp", "sd-cpp"} and name in CACHES)
        },
        type=TYPES.get(str(model.get("kind")), ""),
        # What it does not say is not a no.
        can={CAN[item]: True for item in model.get("can") or () if item in CAN},
        gpu=Gpu(
            text(gpu["name"]), float(gpu.get("memory_gb") or 0), text(gpu.get("compute_capability"))
        ),
        gpus=int(gpu.get("count") or 1),
        runs_code=runs_code,
    )


def address(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc:
        raise ValueError(value)
    return value


async def fetch(source: str, transport: httpx2.AsyncBaseTransport | None = None) -> str:
    async with (
        httpx2.AsyncClient(timeout=30, transport=transport) as client,
        client.stream("GET", source) as answer,
    ):
        if not answer.is_success:
            message = f"{source} answers {answer.status_code}."
            raise ValueError(message)
        content = b""
        async for part in answer.aiter_bytes():
            content += part
            if len(content) > LARGEST:
                message = f"{source} is too large for a recipe."
                raise ValueError(message)
    return content.decode(errors="replace")


def read_gpus(output: str) -> list[Gpu]:
    """From nvidia-smi: the name, the MiB and the compute capability of each one.

    Some do not have a memory of their own, such as the GB10: it is the one of the machine.
    """
    found = []
    shared = re.search(r"MemTotal:\s+(\d+) kB", output)
    machine = int(shared[1]) // 1024 if shared else 0
    for line in output.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) == 3 and re.fullmatch(r"\d+\.\d+", parts[2]):  # noqa: PLR2004
            memory = int(parts[1]) if parts[1].isdigit() else machine
            found.append(Gpu(text(parts[0]), round(memory / 1024), text(parts[2])))
    return found


def differences(recipe: Recipe, machine: list[Gpu] | None) -> list[str]:
    """Why it could fail there, or go in another way. It does not forbid it."""
    if not machine:
        return ["The GPU of this machine is not known, so it could be another one."]
    found = []
    own = machine[0]
    if not same_gpu(own, recipe.gpu):
        found.append(
            f"The recipe was tested on {recipe.gpu.name}, and this machine has {own.name}."
        )
        if recipe.gpu.generation and own.generation != recipe.gpu.generation:
            found.append(
                f"They are of another generation: {recipe.gpu.generation} and {own.generation}."
                " The image, or the format of the model, may not work."
            )
        if own.memory < recipe.gpu.memory * 0.95:
            found.append(
                f"It has less memory: {own.memory:g} GB, and the recipe {recipe.gpu.memory:g}."
            )
    if len(machine) < recipe.gpus:
        found.append(f"The recipe needs {recipe.gpus} GPUs, and there are {len(machine)}.")
    return found


def describe(recipe: Recipe) -> str:
    lines = [
        ("Model", recipe.title),
        ("Engine", recipe.engine_title),
        ("Image", recipe.image),
        ("Weights", recipe.weights),
        ("Options", recipe.arguments),
        ("Variables", " ".join(f"{name}={value}" for name, value in recipe.environment.items())),
        ("Tested on", f"{recipe.gpus} x {recipe.gpu.name}"),
        ("Published by", recipe.publisher),
    ]
    return "\n".join(f"  {name + ':':<14}{text(value, 3000)}" for name, value in lines if value)


@dataclass(frozen=True)
class Offer:
    """A recipe of the list of a site."""

    source: str
    title: str
    type: str
    engine: str
    gpu: Gpu
    gpus: int
    uses: list[str]  # what it is the first choice for, there


def can_start(item: Row) -> bool:
    engine = ENGINES.get(item["engine"])
    return bool(engine) and item["kind"] in TYPES and (engine, item["kind"]) not in NOT_YET


async def fetch_offers(site: str) -> tuple[list[Offer], list[Gpu]]:
    """The recipes of the last edition of a site, and the GPUs of what cannot start here."""
    try:
        editions = json.loads(await fetch(f"{site}editions.json"))["editions"]
        folder = f"{site}{editions[0]['version']}/"
        found = json.loads(await fetch(f"{folder}recipes.json"))
        gpus = {
            name: Gpu(text(gpu["name"]), float(gpu["memory_gb"]), text(gpu["compute_capability"]))
            for name, gpu in found["gpus"].items()
        }
        offers = [
            Offer(
                source=folder + valid(FILE, item["file"], "the place of a recipe"),
                title=text(item["model"]),
                type=TYPES[item["kind"]],
                engine=text(item["engine"]),
                gpu=gpus[item["gpu"]],
                gpus=int(item.get("gpus") or 1),
                uses=[text(use) for use in (item.get("chosen") or {}).get("first") or ()],
            )
            for item in found["recipes"]
            if can_start(item)
        ]
        others = [gpus[item["gpu"]] for item in found["recipes"] if not can_start(item)]
        return offers, others
    except (KeyError, IndexError, TypeError, AttributeError, json.JSONDecodeError) as problem:
        message = f"{site} does not have a list of recipes that this version can read."
        raise ValueError(message) from problem


def same_gpu(one: Gpu, other: Gpu) -> bool:
    names = [gpu.name.casefold().removeprefix("nvidia ") for gpu in (one, other)]
    return names[0] == names[1]


def for_machine(offers: list[Offer], machine: list[Gpu]) -> list[Offer]:
    """The ones of its GPU, or if there is none, of a similar one. The recommended ones first."""
    (own, *_), number = machine, len(machine)
    fitting = [offer for offer in offers if offer.gpus <= number]
    found = [offer for offer in fitting if same_gpu(offer.gpu, own)] or [
        offer
        for offer in fitting
        if offer.gpu.generation == own.generation and offer.gpu.memory <= own.memory * 1.05
    ]
    return sorted(found, key=lambda offer: (not offer.uses, offer.type, offer.title.lower()))
