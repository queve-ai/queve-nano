"""Create or complete the configuration of a deployment.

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
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

# What the image has for its release: see the Dockerfile.
SHARE = Path(sys.prefix) / "share" / "queve-nano"
WRITTEN = "`nano init` writes this file"
LOCAL_URL = "https://127.0.0.1:8443"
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


OPTIONS = {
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
    "SIGN_IN": Option(
        "accounts that you create in Keycloak, or the single sign-on of the organization",
        ("keycloak", "organization"),
        "keycloak",
    ),
    "IDP_ISSUER": Option("address (issuer) of the OpenID Connect provider of the organization"),
    "IDP_CLIENT_ID": Option("client registered in that provider", default="queve-nano"),
    "IDP_CLIENT_SECRET": Option("secret of that client"),
    "CHAT": Option("the web chat", ("yes", "no"), "yes"),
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
    "MANAGED_NODES": Option(
        "start engines on other machines from here, with Komodo",
        ("yes", "no"),
        "no",
    ),
    "LOGS": Option(
        "keep the logs of every service in one place, to search in them", ("yes", "no"), "no"
    ),
    "PERSONAL_BUDGET": Option("credits of each person for a week", default="5"),
    "ALERTS": Option(
        "how to send the alerts",
        ("email", "webhook", "slack", "teams", "discord", "googlechat"),
        "email",
    ),
    "ALERTS_TO": Option("who receives them, an email or the address of a webhook; empty is nobody"),
    "SMTP_HOST": Option("server that sends the emails, such as smtp.example.org:587"),
    "SMTP_FROM": Option("sender of the emails"),
    "SMTP_USER": Option("user of that server, if it asks for one"),
    "SMTP_PASSWORD": Option("password of that user"),
}

# The other users of the machine can see the parameters, so these are asked for.
PRIVATE = {
    "IDP_CLIENT_SECRET": "Secret of the client",
    "SMTP_PASSWORD": "Password of the email server",
}

# Small, open-source and fast enough: with a GPU, and without it.
TRIAL_MODELS = {
    "yes": ("unsloth/granite-4.0-micro-GGUF:Q4_K_M", "granite-4.0-micro"),
    "no": ("unsloth/granite-4.0-350m-GGUF:Q4_K_M", "granite-4.0-350m"),
}
LLAMA_CPP_GPU = (
    "ghcr.io/ggml-org/llama.cpp:server-cuda-b13642"
    "@sha256:e9f4ea45636bff0fee09f1f922ad8fdf8a23ed89ceb473ef3621a133cde1912c"
)

# Changing LITELLM_SALT_KEY makes the credentials stored by LiteLLM unreadable.
SECRETS = {
    "CHAT_API_KEY": "sk-",
    "CHAT_CLIENT_SECRET": "",
    "CHAT_CREDS_IV": "",
    "CHAT_CREDS_KEY": "",
    "CHAT_DB_PASSWORD": "",
    "CHAT_JWT_REFRESH_SECRET": "",
    "CHAT_JWT_SECRET": "",
    "CHAT_PERSON_SECRET": "",
    "CHAT_SESSION_SECRET": "",
    "DEV_USER_PASSWORD": "",
    "ENGINE_API_KEY": "sk-",
    "GRAFANA_CLIENT_SECRET": "",
    "KEYCLOAK_ADMIN_PASSWORD": "",
    "KEYCLOAK_DB_PASSWORD": "",
    "KOMODO_ADMIN_PASSWORD": "",
    "KOMODO_DB_PASSWORD": "",
    "KOMODO_ENCRYPTION_KEY": "",
    "KOMODO_JWT_SECRET": "",
    "KOMODO_PRIVATE_KEY": "",
    "LITELLM_MASTER_KEY": "sk-",
    "LITELLM_SALT_KEY": "sk-",
    "NANO_BATCH_TOKEN": "",
    "NANO_CLIENT_SECRET": "",
    "NANO_DB_PASSWORD": "",
    "NANO_ENCRYPTION_KEY": "",
    "POSTGRES_PASSWORD": "",
}
# The chat encrypts with AES-256-CBC, whose initialization vector has 16 bytes.
# Komodo uses the 32 characters of its private key as they are.
BYTES = {"CHAT_CREDS_IV": 16, "KOMODO_PRIVATE_KEY": 16}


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
    "SITE_ADDRESS",
    "SITE_HOST",
    "HTTPS_PORT",
    "TLS",
    "SETUP",
    "COMPOSE_PROFILES",
    "COMPOSE_FILE",
    "COMPOSE_PROJECT_NAME",
    "CONFIG_HASH",
    "CADDY_HASH",
    "CHAT_HASH",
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
    for name, option in OPTIONS.items():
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


def choose(args: argparse.Namespace, saved: dict[str, str]) -> dict[str, str]:
    """The options: the ones of the parameters, the saved ones or the default ones."""
    parameters = {name: getattr(args, name.lower(), None) for name in OPTIONS}
    given = {name: value for name, value in parameters.items() if value is not None}
    different = [name for name in given if name in saved and saved[name] != given[name]]
    if different:
        sys.exit(f"Already configured: {', '.join(different)}. To change it, edit the .env file.")
    chosen = {name: saved[name] for name in OPTIONS if name in saved} | given
    if not chosen.get("DEPLOYMENT"):
        sys.exit("Missing: --deployment trial, or --deployment production.")
    trial = chosen["DEPLOYMENT"] == "trial"
    defaults = {name: option.default for name, option in OPTIONS.items()}
    defaults |= {"BIND_ADDRESS": LOOPBACK if trial else "0.0.0.0"}  # noqa: S104 - its default
    if trial:
        model, name = TRIAL_MODELS[chosen.get("ENGINE_GPU", "no")]
        defaults |= {"BASE_URL": LOCAL_URL, "ENGINE": "llama-cpp", "ENGINE_GPU": "no"}
        defaults |= {"MODEL": model, "MODEL_NAME": name}
    if "IDP_ISSUER" in given:
        defaults["SIGN_IN"] = "organization"
    if "CERTIFICATE_EMAIL" in given:
        defaults["CERTIFICATE"] = "letsencrypt"
    options: dict[str, str] = defaults | chosen
    needed = {
        "IDP_CLIENT_SECRET": options["SIGN_IN"] == "organization",
        "SMTP_PASSWORD": options["SMTP_USER"],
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


def validate(options: dict[str, str], directory: Path) -> None:
    """Leave everything as it was if an option is wrong."""
    for name, option in OPTIONS.items():
        if option.values and options[name] not in option.values:
            sys.exit(f"{name} must be one of: {', '.join(option.values)}.")
    needs(options, "BASE_URL", "BIND_ADDRESS")
    url = urlsplit(options["BASE_URL"])
    if url.scheme != "https" or not url.hostname or url.path or url.query:
        sys.exit("BASE_URL must be like https://ai.example.org, without a path.")
    for name in ("PERSONAL_BUDGET", "MODEL_INPUT_PRICE", "MODEL_OUTPUT_PRICE"):
        if not re.fullmatch(r"\d+(\.\d+)?", options[name]):
            sys.exit(f"{name} must be a number.")
    validate_engine(options)
    validate_trial(options)
    validate_certificate(options, directory)
    validate_provider(options)
    validate_alerts(options)


def validate_alerts(options: dict[str, str]) -> None:
    if not options["ALERTS_TO"]:
        return
    if options["ALERTS"] == "email":
        needs(options, "SMTP_HOST", "SMTP_FROM")
        if options["SMTP_USER"]:
            needs(options, "SMTP_PASSWORD")
    if (options["ALERTS"] == "email") == ("://" in options["ALERTS_TO"]):
        sys.exit("ALERTS_TO must be an email address, or the address of a webhook, as ALERTS says.")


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
        if options["SIGN_IN"] != "keycloak":
            sys.exit("SIGN_IN: a trial has its own people, in Keycloak.")


def validate_certificate(options: dict[str, str], directory: Path) -> None:
    if options["CERTIFICATE"] == "letsencrypt":
        needs(options, "CERTIFICATE_EMAIL")
    if options["CERTIFICATE"] == "files":
        for name in ("tls.crt", "tls.key"):
            if not (directory / "certificates" / name).is_file():
                sys.exit(f"CERTIFICATE: certificates/{name} is missing, next to .env.")


def validate_provider(options: dict[str, str]) -> None:
    if options["SIGN_IN"] == "organization":
        needs(options, "IDP_ISSUER", "IDP_CLIENT_ID", "IDP_CLIENT_SECRET")
        if not options["IDP_ISSUER"].startswith("https://"):
            sys.exit("IDP_ISSUER must start with https://.")


def provider(options: dict[str, str], saved: dict[str, str]) -> dict[str, str]:
    """The addresses of the provider, which are only asked when it changes."""
    names = [name for name in CALCULATED if name.startswith("IDP_")]
    if options["SIGN_IN"] == "keycloak":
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


def compose_files(options: dict[str, str], directory: Path) -> str:
    chosen = {
        "compose.yaml": True,
        "engine.yaml": options["ENGINE"] != "none",
        # Compose only looks for it by itself without this list.
        "compose.override.yaml": (directory / "compose.override.yaml").exists(),
    }
    return ":".join(name for name, present in chosen.items() if present)


def calculate(options: dict[str, str], saved: dict[str, str], directory: Path) -> dict[str, str]:
    url = urlsplit(options["BASE_URL"])
    trial = options["DEPLOYMENT"] == "trial"
    certificates = {
        "internal": "internal",
        "letsencrypt": options["CERTIFICATE_EMAIL"],
        "files": "/certificates/tls.crt /certificates/tls.key",
    }
    return {
        "SITE_ADDRESS": f"https://{url.hostname}",
        "SITE_HOST": url.hostname or "",
        "HTTPS_PORT": str(url.port or 443),
        "TLS": certificates[options["CERTIFICATE"]],
        "SETUP": "trial" if trial else "external",
        "COMPOSE_PROFILES": ",".join(
            profile
            for option, profile in (
                ("CHAT", "chat"),
                ("LOGS", "logs"),
                ("MANAGED_NODES", "managed-nodes"),
            )
            if options[option] == "yes"
        ),
        "COMPOSE_FILE": compose_files(options, directory),
        # The recipe of the engine has another one.
        "COMPOSE_PROJECT_NAME": saved.get("COMPOSE_PROJECT_NAME") or "queve-nano",
        **engine(options, saved),
        **provider(options, saved),
    }


def described(options: dict[str, str]) -> str:
    text = HEADER
    for name, option in OPTIONS.items():
        values = f"{' | '.join(option.values)}: " if option.values else ""
        text += f"\n# {values}{option.help}\n{name}={options[name]}\n"
    return text


def write_env(path: Path, values: dict[str, str], options: dict[str, str]) -> None:
    """Keep the lines of the person, with their comments and other options."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if options and "DEPLOYMENT" not in read(path):
        old = "|".join((*OPTIONS, *CALCULATED))
        text = re.sub(rf"(?m)^({old})=.*\n?", "", text)
        text = f"{described(options)}\n{text or GENERATED}"
    if text and not text.endswith("\n"):
        text += "\n"
    for name, value in values.items():
        line = f"{name}={value}"
        text, found = re.subn(rf"(?m)^{name}=.*$", lambda _, line=line: line, text)  # type: ignore[misc]
        text += "" if found else f"{line}\n"
    new = path.with_name(".env.new")
    new.touch(mode=0o600)
    new.write_text(text, encoding="utf-8")
    new.replace(path)


