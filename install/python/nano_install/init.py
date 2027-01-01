"""Create or complete the configuration of a deployment.

Which modules there are, and what each one needs, is in the `module.json` of its directory. Only the
checks of some options are here.

`.env` starts with the options, for people. After them, the generated secrets, which never
change, and what is calculated from the options each time. `compose.yaml` and the script
`queve-nano` are the ones of this release, and are always written again.
"""

import argparse
import base64
import getpass
import hashlib
import json
import os
import re
import secrets
import sys
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from nano.release import LLAMA_CPP_GPU, SHARE

WRITTEN = "`nano init` writes this file"
LOCAL_URL = "https://127.0.0.1:8443"
LOCAL_SERVICES = "https://127.0.0.1:8444"  # of AI, which need an address of their own
LOOPBACK = "127.0.0.1"
HEADER = """\
# The options of queve-nano. Change what you need and run: ./queve-nano start
"""
GENERATED = """\
# Generated. Keep a copy of this file: without these secrets the data cannot be read.
"""


class Option(NamedTuple):
    help: str
    values: tuple[str, ...] = ()
    default: str = ""


class Module(NamedTuple):
    """What the `module.json` of a directory says."""

    name: str
    order: int
    edition: str = ""  # the first one that has it; without it, all of them
    about: str = ""  # what that edition has
    option: str = ""  # the one that chooses it; without it, it goes with its edition
    help: str = ""
    needs: tuple[str, ...] = ()  # options of other modules, or editions
    any: tuple[str, ...] = ()  # it is there if one of these is chosen
    options: Mapping[str, Mapping[str, Any]] = MappingProxyType({})
    profiles: Mapping[str, str] = MappingProxyType({})  # an option, and what it adds in Compose
    secrets: Mapping[str, str] = MappingProxyType({})  # with their prefix
    databases: Mapping[str, str] = MappingProxyType({})  # to copy, and the option that has it
    # To copy also: `service:/path`, and the option that has it. Its service stops meanwhile.
    volumes: Mapping[str, str] = MappingProxyType({})
    # A variable, and what each option adds to it, separated by commas.
    lists: Mapping[str, Mapping[str, str]] = MappingProxyType({})
    replace: tuple[str, ...] = ()  # what an upgrade replaces one by one, in this order


def modules() -> list[Module]:
    files = {path.stem: path for path in (SHARE / "editions").glob("*.json")}
    if not files:  # without the image, in the repository
        directory = Path(__file__).parents[3] / "editions"
        for path in directory.glob("**/module.json"):
            files["-".join(path.parent.relative_to(directory).parts)] = path
    found = [
        Module(name, **json.loads(path.read_text(encoding="utf-8"))) for name, path in files.items()
    ]
    return sorted(found, key=lambda module: module.order)


def editions(found: list[Module]) -> dict[str, str]:
    """From the smallest one: each one has what the previous ones have."""
    return {module.edition: module.about for module in found if module.edition}


def options_of(found: list[Module]) -> dict[str, Option]:
    names = editions(found)
    texts = "; ".join(f"{name}, {about}" for name, about in names.items())
    edition = Option(f"what it has: {texts}", tuple(names), [*names][-1])
    options = {"DEPLOYMENT": BASE_OPTIONS["DEPLOYMENT"], "EDITION": edition, **BASE_OPTIONS}
    for module in found:
        if module.option:
            options[module.option] = Option(module.help, ("yes", "no"), "yes")
        for name, option in module.options.items():
            values = tuple(option.get("values", ()))
            options[name] = Option(option["help"], values, option.get("default", ""))
    return options


def chosen_modules(found: list[Module], options: Mapping[str, str]) -> list[Module]:
    names = [*editions(found)]
    has = {name for name, value in options.items() if value == "yes"}
    has |= {*names[: names.index(options["EDITION"]) + 1]}
    return [
        module
        for module in found
        if {*module.needs, module.edition, module.option} - {""} <= has
        and (not module.any or has & {*module.any})
    ]


