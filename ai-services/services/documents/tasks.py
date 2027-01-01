"""Periodic task of the library, added to those of the portal (projects.tasks.TASKS): versions
whose jobs ended without result, and retention."""

from queve_common import passes

from . import ingest, retention


def run() -> None:
    # One that fails does not leave the other without its turn.
    passes.each((ingest.sync_versions, retention.apply), lambda task: task(), "the task", name=lambda task: task.__name__)