def write_release(directory: Path, engine_name: str, *, logs: bool) -> None:
    """Each file is replaced at once, because the script can be the one that is running."""
    compose = directory / "compose.yaml"
    if compose.exists() and WRITTEN not in compose.read_text(encoding="utf-8"):
        sys.exit(f"{compose} is from something else. Use another directory.")
    (directory / "certificates").mkdir(exist_ok=True)
    files = [("compose.yaml", "compose.yaml", 0o644), ("queve-nano", "queve-nano", 0o755)]
    if engine_name != "none":
        files.append((f"engines/{engine_name}/compose.yaml", "engine.yaml", 0o644))
    for source, name, mode in files:
        new = directory / f".{name}.new"
        text = (SHARE / source).read_text(encoding="utf-8")
        new.write_text(text.replace(LOCAL, SYSLOG) if logs else text, encoding="utf-8")
        new.chmod(mode)
        new.replace(directory / name)


def config_hash(directory: Path, values: dict[str, str], name: str = "") -> str:
    """Of the files that the Compose file has inside, or of one, with the values that they use."""
    files = (directory / "compose.yaml").read_text(encoding="utf-8").partition("\nconfigs:\n")[2]
    if name:
        files = re.split(r"\n(?=  \S)", files.partition(f"  {name}:\n")[2])[0]
    used = sorted(set(re.findall(r"\$\{(\w+)", files)))
    text = json.dumps([files, [values.get(name) for name in used]])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def run(args: argparse.Namespace) -> None:
    path = args.directory / ".env"
    saved = read(path)
    options: dict[str, str] = {}
    calculated: dict[str, str] = {}
    if not args.secrets_only:
        options = choose(args, saved)
        validate(options, args.directory)
        calculated = calculate(options, saved, args.directory)
        write_release(args.directory, options["ENGINE"], logs=options["LOGS"] == "yes")
    generated = SECRETS
    if args.secrets_only:  # there, the provider is simulated
        generated = SECRETS | {"IDP_CLIENT_SECRET": ""}
    new = {name: prefix + generate(name) for name, prefix in generated.items() if name not in saved}
    if not args.secrets_only:
        values = saved | options | new | calculated
        calculated["CONFIG_HASH"] = config_hash(args.directory, values)
        # Apart, because people notice when these are created again.
        calculated["CADDY_HASH"] = config_hash(args.directory, values, "caddyfile")
        calculated["CHAT_HASH"] = config_hash(args.directory, values, "librechat")
    write_env(path, options | new | calculated, options)
    if args.secrets_only:
        print(f".env: {len(new)} secrets added.")
        return
    print("The configuration is ready, in .env.")
    if options["DEPLOYMENT"] == "trial":
        print("Sign in as alice or bob, with the password DEV_USER_PASSWORD of .env")
