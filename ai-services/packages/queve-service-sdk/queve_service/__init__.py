"""The SDK of the AI services of queve (docs/service-development-guide.md, 13; docs/design/software-architecture.md,
2.18; the contract in config/api/): a service is a client of the public API of queve. Every service uses it, and only
it. It needs Django, httpx and queve-common (requirements.txt), never the code of the portal; its standalone mode, to
run a service and test it alone, is apart (standalone/).

Three pieces, and the capabilities that a service declares:

- **the context of a request** (context.py): one call to POST /internal/v1/context per request that reaches the
  service, kept for the time that the answer says (Cache-Control, at most 60 s) and forgotten earlier by the events
  that change it: who calls, their project, what they may in it, how they came, the details of the audit and the
  delegated token to use the public API on their behalf;
- **a client of the public API** (client.py): /api/queve/v1 and /api/openai/v1, on behalf of the person (the delegated
  token of the context) or of the process (its credential), with the queries in bulk and a short cache of what changes
  little, forgotten by the events (CACHE); and the keys of the data in the process (datakeys.py), to encrypt and decrypt
  the sealed columns here, with the format of the Governance («qvk1:…»);
- **the receiver of the calls back** (hooks.py): what queve asks the service (queve-hooks-v1.yaml), with the credential
  of the process, the signature of the events and the idempotency of X-Queve-Delivery;
- **the capabilities** (capabilities.py): the optional parts of the contract, those that the manifest declares and those
  that the platform has.

Everything goes by HTTP (connection.py), to queve or to its double (double.py), which simulates the public API and the
minimum internal one: the same service runs alone, in its tests, against a real queve and in queve. The pieces that need
Django (the service, Service, with its routes and the views of its receiver) are in web.py; the rest is plain Python
with httpx. One hierarchy of errors (errors.py: QueveError, Refused, Unavailable). The plugin of pytest (testing.py)
gives the double of queve to the tests of a service: the fixture `queve`.
"""

from __future__ import annotations

# The version of the contract that this SDK speaks (x-queve-contract of the documents of config/api/).
CONTRACT = "1.2"
# The permissions of what every member reads and of what an active member does in a project (projects/tokens.py,
# MEMBER_SCOPE and ACT_SCOPE).
MEMBER = "projects:member"
ACT = "projects:act"

from .connection import Connection  # noqa: E402
from .context import Context, Effective, Permissions, Person, Project  # noqa: E402
from .errors import QueveError, Refused, Unavailable  # noqa: E402

__all__ = ["ACT", "CONTRACT", "MEMBER", "Connection", "Context", "Effective", "Permissions", "Person", "Project",
           "QueveError", "Refused", "Service", "Unavailable"]


def __getattr__(name: str):
    """Service, which needs Django (web.py), only when it is asked."""
    if name == "Service":
        from .web import Service

        return Service
    raise AttributeError(name)
