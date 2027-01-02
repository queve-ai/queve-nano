"""«Resumir» against a deployed queve where it is not installed (docs/service-tutorial/3-page.md, 3.7): the
service in this process, and the summary as the model of that queve writes it, through its real door, in Server-Sent
Events. Its page in the shell is not there (that queve does not know it): its tests are those of Vitest, the page alone
and its screenshots. Only against a queve: scripts/test.sh against-queve summary_page (a slot of the deployment that is
running, without restarting it) or scripts/service-dev.sh test --queve <url>."""

import json

import pytest
from django.conf import settings

pytestmark = pytest.mark.queve


def test_the_summary_comes_as_the_model_of_queve_writes_it(client, deployed_queve):
    answer = client.post("/api/queve/v1/summary_page", {"text": "Un texto que hay que resumir.", "stream": True},
                         content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {settings.STANDALONE_TOKEN}")
    assert answer.status_code == 200 and answer["Content-Type"].startswith("text/event-stream")
    text = b"".join(answer.streaming_content).decode()
    events = [json.loads(line[len("data: "):]) for line in text.splitlines() if line.startswith("data: ")]
    assert events[-1] == {"done": True}, events
    assert [e for e in events[:-1] if e.get("delta")] and not [e for e in events if "error" in e], events
