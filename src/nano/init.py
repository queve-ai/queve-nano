"""Create or complete the configuration of a deployment.

The options and the secrets are in .env, and compose.yaml points to the release.
"""

import argparse
import getpass
import json
import os
import secrets
import sys
import urllib.request
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

COMPOSE = "oci://docker.io/queveai/queve-nano-compose"
LOCAL_URL = "https://127.0.0.1:8443"
LOOPBACK = "127.0.0.1"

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
    "IDP_CLIENT_SECRET": "",
    "KEYCLOAK_ADMIN_PASSWORD": "",
    "KEYCLOAK_DB_PASSWORD": "",
    "LITELLM_MASTER_KEY": "sk-",
    "LITELLM_SALT_KEY": "sk-",
    "NANO_BATCH_TOKEN": "",
    "NANO_CLIENT_SECRET": "",
    "NANO_DB_PASSWORD": "",
    "NANO_ENCRYPTION_KEY": "",
    "POSTGRES_PASSWORD": "",
}
# The chat encrypts with AES-256-CBC, whose initialization vector has 16 bytes.
BYTES = {"CHAT_CREDS_IV": 16}


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--directory", type=Path, default=Path(), help="where the .env file is")
    parser.add_argument("--base-url", help=f"address of the platform (default: {LOCAL_URL})")
    parser.add_argument("--bind", help=f"address where it listens (default: {LOOPBACK})")
    parser.add_argument("--tls-email", help="get a certificate from Let's Encrypt with this email")
    parser.add_argument(
        "--idp-issuer",
        help="OpenID Connect issuer of the organization; without it, a trial with two test people",
    )
    parser.add_argument(
        "--idp-client-id",
        help="client registered in it; its secret is asked for, or read from"
        " the variable IDP_CLIENT_SECRET",
    )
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
    return {name.strip(): value for name, value in pairs}


def address(base_url: str) -> dict[str, str]:
    url = urlsplit(base_url.rstrip("/"))
    if url.scheme != "https" or not url.hostname or url.path or url.query:
        sys.exit("--base-url must be like https://ai.example.org, without a path.")
    return {
        "BASE_URL": f"https://{url.netloc}",
        "SITE_ADDRESS": f"https://{url.hostname}",
        "HTTPS_PORT": str(url.port or 443),
    }


def trial_provider(base_url: str) -> dict[str, str]:
    """The provider is another realm of Keycloak, with two test people."""
    public = f"{base_url}/auth/realms/organization"
    internal = "http://127.0.0.1:8080/auth/realms/organization/protocol/openid-connect"
    return {
        "SETUP": "trial",
        "COMPOSE_PROFILES": "trial",
        "TRIAL_REALM": "import",
        "IDP_ISSUER": public,
        "IDP_AUTHORIZATION_URL": f"{public}/protocol/openid-connect/auth",
        "IDP_LOGOUT_URL": f"{public}/protocol/openid-connect/logout",
        "IDP_TOKEN_URL": f"{internal}/token",
        "IDP_JWKS_URL": f"{internal}/certs",
        "IDP_CLIENT_ID": "queve-nano",
    }


def external_provider(issuer: str, client_id: str | None) -> dict[str, str]:
    if not client_id or not issuer.startswith("https://"):
        sys.exit("--idp-issuer must start with https:// and needs --idp-client-id.")
    document = json.loads(fetch(f"{issuer.rstrip('/')}/.well-known/openid-configuration"))
    secret = os.environ.get("IDP_CLIENT_SECRET") or getpass.getpass("Secret of the client: ")
    return {
        "SETUP": "external",
        "COMPOSE_PROFILES": "",
        "TRIAL_REALM": "unused",
        "IDP_ISSUER": document["issuer"],
        "IDP_AUTHORIZATION_URL": document["authorization_endpoint"],
        "IDP_LOGOUT_URL": document.get("end_session_endpoint", ""),
        "IDP_TOKEN_URL": document["token_endpoint"],
        "IDP_JWKS_URL": document["jwks_uri"],
        "IDP_CLIENT_ID": client_id,
        "IDP_CLIENT_SECRET": secret,
    }


def options(args: argparse.Namespace, saved: dict[str, str]) -> dict[str, str]:
    """The values that the person has chosen, or their defaults."""
    given: dict[str, str] = {}
    if args.base_url:
        given |= address(args.base_url)
    if args.bind:
        given["BIND_ADDRESS"] = args.bind
    if args.tls_email:
        given["TLS"] = args.tls_email
    if args.idp_issuer:
        given |= external_provider(args.idp_issuer, args.idp_client_id)
    different = [name for name in given if name in saved and saved[name] != given[name]]
    if different:
        sys.exit(f"Already configured: {', '.join(different)}. To change it, edit the .env file.")

    values = address(LOCAL_URL) | {"BIND_ADDRESS": LOOPBACK, "TLS": "internal"} | given | saved
    if "SETUP" not in values:
        values = trial_provider(values["BASE_URL"]) | values
    if values["SETUP"] == "trial" and values["BIND_ADDRESS"] != LOOPBACK:
        sys.exit("The trial has test people, so it only listens on 127.0.0.1. Use --idp-issuer.")
    return values


def write_compose(path: Path) -> None:
    """Point to the published release. With COMPOSE_FILE, `docker compose exec` fails."""
    if path.exists() and COMPOSE not in path.read_text(encoding="utf-8"):
        sys.exit(f"{path} is from something else. Use another directory.")
    release = os.environ.get("NANO_RELEASE") or version("nano")
    text = f"# `nano init` writes this file.\nname: queve-nano\ninclude:\n  - {COMPOSE}:{release}\n"
    path.write_text(text, encoding="utf-8")


def run(args: argparse.Namespace) -> None:
    path = args.directory / ".env"
    saved = read(path)
    values: dict[str, str] = {}
    if not args.secrets_only:
        values = options(args, saved)
        write_compose(args.directory / "compose.yaml")
    for name, prefix in SECRETS.items():
        values.setdefault(name, prefix + secrets.token_hex(BYTES.get(name, 32)))

    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    added = {name: value for name, value in values.items() if name not in saved}
    text += "".join(f"{name}={value}\n" for name, value in added.items())
    path.touch(mode=0o600)
    path.write_text(text, encoding="utf-8")

    print(f".env: {len(added)} values added, {len(saved)} kept.")
    if not args.secrets_only:
        print("Start or upgrade the platform with: docker compose up --detach --wait")
        print(f"Then open {values['BASE_URL']}")
        if values["SETUP"] == "trial":
            print("Sign in as alice or bob, with the password DEV_USER_PASSWORD of .env")
