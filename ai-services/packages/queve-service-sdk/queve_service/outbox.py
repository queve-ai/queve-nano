"""The outbox of the events of a service of the SDK (Service.emit; docs/service-development-guide.md, 13.4).

An event is written in the table of the outbox (state/models.py, PendingEvent, in the database of the service) in the transaction
of its change, and sent when it commits, in the background (soon: the request of the person does not wait for queve nor
for the lock of the outbox): what did not happen is never told, and what happened is never lost. If queve
does not take it then (it does not answer, 5xx, 429), the change is already done: the person does not see an error,
and the event waits in the table and goes again with the same id (queve takes an id once: POST /internal/v1/events),
in the background with growing waits, before each new event and, from any process of the service, a few seconds after
it starts and every minute (state/apps.py, flush_all). One that queve refuses (4xx: not declared, data that do not
follow the manifest) is a mistake of the service: it is said in the log, and goes.

Each pass in the background (the thread of the outbox, the waits after a failure, the task of each minute) runs in a
thread of its own with its own connection to the database, closed when the pass ends. As the process ends (atexit:
stop), no new pass starts, the one in course stops after the event it is sending, and the process waits for it, with a
limit (STOP_SECONDS): a thread cut in the middle of a query aborted the process at the end. What was not sent stays in
the table, for the next pass of any process.

The decision 9 of 12/12/2026 (docs/design/software-architecture.md, 2.12).
"""

from __future__ import annotations

import atexit
import logging
import sys
import threading
import time
import weakref
from dataclasses import dataclass

from .errors import QueveError, Unavailable

log = logging.getLogger("queve_service.outbox")

# The waits between two attempts in the background, in seconds: growing, then the last one for ever.
WAITS = (1, 2, 5, 15, 30, 60)
# After the commit, the event goes in a thread of the outbox, not in the request (soon); in the tests, at once, as they
# assume (and as the timers of state/apps.py, which do not run there).
BACKGROUND = "pytest" not in sys.modules
# How long the process waits, as it ends, for the passes of the outbox in course (stop).
STOP_SECONDS = 10

# The passes in the background of this process: their threads and the outboxes with a thread, to stop them as it ends.
_stopping = threading.Event()
_threads: set[threading.Thread] = set()
_outboxes: weakref.WeakSet = weakref.WeakSet()
_registry = threading.Lock()


def _close_connections() -> None:
    """Those of this thread (one of the outbox, outside the requests): not left open until the database closes them."""
    from django.db import connections

    try:
        connections.close_all()
    except Exception:  # noqa: BLE001 - as the errors of a pass (_attempt): in the log, in the thread
        log.exception("the connections of the outbox could not be closed")


def _attempt(function) -> None:
    """A pass in the background: an error is said in the log, in the thread (out of it, Python would write it after
    the thread was no longer waited for by stop, maybe while the process ends); what waits stays in the table."""
    try:
        function()
    except Exception:  # noqa: BLE001 - the next pass
        log.exception("the outbox could not be sent; what waits stays in the table")


class _Pass(threading.Timer):
    """A pass of the outbox after a wait, in a thread of its own: none if the process is ending, and its connections
    closed when it ends."""

    def run(self):
        try:
            super().run()
        finally:
            try:
                _close_connections()
            finally:
                with _registry:
                    _threads.discard(self)


def later(wait: float, function, name: str) -> threading.Timer | None:
    """`function` in the background after `wait` seconds, as a pass of the outbox (_Pass); none if the process is
    ending (stop)."""
    def guarded():
        if not _stopping.is_set():
            _attempt(function)

    timer = _Pass(wait, guarded)
    timer.name, timer.daemon = name, True     # daemon: one that does not end in time does not hold the process (stop)
    with _registry:
        if _stopping.is_set():
            return None
        _threads.add(timer)
    timer.start()
    return timer


def stop(timeout: float | None = None) -> bool:
    """As the process ends (atexit): no new pass, the planned ones cancelled, and those in course waited for, at most
    `timeout` seconds (STOP_SECONDS). What they did not send stays in the table. True if all ended."""
    _stopping.set()
    with _registry:
        threads, boxes = list(_threads), list(_outboxes)
    for box in boxes:
        box._wake.set()
    for thread in threads:
        if isinstance(thread, threading.Timer):
            thread.cancel()
    deadline = time.monotonic() + (STOP_SECONDS if timeout is None else timeout)
    for thread in threads:
        if thread is not threading.current_thread():
            thread.join(max(0.0, deadline - time.monotonic()))
    left = [t.name for t in threads if t.is_alive() and t is not threading.current_thread()]
    if left:
        log.warning("the process ends with passes of the outbox in course: %s; what they did not send waits in the "
                    "table", ", ".join(left))
    return not left


atexit.register(stop)


@dataclass(frozen=True)
class Pending:
    id: str
    type: str
    project: str | None
    data: dict


