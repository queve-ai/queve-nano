"""«Resumir por API» against a deployed queve where it is not installed (docs/service-tutorial/1-immediate.md, 1.8): the
service in this process, its route asked as a program asks it, and the model of the chat of that queve through its
real door, which charges the person of the key. Only against a queve: scripts/test.sh against-queve summary_now (a slot
of the deployment that is running, without restarting it) or scripts/service-dev.sh test --queve <url>."""

import time

import pytest
from django.conf import settings

pytestmark = pytest.mark.queve


def spent(deployed_queve) -> float:
    """What the person of the key has spent this week (or the project, if the person has no limit of their own)."""
    usage = deployed_queve.client.get("/api/queve/v1/me/usage").json()
    return float((usage.get("week") or usage.get("project_week") or {}).get("spent") or 0)


def summarize(client, body: dict):
    return client.post("/api/queve/v1/summary_now", body, content_type="application/json",
                       HTTP_AUTHORIZATION=f"Bearer {settings.STANDALONE_KEY}")


def test_the_model_of_queve_summarises_and_its_door_charges_it(client, deployed_queve):
    before = spent(deployed_queve)
    answer = summarize(client, {"text": "Un texto que hay que resumir."})
    assert answer.status_code == 200, answer.content
    assert answer.json()["summary"] and answer.json()["characters"] == len("Un texto que hay que resumir.")
    # The door sends what it measured to the ledger every second: the request of the model, charged to the person. The
    # API gives the credits with two decimals and a summary costs less than 0.01, so one may not move them: another
    # summary every 5 s until they move.
    for second in range(60):
        if spent(deployed_queve) > before:
            break
        if second % 5 == 4:
            summarize(client, {"text": "Un texto que hay que resumir."})
        time.sleep(1)
    assert spent(deployed_queve) > before, "the door did not charge the summary to the person of the key"


def test_its_route_answers_a_deferred_call_as_it_is_sent_without_changing_the_service(client):
    """What the part call.service of queve sends to the service (docs/design/custom-services.md, 2.15): the request as
    it came, with Queve-Deferred and Idempotency-Key with the job. The service does nothing for it: it answers as at
    once. (The token of the execution, with its job, is made by the queve that runs the job; the end-to-end test of a
    service installed in queve, tests/e2e/jobs/test_deferred_service.py, follows it to the door.)"""
    answer = client.post("/api/queve/v1/summary_now", {"text": "Un texto que hay que resumir."},
                         content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {settings.STANDALONE_KEY}",
                         HTTP_QUEVE_DEFERRED="j-e2e", HTTP_IDEMPOTENCY_KEY="j-e2e")
    assert answer.status_code == 200, answer.content
    assert answer.json()["summary"]
