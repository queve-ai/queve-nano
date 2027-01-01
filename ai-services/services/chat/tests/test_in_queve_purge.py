"""What queve runs of the purge of the chat (chat/purge.py; docs/operations-guide.md, 12.2): its periodic task with the
others of the portal, and its days in the administration of the portal. The purge itself is in test_purge.py, alone."""

from __future__ import annotations

from datetime import datetime, timezone as tz

import pytest
from django.utils import timezone

from chat.models import Purge

pytestmark = pytest.mark.django_db

NOW = datetime(2027, 3, 1, 3, 0, tzinfo=tz.utc)


def test_the_task_runs_with_the_others_of_the_portal():
    """A [[periodic]] of its manifest: portal-worker calls it back (web/service_hooks.py, tasks)."""
    from web import service_hooks

    assert "chat-purge" in dict(service_hooks.tasks()) and timezone.is_aware(NOW)


def test_the_days_of_the_purge_are_in_the_administration(admin_client):
    Purge.objects.create(day=NOW.date(), done=True, at=NOW, counts={"conversations": 3})
    page = admin_client.get("/admin/db/chat/purge/").content.decode()
    assert "conversations" in page and admin_client.get("/admin/db/chat/purge/add/").status_code == 403
