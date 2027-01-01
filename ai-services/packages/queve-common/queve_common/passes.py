"""A pass of a periodic task over the things of many people (docs/design/error-monitoring.md, 4.7): what fails with one of
them never ends the pass, where the things of everybody else wait behind.

    each(items, do, "what", name=…)     do(item) for each one; how many it gave as done (true). One that raises goes to the
                                        log with its trace, and the next one goes on
    watching(broken)                    who runs a task: what each() left undone in it, so that the run does not count as
                                        good (web/taskruns.py of the portal; the periodic tasks of a service, in the SDK)

An error that is of everybody (the database is gone) does end the pass: watching() says which ones, and `ends` those of a
task alone (the server that it asks for each one does not answer). Without them, a server that is down would make the pass wait
for its timeout as many times as things there are.

`name` says an item in the log: its key, never what a person wrote.
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import TypeVar

from .texts import texts_of

t = texts_of(__file__)

log = logging.getLogger("queve.passes")
T = TypeVar("T")
# How many failures of a pass go to the log with their trace: the rest, a line each.
TRACES = 3


@dataclass
class Watch:
    """What a run of a task left undone: a text for each thing."""
    broken: Callable[[Exception], bool]
    failed: list[str] = field(default_factory=list)

    def error(self) -> str:
        """"" if everything went well."""
        if not self.failed:
            return ""
        return t("{0} not done: {1}", len(self.failed), self.failed[0])


_watch: contextvars.ContextVar[Watch | None] = contextvars.ContextVar("queve_pass", default=None)


@contextlib.contextmanager
def watching(broken: Callable[[Exception], bool] = lambda e: False) -> Iterator[Watch]:
    """The passes inside: what they leave undone is noted, and an error that `broken` says that is of everybody ends them."""
    watch = Watch(broken)
    token = _watch.set(watch)
    try:
        yield watch
    finally:
        _watch.reset(token)


def key_of(item) -> str:
    return str(getattr(item, "pk", item))


def each(items: Iterable[T], do: Callable[[T], object], what: str, *, name: Callable[[T], str] = key_of,
         ends: tuple[type[Exception], ...] = ()) -> int:
    watch, done, failed = _watch.get(), 0, 0
    for item in items:
        try:
            done += bool(do(item))
        except ends:
            raise
        except Exception as e:  # noqa: BLE001 - whatever it is, it is of this one
            if watch is not None and watch.broken(e):
                raise
            failed += 1
            said = f"{what} {name(item)}: {type(e).__name__}"
            log.error("%s", said, exc_info=failed <= TRACES)
            if watch is not None:
                watch.failed.append(said)
    return done
