"""The tunnel of the services (docs/design/service-link.md): what both of its ends and queve agree on, with the
standard library only, so that whoever only needs an address or a name (the resolver of destinations, the scripts)
imports it without the HTTP/2 of the protocol (queve_common.link.protocol, which needs h2).

- **The link** (service-link, a piece of queve) receives at CONNECT_PATH, through the proxy, the WebSocket that the
  listener of a service opens, and serves inside the network of the deployment base(<service>): whatever arrives
  there goes down the tunnel.
- **The listener** (queve_service.link, in the SDK) opens it with its credential and passes what comes down to the
  process of the service, which does not change.
- **A runner** (worker/agent/runner/tunnel.py) opens the same tunnel for the engines of its loads: runner_base(…).
- **The way back** (docs/design/service-link.md, 4.6): what the service asks of queve goes by HTTPS to
  BACK_PREFIX + <the path it would ask inside queve>, with the same credential (CREDENTIAL_HEADER); the link passes it
  only to the APIs that back_route() allows, with the credential of the process of the service.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass

# Where the listener connects, under the public address of queve (the proxy sends /link/v1/ to the link).
CONNECT_PATH = "/link/v1/connect"
# The subprotocol of the WebSocket: HTTP/2 with the roles reversed (the link is the client, the listener the server).
SUBPROTOCOL = "queve-link.h2"
# The headers of the connection: the name of the service and an identifier of the tunnel, for the logs; the credential
# goes in Authorization (Bearer).
SERVICE_HEADER = "X-Queve-Link-Service"
TUNNEL_HEADER = "X-Queve-Link-Tunnel"
# The digest of the manifest with which the listener runs its service (manifest_digest), if it says it: a tunnel of a version
# whose manifest was replaced is not opened again (docs/design/service-link.md, 5).
MANIFEST_HEADER = "X-Queve-Link-Manifest"
# What a credential of enrolment starts with (portal/projects/enrolments.py): the Governance says what it opens.
ENROLMENT_PREFIX = "qreg-"
# The address of the link inside the network of the deployment, and the prefix under which it serves each service.
URL = os.environ.get("SERVICE_LINK_URL", "http://service-link:8000").rstrip("/")
SERVICE_PREFIX = "/s/"
# What the proxy says of each request that it sends there: how much the files of its route may take, in MB (max_body_mb of its
# [[route]], 0 without any; portal/config/proxy_routes.py), written over whatever the client sent. Who asks from inside does not
# say it, and the link asks the Governance.
FILES_HEADER = "X-Queve-Link-Files-Mb"
# The code of the answer when a service has no tunnel: a rejection, not a failure (docs/design/service-link.md,
# 4.1; config/metrics.py, REJECTION_CODES).
NOT_CONNECTED = "service_not_connected"

# The runners (docs/design/service-link.md, 4.7): the same tunnel, opened by a runner with its session as the credential and
# without a way back. Its name goes in its own header, and inside the network each of its loads is at
# RUNNER_PREFIX + <runner>/<load>/v1.
RUNNER_HEADER = "X-Queve-Link-Runner"
RUNNER_PREFIX = "/r/"
RUNNER_NOT_CONNECTED = "runner_not_connected"
# What the link asks a runner for itself, not for anybody that asks queve: to open its tunnel again before the link stops.
MOVE_PATH = "/.queve/move"

# The name of a service, as the manifests write it (SERVICE_NAME of portal/config/manifests.py): it goes in an address.
_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")


def valid_service(name: str) -> bool:
    return bool(_NAME.fullmatch(name or ""))


def base(service: str, url: str | None = None) -> str:
    """The address inside queve of a service behind the tunnel: what the resolver of destinations gives for the kind
    "link" (`upstream(service).base`); a request to base(service) + "/<path>" reaches the service at "/<path>"."""
    if not valid_service(service):
        raise ValueError(f"not the name of a service: {service!r}")
    return f"{(url or URL).rstrip('/')}{SERVICE_PREFIX}{service}"


_RUNNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,59}")
_LOAD = re.compile(r"[a-z0-9][a-z0-9._-]{0,99}")
# What is asked of an engine through the tunnel, and nothing else: an engine has routes of administration too, some of them
# under /v1/ (vLLM: /v1/load_lora_adapter, /sleep…).
RUNNER_ROUTES = {"GET": frozenset({"/metrics", "/v1/models"}),
                 "POST": frozenset(f"/v1/{p}" for p in (
                     "chat/completions", "completions", "responses", "messages", "embeddings", "rerank", "score",
                     "audio/transcriptions", "audio/translations", "audio/speech", "images/generations", "images/edits"))}


def valid_runner(name: str) -> bool:
    return bool(_RUNNER.fullmatch(name or ""))


def runner_base(runner: str, load: str, url: str | None = None) -> str:
    """The address inside queve of the engine of a load of a runner, as the gateway takes that of any server of models."""
    if not valid_runner(runner) or not _LOAD.fullmatch(load or ""):
        raise ValueError(f"not a load of a runner: {runner!r}, {load!r}")
    return f"{(url or URL).rstrip('/')}{RUNNER_PREFIX}{runner}/{load}/v1"


def runner_route(method: str, path: str) -> tuple[str, str] | None:
    """(the load, the path in its engine) of a request that goes down the tunnel of a runner as «/<load>/<path>», or None if
    it is not one of RUNNER_ROUTES. Both ends ask it: the link before sending it and the runner before obeying. The path is
    compared as it came: one with «..», encoded or with a query is none of them."""
    load, slash, rest = path.removeprefix("/").partition("/")
    if not path.startswith("/") or not slash or not _LOAD.fullmatch(load) or f"/{rest}" not in RUNNER_ROUTES.get(method, ()):
        return None
    return load, f"/{rest}"


def manifest_digest(manifest: dict) -> str:
    """The digest of a manifest, the table that its file gives, as the registry of the services keeps it."""
    return hashlib.sha256(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def dev_credential(secret: str, service: str) -> str:
    """The credential of development of a service in a deployment of development (cpu and sim; the authoriser "dev" of
    the link): `qlink-<HMAC-SHA256 of its name with the key of the slot>` (SERVICE_LINK_DEV_KEY), one per service, so
    that it opens the tunnel of that service only. Empty without the key. The registration credentials of
    docs/backlog/out-of-process-services.md (6.2) replace it in the other deployments."""
    if not valid_service(service):
        raise ValueError(f"not the name of a service: {service!r}")
    if not secret:
        return ""
    return "qlink-" + hmac.new(secret.encode(), b"queve-link:" + service.encode(), hashlib.sha256).hexdigest()


# -- The way back (docs/design/service-link.md, 4.6 and 2) ---------------------

# Under the public address of queve, what the service asks of queve: BACK_PREFIX + the path that it would ask inside the
# network (/internal/v1/context, /api/queve/v1/…, /api/openai/v1/…, /internal/<service>/v1/api/…). So that the address
# of queve for a service outside is https://<queve>/link/v1, as it is http://portal-internal:8000 inside.
BACK_PREFIX = "/link/v1"
# The credential of the way back: that of the tunnel, in its own header (Authorization is the delegated token of a
# person, or the key of the platform, which go on to queve as they came).
CREDENTIAL_HEADER = "X-Queve-Link-Credential"
# The internal API of the Governance for the services (config/api/queve-internal-v1.yaml): only these routes, never
# the rest of /internal/v1/ (the decisions and the usage of the door, its models), which are of the platform.
BACK_INTERNAL = ("context", "default-models", "data-keys", "events", "deletion", "identities", "identities/{identity}",
                 "audit", "files/{file}/content", "files/{file}/location")
# The kinds of destination of the way back.
GOVERNANCE, DOOR, PEER = "governance", "door", "peer"

# What a body may bring there: a file, a part of an upload, or neither ("").
FILE, PART = "file", "part"

_SEGMENT = r"[A-Za-z0-9._~%:@!$&'()*+,;=-]+"
_BACK = [
    (GOVERNANCE, re.compile(r"^/internal/v1/(?:" + "|".join(
        re.escape(p).replace(re.escape("{identity}"), _SEGMENT).replace(re.escape("{file}"), _SEGMENT)
        for p in BACK_INTERNAL) + r")$")),
    (GOVERNANCE, re.compile(r"^/api/queve/v1(?:/.*)?$")),
    # The files are of the format of OpenAI, but the core serves them (portal/web/roles.py), not the door.
    (GOVERNANCE, re.compile(r"^/api/openai/v1/(?:files|uploads)(?:/.*)?$")),
    (DOOR, re.compile(r"^/api/openai/v1(?:/.*)?$")),
    (PEER, re.compile(r"^/internal/(?P<service>[a-z][a-z0-9_]{0,62})/v1/api(?:/.*)?$")),
]
# The routes whose body may bring files, the same as in the proxy (file_limit of config/proxy/Caddyfile;
# portal/tests/test_service_link_group.py compares them). The rest, never: whatever the type of the body says.
_WITH_FILES = [
    (FILE, re.compile(r"^/api/openai/v1/(?:files|audio/transcriptions)$")),
    (PART, re.compile(r"^/api/openai/v1/uploads/[^/]+/parts$")),
    (FILE, re.compile(r"^/api/queve/v1/(?:(?:jobs|deferred)(?:/.*)?|content-credentials/verify)$")),
]
# What a path of the way back may not carry: a segment . or .., an encoded slash, dot or backslash, a backslash or an
# empty segment, which a server behind could read as another path than the one checked here.
_TRICKS = re.compile(r"(?:^|/)\.{1,2}(?:/|$)|%2f|%2e|%5c|\\|//", re.IGNORECASE)


@dataclass(frozen=True)
class BackRoute:
    """Where a request of the way back goes: the Governance (portal-internal), the door, or the API of another service
    (`service`, through portal-internal), the path there, and what files its body may bring (FILE, PART or "")."""
    kind: str
    path: str
    service: str = ""
    files: str = ""


def back_route(path: str) -> BackRoute | None:
    """The destination of a path of the way back (what comes after BACK_PREFIX, encoded as it came, without its query),
    or None: not an API that a service asks of queve."""
    if not path.startswith("/") or _TRICKS.search(path):
        return None
    for kind, pattern in _BACK:
        found = pattern.match(path)
        if found is None:
            continue
        files = next((what for what, brings in _WITH_FILES if brings.match(path)), "")
        if kind == DOOR:
            # The door serves the API compatible with OpenAI at /v1/ (the proxy takes /api/openai off the same way).
            return BackRoute(kind, path[len("/api/openai"):], files=files)
        return BackRoute(kind, path, found.groupdict().get("service") or "", files)
    return None
