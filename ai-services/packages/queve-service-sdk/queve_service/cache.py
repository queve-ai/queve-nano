"""A short cache in the process, bounded by the contract and forgotten by the events (config/api/queve-internal-v1.yaml,
«The cache has the limits of the contract»): each entry keeps its value until its time ends, and with the project and the
people it is about, so that an event of them forgets it at once.

    cache.get(key) -> value | MISSING             what the other processes forgot first (Cache(refresh=…): forgets.py)
    cache.put(key, value, seconds, projects=(…), people=(…), events=(…))   events None: any of theirs
    cache.forget(event, project="", person="")     what an event of that project or person changes
    cache.clear()
"""

from __future__ import annotations

import threading
import time

MISSING = object()


class Cache:
    def __init__(self, clock=time.monotonic, refresh=None):
        self._clock = clock
        # Called before each read, out of the lock: what the other processes forgot (forgets.py), forgotten here.
        self._refresh = refresh
        self._lock = threading.Lock()
        # key -> (value, until, projects, people, events)
        self._items: dict = {}

    def get(self, key):
        if self._refresh is not None:
            self._refresh()
        with self._lock:
            found = self._items.get(key)
            if found is None:
                return MISSING
            if found[1] <= self._clock():
                del self._items[key]
                return MISSING
            return found[0]

    def put(self, key, value, seconds: float, *, projects=(), people=(), events=None) -> None:
        if seconds <= 0:
            return
        with self._lock:
            self._items[key] = (value, self._clock() + seconds, frozenset(p for p in projects if p),
                                frozenset(p for p in people if p), None if events is None else frozenset(events))

    def forget(self, event: str = "", *, project: str = "", person: str = "") -> int:
        """What an event (`event`, its type) of `project` or `person` changes: the entries about them that this event
        invalidates (those kept without a list of events, any event of theirs); and an entry about no project nor person
        (the prices, the people in bulk), by any of the events of its list, whatever they are about. How many went."""
        with self._lock:
            gone = [k for k, (_, _, projects, people, events) in self._items.items()
                    if (not event or events is None or event in events)
                    and ((project and project in projects) or (person and person in people)
                         or (event and events is not None and not projects and not people))]
            for key in gone:
                del self._items[key]
            return len(gone)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


def max_age(response, limit: int) -> int:
    """How long the process may keep an answer: what its Cache-Control says (`private, max-age=N`), never more than the
    limit of its operation in the contract; 0 without it."""
    header = response.headers.get("cache-control", "")
    for part in header.split(","):
        name, _, value = part.strip().partition("=")
        if name == "max-age" and value.isdigit():
            return min(int(value), limit)
    return 0
