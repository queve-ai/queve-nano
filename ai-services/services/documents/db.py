"""The transactions of the documents, which are in a database of their own (portal/config/databases.py; docs/backlog/
module-databases.md, 1) while what they do with them is also in that of the Governance (the jobs that convert and
index, the audit, the notices). Before, one transaction held both; now:

- `atomic` opens one in each: that of the Governance outside, that of the documents inside. Each is atomic, not the two
  together (the documents commit first): what the Governance writes after the documents are committed fails alone.
  `select_for_update` on the documents needs it (it is only valid inside a transaction of their database).
- `on_commit` runs a function when both have committed (when none is open, at once).

In the services host the database of the Governance is not there ("default" without an engine,
config/settings_services.py): what the Governance does goes by its API, and only the transaction of the documents is
opened.
"""

from __future__ import annotations

from contextlib import contextmanager
from functools import wraps

from django.db import DEFAULT_DB_ALIAS, connections, router, transaction

# The database of the Governance in queve (the default one); alone, that of the service, where the documents are too.
GOVERNANCE = DEFAULT_DB_ALIAS


def _governance() -> bool:
    """Whether the database of the Governance is in this process (not in the services host)."""
    return connections.databases[GOVERNANCE].get("ENGINE", "django.db.backends.dummy") != "django.db.backends.dummy"


def alias() -> str:
    """The database of the documents."""
    from .models import Collection

    return router.db_for_write(Collection)


@contextmanager
def _both():
    if not _governance():
        with transaction.atomic(using=alias()):
            yield
        return
    with transaction.atomic(using=GOVERNANCE), transaction.atomic(using=alias()):
        yield


def atomic(func=None):
    """A transaction in the database of the Governance and another in that of the documents: `with atomic():` or
    `@atomic`."""
    if callable(func):
        @wraps(func)
        def inner(*args, **kwargs):
            with _both():
                return func(*args, **kwargs)
        return inner
    return _both()


def on_commit(func) -> None:
    """Run `func` when the transactions in course have committed: that of the Governance, which is the outer one of
    `atomic`, if one is open; that of the documents, if only it is."""
    using = GOVERNANCE if _governance() and connections[GOVERNANCE].in_atomic_block else alias()
    transaction.on_commit(func, using=using)
