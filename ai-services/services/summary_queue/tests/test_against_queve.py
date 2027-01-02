"""«Resumir por API, con cola» against a deployed queve where it is not installed (docs/service-tutorial/2-queue.md, 2.6): the
service in this process, its route for a short text with the model of that queve through its real door. Its type of
job is not there (that queve does not know it): its hooks are tested with the double of queve (test_service.py) and
installed in a copy of the portal. Only against a queve: scripts/test.sh against-queve summary_queue (a slot of the
deployment that is running, without restarting it) or scripts/service-dev.sh test --queve <url>."""

import pytest
from django.conf import settings

pytestmark = pytest.mark.queve


def test_its_route_answers_with_the_model_of_queve(client, deployed_queve):
    answer = client.post("/api/queve/v1/summary_queue", {"text": "Un texto corto."}, content_type="application/json",
                         HTTP_AUTHORIZATION=f"Bearer {settings.STANDALONE_KEY}")
    assert answer.status_code == 200 and answer.json()["summary"], answer.content
