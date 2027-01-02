"""The log of the processes of the image of the portal (the portal and those that run the services) in JSON, with the identifier of each request and the version deployed
(docs/design/error-monitoring.md, 4.1).

The proxy gives every request an identifier (X-Request-Id, which it generates itself and returns in the
answer); the middleware of queve_common.requests keeps it in a context variable while the request lasts, and
every line of the log carries it, so that an error that a person reports with its code is found in the logs
(Loki) and in the error tracker (GlitchTip). The periodic tasks and the commands have no request: "-".
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
from datetime import datetime, timezone

request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")


def current_request_id() -> str:
    return request_id.get()


class RequestFilter(logging.Filter):
    """Puts the identifier of the request and the version on every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get() or "-"
        record.release = os.environ.get("QUEVE_RELEASE", "") or "unknown"
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line: time, level, module, message, request, version and, if any, the
    exception. Loki reads it with "| json" (docs/design/error-monitoring.md, 4.6)."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "release": getattr(record, "release", ""),
        }
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)
