"""«Resumir por API» registered on demand in a queve that is running (docs/service-tutorial/1-immediate.md, 1.9): its process
on this machine, behind its tunnel, and queve as who uses it sees it: its route by the proxy, only for its project, and at once
or deferred. Only so: scripts/test.sh against-queve --registered summary_now, or scripts/service-dev.sh test --registered."""

import pytest

pytestmark = pytest.mark.registered

API = "/api/queve/v1/summary_now"
TEXT = {"text": "Un texto que hay que resumir."}


def test_a_member_of_its_project_uses_its_route_and_nobody_else_learns_of_it(registered_queve):
    answer = registered_queve.client.post(API, json=TEXT)
    assert answer.status_code == 200 and answer.json()["summary"], answer.text
    assert registered_queve.calls(API, method="POST", status=200)
    before = len(registered_queve.calls())
    assert registered_queve.nobody.post(API, json=TEXT).status_code == 404
    assert len(registered_queve.calls()) == before             # it did not reach the service


def test_its_route_deferred_is_a_job_that_queve_runs_and_whose_answer_is_that_of_the_service(registered_queve):
    """Prefer: respond-async, without a line of the service: queve keeps the request, and calls the service later."""
    asked = registered_queve.client.post(API, json=TEXT, headers={"Prefer": "respond-async"})
    assert asked.status_code == 202, asked.text
    job = f"/api/queve/v1/jobs/{asked.json()['id']}"

    def ended():
        found = registered_queve.client.get(job).json()
        return found if found["status"] in ("completed", "failed", "cancelled", "expired") else None
    assert registered_queve.wait(ended, 180)["status"] == "completed"
    answer = registered_queve.client.get(f"{job}/response")
    assert answer.status_code == 200 and answer.json()["summary"], answer.text


def test_a_change_of_its_project_reaches_its_sdk(registered_queve):
    """The events that make it forget what it keeps of each person, which no service asks for (internal.py)."""
    made = registered_queve.owner.post(f"/api/queve/v1/projects/{registered_queve.project}/members",
                                       json={"emails": ["student2@example.org"], "role": "member"})
    assert made.status_code == 200, made.text
    registered_queve.wait(lambda: registered_queve.calls("/hooks/events", event="member.added", status=200))
