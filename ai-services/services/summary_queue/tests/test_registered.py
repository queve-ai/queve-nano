"""«Resumir por API, con cola» registered on demand in a queve that is running (docs/service-tutorial/2-queue.md, 2.7): its type of job,
which queve knows by its manifest and leads by its hooks, called in the process of this machine through its tunnel. Only so:
scripts/test.sh against-queve --registered summary_queue, or scripts/service-dev.sh test --registered."""

import pytest

pytestmark = pytest.mark.registered

JOBS = "/api/queve/v1/jobs"
HOOKS = "/internal/summary_queue/v1/hooks/jobs/summary_queue"
LONG = "Un texto largo que hay que resumir en la cola. " * 300        # three pieces


def test_a_long_text_is_ordered_run_and_joined_by_its_hooks(registered_queve):
    asked = registered_queve.client.post(JOBS, json={"type": "summary_queue", "text": LONG})
    assert asked.status_code == 201, asked.text
    job = f"{JOBS}/{asked.json()['id']}"
    assert registered_queve.calls(f"{HOOKS}/create", status=200)

    def ended():
        found = registered_queve.client.get(job).json()
        return found if found["status"] in ("completed", "failed", "cancelled", "expired") else None
    done = registered_queve.wait(ended, 240)
    assert done["status"] == "completed", done
    result = registered_queve.client.get(f"{job}/result")
    assert result.status_code == 200 and len(result.text.split("\n\n")) == 3, result.text
    assert [c for c in registered_queve.calls() if c["path"].startswith(HOOKS) and "merge" in c["path"]]


def test_what_its_hook_refuses_reaches_who_ordered_it(registered_queve):
    refused = registered_queve.client.post(JOBS, json={"type": "summary_queue", "text": "Un texto corto."})
    assert (refused.status_code, refused.json()["error"]["code"]) == (400, "text_too_short")