def _retryable(e: Exception) -> bool:
    """queve did not take it now (it does not answer, 5xx, 429): another attempt. A 4xx is a mistake
    of the service, and a 501, a platform without events (capabilities.py): never."""
    status = getattr(e, "status", 0)
    return isinstance(e, Unavailable) or not isinstance(e, QueveError) or (status >= 500 and status != 501) or status == 429


def _model():
    from .state.models import PendingEvent

    return PendingEvent


def database(service: str) -> str:
    """The database of the table of the outbox of a service: that of the service (its router, with the hint)."""
    from django.db import router

    return router.db_for_write(_model(), service=service)


def flush_all() -> int:
    """What waits of every service in the tables of this process, sent (as a process starts, and every minute)."""
    from django.db import connections, router

    from . import web

    taken = 0
    model = _model()
    for alias in connections:
        # A database without an engine is not one of this process: «default» of the services host, which has none of
        # the Governance (a query to it raises ImproperlyConfigured).
        if connections.settings[alias].get("ENGINE", "").endswith(".dummy"):
            continue
        if not router.allow_migrate_model(alias, model):
            continue
        for service in model.objects.using(alias).values_list("service", flat=True).distinct():
            # A process of the Governance sees these tables too, but the services host sends what is in them.
            if database(service) == alias and web.can_connect(service):
                taken += web.connection(service).outbox.flush()
    return taken


class Outbox:
    def __init__(self, connection):
        self.connection = connection
        self.db = database(connection.service)
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._attempt = 0
        self._wake = threading.Event()
        self._worker: threading.Thread | None = None
        self._starting = threading.Lock()

    def _rows(self):
        return _model().objects.using(self.db).filter(service=self.connection.service)

    def pending(self) -> list[Pending]:
        return [Pending(r.event_id, r.type, r.project, r.data) for r in self._rows()]

    def save(self, event: Pending) -> None:
        """In the transaction of the change (Service.emit)."""
        _model().objects.using(self.db).create(service=self.connection.service, event_id=event.id, type=event.type,
                                               project=event.project, data=event.data)

    def send(self, event: Pending) -> bool:
        """Kept and sent: those waiting first (in their order), then this one. Never raises."""
        self.save(event)
        self.flush()
        return not self._rows().filter(event_id=event.id).exists()

    def soon(self) -> None:
        """After the commit of the change (Service.emit): what waits, sent by the thread of the outbox, so that the
        request of the person does not wait for queve nor for the lock of another flush. If queve does not take it, it
        waits as always (_later, and the task of each minute of state/apps.py). Never raises."""
        if not BACKGROUND:
            self.flush()
            return
        self._wake.set()
        with self._starting:                               # one thread per outbox (not the lock of flush: never waits)
            if self._worker is None or not self._worker.is_alive():
                worker = threading.Thread(target=self._work, name=f"queve-outbox-{self.connection.service}",
                                          daemon=True)    # daemon: stop waits for it, with a limit
                with _registry:
                    if _stopping.is_set():                 # the process ends: it waits in the table
                        return
                    _threads.add(worker)
                    _outboxes.add(self)
                self._worker = worker
                worker.start()

    def _work(self) -> None:
        """The thread of the outbox: a flush each time it is woken, with its own connection to the database, closed
        after each one (a thread of its own, outside the requests); until the process ends (stop)."""
        try:
            while not _stopping.is_set():
                self._wake.wait()
                self._wake.clear()
                if _stopping.is_set():
                    return
                try:
                    _attempt(self.flush)
                finally:
                    _close_connections()
        finally:
            with _registry:
                _threads.discard(threading.current_thread())

    def flush(self) -> int:
        """Each one waiting, in its order, until queve does not take one; how many it took. Never raises."""
        taken = 0
        with self._lock:
            for event in self.pending():
                if _stopping.is_set() and threading.current_thread() is not threading.main_thread():
                    return taken                           # the process ends: the rest waits in the table
                try:
                    self.connection.emit(event.type, event.project, event.data, id=event.id)
                except Exception as e:  # noqa: BLE001 - after the commit nothing may reach the view
                    if _retryable(e):
                        log.warning("event %s %s (project %s) not taken by queve: %s; it waits in the outbox",
                                    event.type, event.id, event.project, e)
                        self._later()
                        return taken
                    log.error("event %s %s (project %s) refused by queve, not sent again: %s",
                              event.type, event.id, event.project, e)
                else:
                    taken += 1
                self._rows().filter(event_id=event.id).delete()
            self._attempt = 0
        return taken

    def _later(self) -> None:
        """Another attempt in the background, if none is planned (the attempt that failed, which plans it, is not)."""
        if self._timer is not None and self._timer.is_alive() and self._timer is not threading.current_thread():
            return
        wait = WAITS[min(self._attempt, len(WAITS) - 1)]
        self._attempt += 1
        self._timer = later(wait, self.flush, f"queve-outbox-{self.connection.service}-later")
