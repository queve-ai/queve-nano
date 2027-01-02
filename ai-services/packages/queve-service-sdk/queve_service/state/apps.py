import logging
import os
import sys

from django.apps import AppConfig

log = logging.getLogger("queve_service.outbox")

# Every how many seconds the process sends what waits in the table of the outbox (also a few seconds after it starts);
# 0, never by itself (QUEVE_OUTBOX_SECONDS; the tests send it themselves).
SECONDS = int(os.environ.get("QUEVE_OUTBOX_SECONDS", "60"))
FIRST = 5


class StateConfig(AppConfig):
    name = "queve_service.state"
    label = "queve_sdk"
    verbose_name = "What the SDK keeps"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # The manifests of the services that this process runs (alone, or the services host): one that asks a contract
        # or a capability that this SDK does not have stops the start (queve_service.capabilities, check).
        from django.conf import settings

        from queve_service import capabilities

        capabilities.check(getattr(settings, "HOSTED_SERVICES", []))
        if SECONDS > 0 and "pytest" not in sys.modules and not _managing():
            start(FIRST)


def _managing() -> bool:
    """A command of manage.py other than the server (migrate, a shell): it sends nothing by itself."""
    return len(sys.argv) > 1 and sys.argv[0].endswith("manage.py") and sys.argv[1] not in ("runserver",)


def start(wait: float) -> None:
    """What waits, sent in the background after `wait` seconds, and again every SECONDS (outbox.flush_all): a pass of
    the outbox (outbox.later), with its connections closed when it ends and none once the process is ending."""
    from .. import outbox

    def run():
        try:
            outbox.flush_all()
        except Exception:  # noqa: BLE001 - the next time
            log.exception("the outbox could not be sent")
        start(SECONDS)

    outbox.later(wait, run, "queve-outbox-every")
