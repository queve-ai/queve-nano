"""What LibreChat and the proxy in front of it need, beside the container of the services (compose.yaml, profile chat;
docs/design/platform-adapter.md, 6). It runs once, before them:

    python -m services_container.chat_setup write <folder>
        librechat.yaml       the configuration of the chat of queve (config/chat/librechat.yaml), without what is not here, and with
                             the models that each project allows
        Caddyfile            the routes of the manifest of the chat, with the gate of federated.py before LibreChat
        cert.pem, key.pem    for the calls of LibreChat to the provider, which it only makes by HTTPS; the same while they last
    python -m services_container.chat_setup secrets
        its secrets, made now, as lines of the file of settings

It needs neither the database nor Django."""

from __future__ import annotations

import datetime
import json
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from queve_service.capabilities import manifest_of

import adapter

from . import chat_texts

# Where the image has config/chat/librechat.yaml and scripts/chat_template.py of the repository.
CHAT = Path(os.environ.get("CHAT_FILES") or Path(__file__).resolve().parents[1] / "chat")
PROXY = "proxy"                                 # the name of the proxy in the network of the chat
SECRETS = {"CHAT_CREDS_KEY": 32, "CHAT_CREDS_IV": 16, "CHAT_JWT_SECRET": 32, "CHAT_JWT_REFRESH_SECRET": 32, "CHAT_OIDC_SECRET": 32,
           "CHAT_OIDC_SESSION_SECRET": 32, "CHAT_GATEWAY_KEY": 32, "CHAT_DB_PASSWORD": 24, "MONGODB_ROOT_PASSWORD": 24}
OF_MONGODB = {"CHAT_DB_PASSWORD", "MONGODB_ROOT_PASSWORD"}     # not with a database that is already there, whose address has its user
ENTERS = "handle @chat_app {\n"                 # where the requests to LibreChat of a project come in, in the manifest of the chat

CADDYFILE = """\
{{
	admin off
	auto_https off
	servers {{
		trusted_proxies static private_ranges
	}}
}}

(replicas) {{
	lb_try_duration 5s
}}

# Who comes to LibreChat is looked at before (federated.py, gate).
(gate) {{
	forward_auth services:8000 {{
		uri /applications/chat/gate
		header_up X-Application-Uri {{http.request.orig_uri}}
	}}
}}

:8080 {{
	# Only for the networks of the container.
	@inside path /internal/* /v1/* /applications/* /work/*
	handle @inside {{
		respond 404
	}}
{routes}
	handle {{
		reverse_proxy services:8000 {{
			flush_interval -1
		}}
	}}
}}

https://{proxy}:8443 {{
	tls /chat/cert.pem /chat/key.pem
	handle /oauth/chat/* {{
		reverse_proxy services:8000 {{
			header_up Host {host}
		}}
	}}
	handle {{
		respond 404
	}}
}}
"""


def without_portal(routes: str) -> str:
    """The routes without what the proxy asks the portal of queve before LibreChat renews its session: here there is no portal, and
    the gate, before every request, already asks whose it is."""
    routes = re.sub(r"^([ \t]*)forward_auth [^\n]*\{portal_upstream\} \{\n.*?^\1\}\n", "", routes, flags=re.M | re.S)
    if "{portal_upstream}" in routes:
        raise SystemExit("the manifest of the chat has a route to the portal of queve, which is not here")
    return routes


def caddyfile(url: str) -> str:
    routes = without_portal("\n".join(route["caddy"] for route in manifest_of("chat")["route"]))
    if routes.count(ENTERS) != 1:
        raise SystemExit(f"the manifest of the chat has no «{ENTERS.strip()}», or more than one: the gate would not be before LibreChat")
    routes = routes.replace(ENTERS, f"{ENTERS}\timport gate\n").replace("{services_upstream}", "services:8000")
    # Where the network has another chat with that name, the one of this place has its own.
    routes = routes.replace("reverse_proxy chat:3080", f"reverse_proxy {os.environ.get('CHAT_HOST') or 'chat'}:3080")
    return CADDYFILE.format(routes="\n".join(f"\t{line}" if line else "" for line in routes.strip().splitlines()), proxy=PROXY,
                            host=urlsplit(url).netloc)