BASE_OPTIONS = {
    "DEPLOYMENT": Option(
        "to try the platform, with examples, or for real use; it cannot change later",
        ("trial", "production"),
    ),
    "BASE_URL": Option("address of the platform, such as https://ai.example.org"),
    "BIND_ADDRESS": Option("IP address where it listens; 0.0.0.0 is all of them"),
    "CERTIFICATE": Option(
        "its own, which browsers do not know; from Let's Encrypt; or certificates/tls.crt and"
        " certificates/tls.key",
        ("internal", "letsencrypt", "files"),
        "internal",
    ),
    "CERTIFICATE_EMAIL": Option("email for Let's Encrypt"),
    "CONTACT": Option("email or address where users can ask for help; they see it in /start"),
    "ENGINE": Option(
        "engine on this machine; with none, add the ones of other machines in LiteLLM",
        ("none", "llama-cpp", "vllm", "sglang"),
        "none",
    ),
    "ENGINE_GPU": Option("the engine uses the NVIDIA GPU", ("yes", "no"), "yes"),
    "MODEL": Option(
        "model of the engine, as in Hugging Face, such as Qwen/Qwen3-8B; for llama-cpp, a GGUF"
        " with its quantization, such as unsloth/Qwen3-8B-GGUF:Q4_K_M"
    ),
    "MODEL_NAME": Option("name of the model for people"),
    "MODEL_INPUT_PRICE": Option("credits for a million input tokens", default="1"),
    "MODEL_OUTPUT_PRICE": Option("credits for a million output tokens", default="2"),
}

# The other users of the machine can see the parameters, so these are asked for.
PRIVATE = {
    "IDP_CLIENT_SECRET": "Secret of the client",
    "SMTP_PASSWORD": "Password of the email server",
}

# Small, open-source and fast enough: with a GPU, and without it.
TRIAL_MODELS = {
    "yes": "unsloth/granite-4.0-micro-GGUF:Q4_K_M",
    "no": "unsloth/granite-4.0-350m-GGUF:Q4_K_M",
}

# The chat encrypts with AES-256-CBC, whose initialization vector has 16 bytes.
# Komodo uses the 32 characters of its private key as they are.
BYTES = {"CHAT_CREDS_IV": 16, "SERVICES_CHAT_CREDS_IV": 16, "KOMODO_PRIVATE_KEY": 16}


# Where the logs go. Compose cannot choose it with a variable, because each driver rejects the
# options of the others. With UDP, a service starts although the one of the logs has not.
LOCAL = "{ driver: local }"
SYSLOG = (
    '{ driver: syslog, options: { syslog-address: "udp://127.0.0.1:${LOGS_SYSLOG_PORT:-5140}",'
    " syslog-format: rfc5424micro, labels: com.docker.compose.service,"
    # The name of the service. The one of the container changes when it is replaced.
    " tag: '{{index (.ExtraAttributes nil) \"com.docker.compose.service\"}}' } }"
)

# Calculated again each time from the options.
CALCULATED = (
    "RELEASE",
    "SITE_ADDRESS",
    "SITE_HOST",
    "HTTPS_PORT",
    "TLS",
    "SETUP",
    "COMPOSE_PROFILES",
    "COMPOSE_FILE",
    "COMPOSE_PROJECT_NAME",
    "DATABASES",
    "VOLUMES",
    "REPLACE",
    "CONFIG_HASH",
    "CADDY_HASH",
    "CHAT_HASH",
    "SERVICES_CHOSEN",
    "SERVICES_EXECUTORS",
    "SERVICES_OFFERED",
    "SERVICES_TOOLS",
    "SERVICES_ADDRESS",
    "SERVICES_PUBLISHED",
    "SERVICES_UPSTREAM",
    "SERVICES_BATCHES_URL",
    "MODELS",
    "MODEL_ADDRESS",
    "MODEL_PROVIDER",
    "MODEL_INPUT_COST",
    "MODEL_OUTPUT_COST",
    "ENGINE_BIND",
    "ENGINE_IMAGE",
    "ENGINE_RUNTIME",
    "IDP_RESOLVED",
    "IDP_AUTHORIZATION_URL",
    "IDP_LOGOUT_URL",
    "IDP_TOKEN_URL",
    "IDP_JWKS_URL",
)


