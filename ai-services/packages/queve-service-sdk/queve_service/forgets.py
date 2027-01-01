"""What an event makes forget, in every process of a service (config/api/queve-hooks-v1.yaml, /events; docs/service-
development-guide.md, 13): queve delivers each event once, to one process (the services host has several workers, and
two replicas during an update), but each process keeps its own cache (cache.py). The process that gets the event writes
it in the table of the forgotten events (state/models.py, ForgottenEvent, in the database of the service), and every
process reads what is new there before it uses what it kept, and forgets the same: one query by its index, which finds
nothing almost always.

    EVENTS                                          the events that make the SDK forget something (every service gets
                                                    them, whether it consumes them or not: x-queve-invalidated-by)
    shared = Shared(service)
    shared.write(event, project, person)            what this process forgot, for the others
    shared.catch_up(forget)                         what the others forgot, forgotten here too: forget(event,
                                                    project, person)

Without the table (a process without the database of the service), each process forgets only what it gets, and the
rest at the bound of each entry, as before.
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta

log = logging.getLogger("queve_service.forgets")

# How long a forgotten event is kept: longer than anything the SDK keeps (300 s, the keys of the data and the
# identities), so that a process that has not read for a while finds every event about what it may still keep.
KEEP_SECONDS = 600


def _events() -> tuple[str, ...]:
    from .client import CACHE
    from .context import EVENTS as CONTEXT
    from .datakeys import EVENTS as KEYS
    from .identities import EVENTS as IDENTITIES

    found = set(CONTEXT) | set(KEYS) | set(IDENTITIES)
    for _, events in CACHE.values():
        found |= set(events)
    return tuple(sorted(found))


# The events after which the SDK forgets something it keeps: queve delivers them to every service of the contract, also
# to one that does not consume them (projects/service_calls.py, events_of), so that no service has to consume an event only
# to keep its cache right. portal/tests/test_service_sdk_contract.py compares them with x-queve-invalidated-by.
EVENTS = _events()


class Shared:
    def __init__(self, service: str):
        self.service = service
        self._seen: int | None = None      # the last row read; None until the first read (the cache is empty then)
        self._mine: set[int] = set()       # the rows that this process wrote: already forgotten here
        self._lock = threading.Lock()

    def _rows(self):
        from .outbox import database
        from .state.models import ForgottenEvent

        return ForgottenEvent.objects.using(database(self.service)).filter(service=self.service)

    def write(self, event: str, project: str, person: str) -> None:
        """What this process forgot, for the others, and the rows too old to matter, deleted. A failure is written
        down: the others forget it at the bound of their entries."""
        from django.utils import timezone

        try:
            rows = self._rows()
            made = rows.model.objects.using(rows.db).create(service=self.service, event=event or "",
                                                            project=project or "", person=person or "")
            with self._lock:
                self._mine.add(made.pk)
            rows.filter(at__lt=timezone.now() - timedelta(seconds=KEEP_SECONDS)).delete()
        except Exception:  # noqa: BLE001 - the cache of the others ends at its bound
            log.warning("%s: the forgotten event %s could not be written for the other processes", self.service, event,
                        exc_info=True)

    def catch_up(self, forget) -> None:
        """What the other processes forgot since the last read, forgotten here too."""
        try:
            with self._lock:
                rows = self._rows()
                if self._seen is None:
                    self._seen = rows.order_by("-id").values_list("id", flat=True).first() or 0
                    return
                new = list(rows.filter(id__gt=self._seen).order_by("id")
                           .values_list("id", "event", "project", "person"))
                if new:
                    self._seen = new[-1][0]
                new = [row for row in new if row[0] not in self._mine]
                self._mine = {i for i in self._mine if i > self._seen}
        except Exception:  # noqa: BLE001 - without the table, what this process gets and the bounds
            log.debug("%s: the forgotten events could not be read", self.service, exc_info=True)
            return
        for _, event, project, person in new:
            forget(event, project, person)
