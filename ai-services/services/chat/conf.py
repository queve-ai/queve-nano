"""The settings and the secrets of the chat ([[setting]] of its manifest; docs/service-development-guide.md, 13.7): the
value of the environment of the process, or that of its manifest. Those of the platform that it reads (the limit of the
skills of a member, the retention of who left a project and of the logs, the public address) are of the settings of the
process, as for agentplugins.
"""

from __future__ import annotations


def _value(name: str) -> str:
    from .sdk import service

    return service.setting(name)


def internal_url() -> str:
    """Where LibreChat is, inside the network (its API, and its agents API)."""
    return _value("CHAT_INTERNAL_URL").rstrip("/")


def jwt_secret() -> str:
    """The secret with which LibreChat signs its credentials (the chat signs those of its users with it)."""
    return _value("CHAT_JWT_SECRET")


def mongo_uri() -> str:
    return _value("CHAT_MONGO_URI")


def db_password() -> str:
    return _value("CHAT_DB_PASSWORD")


DB_USER = "librechat"            # the user of the chat in its database (config/mongodb/chat-db.sh)


def agents_idle_days() -> int:
    return int(_value("CHAT_AGENTS_IDLE_DAYS"))


def retention_days() -> int:
    return int(_value("CHAT_RETENTION_DAYS"))


def sync_repair_hours() -> int:
    return int(_value("CHAT_SYNC_REPAIR_HOURS"))