def generate(name: str) -> str:
    size = BYTES.get(name, 32)
    if name == "KOMODO_ENCRYPTION_KEY":
        return base64.b64encode(secrets.token_bytes(size)).decode()
    return secrets.token_hex(size)


def flag(name: str) -> str:
    return "--" + name.lower().replace("_", "-")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--directory", type=Path, default=Path(), help="where the .env file is")
    for name, option in options_of(modules()).items():
        text = option.help + (f" (default: {option.default})" if option.default else "")
        if name in PRIVATE:
            continue
        parser.add_argument(flag(name), choices=option.values or None, help=text.replace("%", "%%"))
    parser.add_argument(
        "--secrets-only", action="store_true", help="for the development environment"
    )


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 - only HTTPS gets here
        text: str = response.read().decode()
        return text


def read(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {name.strip(): value.strip() for name, value in pairs}


def choose(args: argparse.Namespace, saved: dict[str, str], found: list[Module]) -> dict[str, str]:
    """The options: the ones of the parameters, the saved ones or the default ones."""
    known = options_of(found)
    parameters = {name: getattr(args, name.lower(), None) for name in known}
    given = {name: value for name, value in parameters.items() if value is not None}
    different = [name for name in given if name in saved and saved[name] != given[name]]
    if different:
        sys.exit(f"Already configured: {', '.join(different)}. To change it, edit the .env file.")
    chosen = {name: saved[name] for name in known if name in saved} | given
    if not chosen.get("DEPLOYMENT"):
        sys.exit("Missing: --deployment trial, or --deployment production.")
    trial = chosen["DEPLOYMENT"] == "trial"
    defaults = {name: option.default for name, option in known.items()}
    defaults |= {"BIND_ADDRESS": LOOPBACK if trial else "0.0.0.0"}  # noqa: S104 - its default
    if trial:
        model = TRIAL_MODELS[chosen.get("ENGINE_GPU", "no")]
        defaults |= {"BASE_URL": LOCAL_URL, "ENGINE": "llama-cpp", "ENGINE_GPU": "no"}
        defaults |= {"MODEL": model, "MODEL_NAME": "demo-model"}
        defaults |= {"SERVICES_URL": LOCAL_SERVICES} if "SERVICES_URL" in known else {}
    if "IDP_ISSUER" in given and "SIGN_IN" in known:
        defaults["SIGN_IN"] = "organization"
    if "CERTIFICATE_EMAIL" in given:
        defaults["CERTIFICATE"] = "letsencrypt"
    options: dict[str, str] = defaults | chosen
    needed = {
        "IDP_CLIENT_SECRET": options.get("SIGN_IN") == "organization",
        "SMTP_PASSWORD": options.get("SMTP_USER"),
    }
    for name, text in PRIVATE.items():
        if needed[name] and not options[name]:
            options[name] = os.environ.get(name) or (
                getpass.getpass(f"{text}: ") if sys.stdin.isatty() else ""
            )
    return options


def needs(options: dict[str, str], *names: str) -> None:
    missing = [name for name in names if not options[name]]
    if missing:
        flags = " and ".join(f"{name} ({flag(name)})" for name in missing)
        sys.exit(f"Missing: {flags}.")


def validate(options: dict[str, str], directory: Path, found: list[Module]) -> None:
    """Leave everything as it was if an option is wrong."""
    for name, option in options_of(found).items():
        if option.values and options[name] not in option.values:
            sys.exit(f"{name} must be one of: {', '.join(option.values)}.")
    needs(options, "BASE_URL", "BIND_ADDRESS")
    url = urlsplit(options["BASE_URL"])
    if url.scheme != "https" or not url.hostname or url.path or url.query:
        sys.exit("BASE_URL must be like https://ai.example.org, without a path.")
    for name in ("PERSONAL_BUDGET", "MODEL_INPUT_PRICE", "MODEL_OUTPUT_PRICE"):
        if name in options and not re.fullmatch(r"\d+(\.\d+)?", options[name]):
            sys.exit(f"{name} must be a number.")
    validate_services(options)
    validate_engine(options)
    validate_trial(options)
    validate_certificate(options, directory)
    validate_provider(options)
    validate_alerts(options)


def validate_alerts(options: dict[str, str]) -> None:
    if not options.get("ALERTS_TO"):
        return
    if options.get("MONITORING") != "yes":
        sys.exit("ALERTS_TO needs MONITORING=yes.")
    if options["ALERTS"] == "email":
        needs(options, "SMTP_HOST", "SMTP_FROM")
        if options["SMTP_USER"]:
            needs(options, "SMTP_PASSWORD")
    if (options["ALERTS"] == "email") == ("://" in options["ALERTS_TO"]):
        sys.exit("ALERTS_TO must be an email address, or the address of a webhook, as ALERTS says.")


SERVICES = ("SERVICES_CHAT", "SERVICES_DOCUMENTS", "SERVICES_MEDIA", "SERVICES_EXAMPLES")


def validate_services(options: dict[str, str]) -> None:
    if not any(options.get(name) == "yes" for name in SERVICES):
        return
    if options["CHAT"] != "yes":
        sys.exit("The AI services need CHAT=yes: they keep their data in its databases.")
    needs(options, "SERVICES_URL")
    url, own = urlsplit(options["BASE_URL"]), urlsplit(options["SERVICES_URL"])
    if own.scheme != "https" or not own.hostname or own.path or own.query:
        sys.exit("SERVICES_URL must be like https://services.example.org, without a path.")
    if own.netloc == url.netloc:
        sys.exit("SERVICES_URL needs a name or a port that BASE_URL does not have.")
    if options["SERVICES_FILES"] == "yes" and options["SERVICES_DOCUMENTS"] != "yes":
        sys.exit("SERVICES_FILES is for the documents: it needs SERVICES_DOCUMENTS=yes.")
    if not options["MODEL_NAME"] and "chat=" not in options["SERVICES_MODELS"]:
        sys.exit("The AI services need a model to talk: SERVICES_MODELS=chat=<its name>.")
    if options["SERVICES_MODELS"] and not re.search(r"(^|,)chat=", options["SERVICES_MODELS"]):
        sys.exit("SERVICES_MODELS needs also the one to talk, chat=<its name>.")
    # With a mistake here, the services do not start.
    for name, form, example in (
        ("SERVICES_CONTEXTS", r"[^,:=\s]+:\d+", "qwen:32768,gemma:8192"),
        ("SERVICES_MODELS", r"[\w-]+=[^,=\s]+", "chat=qwen,embedding=bge-m3"),
        ("SERVICES_VOICES", r"[^,=\s]+=[^,=]+", "vivian=Vivian,ryan=Ryan"),
    ):
        if options[name] and not re.fullmatch(rf"{form}(,{form})*", options[name]):
            sys.exit(f"{name} must be like {example}.")


def validate_engine(options: dict[str, str]) -> None:
    if options["ENGINE"] != "none":
        needs(options, "MODEL", "MODEL_NAME")
        if not re.fullmatch(r"[\w./:@-]+", options["MODEL"]):
            sys.exit("MODEL must be the name of a model in Hugging Face.")
        if not re.fullmatch(r"[\w.-]+", options["MODEL_NAME"]):
            sys.exit("MODEL_NAME can only have letters, digits, dots, hyphens and underscores.")


def validate_trial(options: dict[str, str]) -> None:
    if options["DEPLOYMENT"] == "trial":
        if options["BIND_ADDRESS"] != LOOPBACK:
            sys.exit("BIND_ADDRESS: a trial has example people, so it only listens on 127.0.0.1.")
        if options.get("SIGN_IN", "keycloak") != "keycloak":
            sys.exit("SIGN_IN: a trial has its own people, in Keycloak.")


def validate_certificate(options: dict[str, str], directory: Path) -> None:
    if options["CERTIFICATE"] == "letsencrypt":
        needs(options, "CERTIFICATE_EMAIL")
    if options["CERTIFICATE"] == "files":
        for name in ("tls.crt", "tls.key"):
            if not (directory / "certificates" / name).is_file():
                sys.exit(f"CERTIFICATE: certificates/{name} is missing, next to .env.")


def validate_provider(options: dict[str, str]) -> None:
    if options.get("SIGN_IN") == "organization":
        needs(options, "IDP_ISSUER", "IDP_CLIENT_ID", "IDP_CLIENT_SECRET")
        if not options["IDP_ISSUER"].startswith("https://"):
            sys.exit("IDP_ISSUER must start with https://.")


def provider(options: dict[str, str], saved: dict[str, str]) -> dict[str, str]:
    """The addresses of the provider, which are only asked when it changes."""
    names = [name for name in CALCULATED if name.startswith("IDP_")]
    if options.get("SIGN_IN", "keycloak") == "keycloak":
        return dict.fromkeys(names, "")
    issuer = options["IDP_ISSUER"]
    if saved.get("IDP_RESOLVED") == issuer:
        return {**{name: saved[name] for name in names if name in saved}, "IDP_RESOLVED": issuer}
    try:
        document = json.loads(fetch(f"{issuer.rstrip('/')}/.well-known/openid-configuration"))
        return {
            "IDP_RESOLVED": issuer,
            "IDP_AUTHORIZATION_URL": document["authorization_endpoint"],
            "IDP_LOGOUT_URL": document.get("end_session_endpoint", ""),
            "IDP_TOKEN_URL": document["token_endpoint"],
            "IDP_JWKS_URL": document["jwks_uri"],
        }
    except (OSError, ValueError, KeyError) as problem:
        sys.exit(f"IDP_ISSUER: {issuer} does not answer as an OpenID Connect provider: {problem}")


def engine(options: dict[str, str], saved: dict[str, str]) -> dict[str, str]:
    """The options of the recipe, which is another Compose file, and of its model in LiteLLM."""
    name = options["ENGINE"]
    llama_cpp = name == "llama-cpp"
    gpu = options["ENGINE_GPU"] == "yes"
    image = saved.get("ENGINE_IMAGE", "")
    if image in {"", LLAMA_CPP_GPU}:  # or the one that the person has chosen
        image = LLAMA_CPP_GPU if llama_cpp and gpu else ""
    return {
        "MODELS": "external" if name == "none" else "engine",
        "MODEL_ADDRESS": f"{name}:{8080 if llama_cpp else 8000}",
        # The API of llama.cpp does not know the priorities.
        "MODEL_PROVIDER": "openai" if llama_cpp else "hosted_vllm",
        "MODEL_INPUT_COST": f"{float(options['MODEL_INPUT_PRICE']) / 1e6:.12f}",
        "MODEL_OUTPUT_COST": f"{float(options['MODEL_OUTPUT_PRICE']) / 1e6:.12f}",
        "ENGINE_BIND": LOOPBACK,
        "ENGINE_IMAGE": image,
        "ENGINE_RUNTIME": "nvidia" if gpu else "runc",
        # Its conversations share the memory. If not, it reserves the longest one for each.
        **(
            {"ENGINE_ARGS": saved.get("ENGINE_ARGS") or "--kv-unified"}
            if llama_cpp and options["DEPLOYMENT"] == "trial"
            else {}
        ),
    }


def compose_files(options: dict[str, str], directory: Path, chosen_modules: list[Module]) -> str:
    chosen = {
        **{file_of(module): True for module in chosen_modules},
        "engine.yaml": options["ENGINE"] != "none",
        # Compose only looks for it by itself without this list.
        "compose.override.yaml": (directory / "compose.override.yaml").exists(),
    }
    return ":".join(name for name, present in chosen.items() if present)


def file_of(module: Module) -> str:
    """The first one has the name that Compose expects."""
    return "compose.yaml" if module.order == 0 else f"editions/{module.name}.yaml"


def calculate(
    options: dict[str, str], saved: dict[str, str], directory: Path, chosen: list[Module]
) -> dict[str, str]:
    url = urlsplit(options["BASE_URL"])
    trial = options["DEPLOYMENT"] == "trial"
    certificates = {
        "internal": "internal",
        "letsencrypt": options["CERTIFICATE_EMAIL"],
        "files": "/certificates/tls.crt /certificates/tls.key",
    }
    return {
        "RELEASE": os.environ.get("NANO_RELEASE", "edge"),
        "SITE_ADDRESS": f"https://{url.hostname}",
        "SITE_HOST": url.hostname or "",
        "HTTPS_PORT": str(url.port or 443),
        "TLS": certificates[options["CERTIFICATE"]],
        "SETUP": "trial" if trial else "external",
        "COMPOSE_PROFILES": ",".join(
            profile
            for module in chosen
            for option, profile in module.profiles.items()
            if options[option] == "yes"
        ),
        "DATABASES": ",".join(
            name
            for module in chosen
            for name, option in module.databases.items()
            if not option or options[option] == "yes"
        ),
        "VOLUMES": ",".join(
            name
            for module in chosen
            for name, option in module.volumes.items()
            if not option or options[option] == "yes"
        ),
        "REPLACE": ",".join(dict.fromkeys(name for module in chosen for name in module.replace)),
        "COMPOSE_FILE": compose_files(options, directory, chosen),
        # The recipe of the engine has another one.
        "COMPOSE_PROJECT_NAME": saved.get("COMPOSE_PROJECT_NAME") or "queve-nano",
        **{
            name: ",".join(text for option, text in items.items() if options[option] == "yes")
            for module in chosen
            for name, items in module.lists.items()
        },
        **services(options),
        **engine(options, saved),
        **provider(options, saved),
    }


def services(options: dict[str, str]) -> dict[str, str]:
    """Where the AI services are: a name of their own in the same port, or another port."""
    url, own = urlsplit(options["BASE_URL"]), urlsplit(options.get("SERVICES_URL", ""))
    if not own.hostname:
        return {}
    port = own.port or 443
    same = port == (url.port or 443)
    return {
        "SERVICES_ADDRESS": f"https://{own.hostname}" + ("" if same else ":8445"),
        # Nobody uses it if they are in the same port: Compose has no way not to publish it.
        "SERVICES_PUBLISHED": f"{LOOPBACK}:" if same else f"{options['BIND_ADDRESS']}:{port}",
        "SERVICES_UPSTREAM": (
            "services-entry:8080" if options["SERVICES_CHAT"] == "yes" else "services:8000"
        ),
        "SERVICES_OFFERED": offered(options),
        "SERVICES_BATCHES_URL": (
            "http://batches:8000/v1" if options.get("BATCHES") == "yes" else ""
        ),
    }


def offered(options: dict[str, str]) -> str:
    """What the owners of a project can let its consumers use: what there is, with a model."""
    models = {pair.partition("=")[0] for pair in options.get("SERVICES_MODELS", "").split(",")}
    media = {"image": "image", "speech": "tts", "transcription": "stt", "music": "music"}
    found = [
        *(
            name
            for name in ("chat", "documents")
            if options.get(f"SERVICES_{name.upper()}") == "yes"
        ),
        *(
            name
            for name, use in media.items()
            if use in models and options["SERVICES_MEDIA"] == "yes"
        ),
    ]
    if options.get("SERVICES_MEDIA") == "yes" and any(use.startswith("video-") for use in models):
        found.append("video")
    if options.get("SERVICES_EXAMPLES") == "yes":
        found.append("examples")
    return ",".join(found)


def described(options: dict[str, str], found: list[Module]) -> str:
    text = HEADER
    for name, option in options_of(found).items():
        values = f"{' | '.join(option.values)}: " if option.values else ""
        text += f"\n# {values}{option.help}\n{name}={options[name]}\n"
    return text


def write_env(
    path: Path, values: dict[str, str], options: dict[str, str], found: list[Module]
) -> None:
    """Keep the lines of the person, with their comments and other options."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if options and "DEPLOYMENT" not in read(path):
        old = "|".join((*options, *CALCULATED))
        text = re.sub(rf"(?m)^({old})=.*\n?", "", text)
        text = f"{described(options, found)}\n{text or GENERATED}"
    if text and not text.endswith("\n"):
        text += "\n"
    for name, value in values.items():
        line = f"{name}={value}"
        text, count = re.subn(rf"(?m)^{name}=.*$", lambda _, line=line: line, text)  # type: ignore[misc]
        text += "" if count else f"{line}\n"
    new = path.with_name(".env.new")
    new.touch(mode=0o600)
    new.write_text(text, encoding="utf-8")
    new.replace(path)


def write_release(directory: Path, chosen: list[Module], engine_name: str, *, logs: bool) -> None:
    """Each file is replaced at once, because the script can be the one that is running."""
    compose = directory / "compose.yaml"
    if compose.exists() and WRITTEN not in compose.read_text(encoding="utf-8"):
        sys.exit(f"{compose} is from something else. Use another directory.")
    for name in ("certificates", "editions"):
        (directory / name).mkdir(exist_ok=True)
    files = [(f"editions/{module.name}.yaml", file_of(module), 0o644) for module in chosen]
    files.append(("queve-nano", "queve-nano", 0o755))
    if engine_name != "none":
        files.append((f"engines/{engine_name}/compose.yaml", "engine.yaml", 0o644))
    for source, name, mode in files:
        new = directory / f"{name}.new"
        text = (SHARE / source).read_text(encoding="utf-8")
        new.write_text(text.replace(LOCAL, SYSLOG) if logs else text, encoding="utf-8")
        new.chmod(mode)
        new.replace(directory / name)


def config_hash(paths: list[Path], values: dict[str, str], name: str = "") -> str:
    """Of the files that the Compose files have inside, or of some, with the values they use."""
    texts = [path.read_text(encoding="utf-8") for path in paths if path.suffix == ".yaml"]
    inside = "\n".join(text.partition("\nconfigs:\n")[2] for text in texts)
    if name:
        parts = re.split(r"\n(?=  \S)", inside)
        inside = "\n".join(part for part in parts if re.match(rf"  ({name}):\n", part))
    used = sorted(set(re.findall(r"\$\{(\w+)", inside)))
    text = json.dumps([inside, [values.get(name) for name in used]])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def run(args: argparse.Namespace) -> None:
    path = args.directory / ".env"
    saved = read(path)
    found = modules()
    # With only options, nothing has been installed yet; and development has only secrets.
    installed = saved.get("DEPLOYMENT") and saved.get("LITELLM_MASTER_KEY")
    if installed and "DATABASES" not in saved:
        sys.exit(
            "This deployment is from a version before 0.8, and cannot be upgraded. Nothing has"
            " changed. Install this version in another directory, and create the keys again."
        )
    if args.secrets_only:  # the development environment has everything, with a simulated provider
        new = missing(found, saved) | {
            name: generate(name) for name in ("IDP_CLIENT_SECRET",) if name not in saved
        }
        write_env(path, new, {}, found)
        print(f".env: {len(new)} secrets added.")
        return
    options = choose(args, saved, found)
    validate(options, args.directory, found)
    chosen = chosen_modules(found, options)
    calculated = calculate(options, saved, args.directory, chosen)
    logs = "logs" in calculated["COMPOSE_PROFILES"].split(",")
    write_release(args.directory, chosen, options["ENGINE"], logs=logs)
    new = missing(chosen, saved)
    values = saved | options | new | calculated
    paths = [args.directory / file_of(module) for module in chosen]
    calculated["CONFIG_HASH"] = config_hash(paths, values)
    # Apart, because people notice when these are created again.
    entry = r"caddyfile|start(-es)?|[\w-]+-(routes|sites)"
    calculated["CADDY_HASH"] = config_hash(paths, values, entry)
    if options["CERTIFICATE"] == "files":  # it only reads it when it starts
        changed = (args.directory / "certificates" / "tls.crt").stat().st_mtime_ns
        calculated["CADDY_HASH"] += f"-{changed:x}"
    calculated["CHAT_HASH"] = config_hash(paths, values, r"librechat(-heal)?")
    write_env(path, options | new | calculated, options, found)
    print("The configuration is ready, in .env.")


def missing(chosen: list[Module], saved: dict[str, str]) -> dict[str, str]:
    """The secrets of the modules that have not been generated yet."""
    needed = {name: prefix for module in chosen for name, prefix in module.secrets.items()}
    return {name: prefix + generate(name) for name, prefix in needed.items() if name not in saved}