def librechat(environ) -> str:
    sys.path.insert(0, str(CHAT))
    import chat_template

    models = adapter.models_of(environ)
    features = {"agentplugins"} if "agentplugins" in environ.get("QUEVE_SERVICES", "").split(",") else set()
    days = environ.get("CHAT_RETENTION_DAYS", "").strip() or "90"
    found = yaml.safe_load(chat_template.render(
        (CHAT / "librechat.yaml").read_text(), features,
        {"__CHAT_MODELS__": json.dumps([models["chat"]]), "__CHAT_MODEL__": models["chat"], "__CHAT_TITLE_MODEL__": models["chat"],
         "__CHAT_REASONING_MODEL__": models.get("reasoning", ""), "__CHAT_RETENTION_DAYS__": days},
        chat_template.domains_of(environ.get("CONNECTOR_DOMAINS", ""))))
    interface, endpoints = found["interface"], found["endpoints"]
    interface["customWelcome"] = chat_texts.WELCOME
    interface["termsOfService"].update(modalTitle=chat_texts.TERMS_TITLE, modalContent=chat_texts.TERMS.format(days=days))
    # What there is no piece for here: the search in long documents (the RAG API), and the voice, which LibreChat asks without saying
    # for whom, so nobody would pay it.
    interface["fileSearch"] = False
    endpoints["agents"]["capabilities"].remove("file_search")
    found["speech"] = {"speechTab": {"speechToText": False, "textToSpeech": False}}
    # Those that the project of the person allows, asked each time (federated.models); the first one, only if that fails. The titles, with
    # the model of the conversation: another one might not be allowed.
    endpoints["custom"][0]["models"]["fetch"], endpoints["custom"][0]["titleModel"] = True, "current_model"
    # A person without budget knows at once.
    endpoints["custom"][0]["addParams"] = {"maxRetries": 0}
    said = {"chat": (chat_texts.CHAT_LABEL, chat_texts.CHAT_WITH_SKILLS if features else chat_texts.CHAT),
            "chat-reasoning": (chat_texts.REASONING_LABEL, chat_texts.REASONING)}
    found["modelSpecs"]["list"] = [{**spec, **dict(zip(("label", "description"), said[spec["name"]]))}
                                   for spec in found["modelSpecs"]["list"] if spec["preset"]["model"]]
    return yaml.safe_dump(found, allow_unicode=True, sort_keys=False)


def certificate(folder: Path) -> None:
    """Of the proxy inside the network, made by itself: LibreChat trusts only this one."""
    now, kept = datetime.datetime.now(datetime.UTC), folder / "cert.pem"
    if kept.exists() and x509.load_pem_x509_certificate(kept.read_bytes()).not_valid_after_utc > now + datetime.timedelta(days=365):
        return
    key, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, PROXY)])
    made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(PROXY)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True).sign(key, hashes.SHA256()))
    (folder / "key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    kept.write_bytes(made.public_bytes(serialization.Encoding.PEM))


def write(folder: Path, environ) -> None:
    url = environ["SERVICES_URL"].rstrip("/")
    if not url.startswith("https://"):
        raise SystemExit("the chat needs SERVICES_URL with https: LibreChat keeps its session only there")
    if "chat" not in environ.get("QUEVE_SERVICES", "").split(","):
        raise SystemExit("the profile chat needs the service chat in SERVICES_IN_IMAGE and in QUEVE_SERVICES")
    given = "@" in environ.get("CHAT_MONGO_URI", "")
    if missing := [name for name in SECRETS if not environ.get(name) and not (given and name in OF_MONGODB)]:
        raise SystemExit(f"{', '.join(missing)}: missing. python -m services_container.chat_setup secrets makes them")
    (folder / "Caddyfile").write_text(caddyfile(url))
    (folder / "librechat.yaml").write_text(librechat(environ))
    certificate(folder)


def main() -> None:
    match sys.argv[1:]:
        case ["secrets"]:
            print("\n".join(f"{name}={secrets.token_hex(length)}" for name, length in SECRETS.items()))
        case ["write", folder]:
            write(Path(folder), os.environ)
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
