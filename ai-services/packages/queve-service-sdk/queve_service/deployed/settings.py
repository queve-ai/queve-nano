"""The settings of Django of some services deployed apart from queve (docs/design/platform-adapter.md, 5): no session and
no accounts. What it adds to common.py:

    PLATFORM_URL         the platform that answers the contract: its internal API, its public one and its models
    PLATFORM_TOKEN       the credential of this process there
    SERVICE_SECRET_KEY   the SECRET_KEY of Django
    SERVICE_HOSTS        the names with which it is asked, separated by commas (this machine by default)
"""

import os

from .common import *  # noqa: F403
from .common import needed

SECRET_KEY = needed("SERVICE_SECRET_KEY")
ALLOWED_HOSTS = os.environ.get("SERVICE_HOSTS", "127.0.0.1,localhost").split(",")
ROOT_URLCONF = "queve_service.deployed.urls"

# The connection of the SDK (queve_service.web), as in the services host.
GOVERNANCE_URL = needed("PLATFORM_URL").rstrip("/")
QUEVE_OPENAI_URL = f"{GOVERNANCE_URL}/api/openai/v1"
PROCESS_TOKEN = needed("PLATFORM_TOKEN")
