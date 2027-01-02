"""The key of each service in the gateway (docs/service-development-guide.md, 13.1): what it asks of the models without a
person (a hook, a periodic task), as the platform, which no project pays (Models with `platform`). Every installed
service has one, without listing it anywhere: `<SERVICE>_GATEWAY_KEY` if the deployment gives it (the documents, the
analysis, the web search of the chat), or else derived from the secret of the keys of the services
(QUEVE_SERVICE_KEYS_SECRET, which scripts/setup.sh makes) and the name of the service (derived). The Governance writes
the hash of the same key for each installed service (portal/projects/service_keys.py, ensure), so the door knows it. The
process that runs the service gets its key made, in its variable (scripts/features.py), and never the secret, from which
those of every service come out.

    variable(service) -> "<SERVICE>_GATEWAY_KEY"
    key_of(service, environ=None) -> its key, or "" (neither the variable nor the secret)
"""

from __future__ import annotations

import hashlib
import hmac
import os

SECRET = "QUEVE_SERVICE_KEYS_SECRET"


def variable(service: str) -> str:
    return service.upper().replace("-", "_") + "_GATEWAY_KEY"


def key_of(service: str, environ=None) -> str:
    environ = os.environ if environ is None else environ
    given = environ.get(variable(service), "")
    if given:
        return given
    return derived(environ.get(SECRET, ""), service)


def derived(secret: str, service: str) -> str:
    if not secret:
        return ""
    return "sk-" + hmac.new(secret.encode(), f"queve-service-key:{service}".encode(), hashlib.sha256).hexdigest()[:48]
