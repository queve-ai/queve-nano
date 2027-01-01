"""The tests of the service run twice (scripts/service-dev.sh test): alone, in the standalone mode of the SDK
(test_alone*.py, on the double of queve of the SDK: the fixture queve), and installed in queve, with its Governance and the chat that copies what it has to LibreChat
(test_in_queve*.py). Each file, only in its own."""

import pytest


def pytest_ignore_collect(collection_path, config):
    from django.apps import apps

    in_queve = apps.is_installed("projects")
    if collection_path.name.startswith("test_alone") and in_queve:
        return True
    if collection_path.name.startswith("test_in_queve") and not in_queve:
        return True
    return None


@pytest.fixture
def commit_at_once(monkeypatch):
    """What the service emits (service.emit, after the commit of its change) goes at once, inside the test: its
    transaction never commits."""
    monkeypatch.setattr("django.db.transaction.on_commit", lambda func, using=None, robust=False: func())


def deleting(client, queve, delivery: str):
    """project.deleting of the project of the double, as queve calls it back (hooks/events): signed with the key of the
    events, with the credential of the process and its delivery."""
    import json

    from queve_common import webhooks

    body = json.dumps({"id": "7a1c3f3b-0000-4000-8000-000000000001", "type": "project.deleting",
                       "project": queve.project, "data": {"slug": queve.project},
                       "created_at": "2026-12-13T10:00:00+00:00"}).encode()
    return client.post("/internal/agentplugins/v1/hooks/events", body, content_type="application/json",
                       HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential, HTTP_X_QUEVE_DELIVERY=delivery,
                       HTTP_X_QUEVE_SIGNATURE=webhooks.sign(queve.events_key, body))
