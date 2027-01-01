"""The order in which the queue of the container takes the parts of the jobs (container/services_container/jobs/runner.py), over its
tables and without running anything."""

from __future__ import annotations

import json
import subprocess
import sys

from behind import KEYCLOAK
from people import environ_of

ORDER = """
import json, sys, types
import django
django.setup()
from datetime import timedelta
from django.utils import timezone
from services_container.jobs.models import Job, Part
from services_container.jobs.runner import Runner

jobs, slots = json.loads(sys.argv[1])
for n, (name, subject, now, parts, *tool) in enumerate(jobs):
    job = Job.objects.create(id=name, service="s", type=tool[0] if tool else "t", project="p", subject=subject, via="context", title=name, now=now,
                             status="queued", created_at=timezone.now() + timedelta(seconds=n))
    Part.objects.bulk_create([Part(job=job, seq=seq, kind="k", resource="docling" if tool else "r") for seq in range(parts)])
runner, taken, running = Runner(types.SimpleNamespace(settings=types.SimpleNamespace(tools={"docling": "http://docling"}, parts=slots), stopped=lambda resources: set(),
    types={name: types.SimpleNamespace(name=name, silent=name == "upload") for name in ("t", "upload", "batch")})), [], []
while True:
    while len(running) < slots and (part := runner._next()):
        Part.objects.filter(pk=part.pk).update(status="leased")
        taken.append(part.job_id)
        running.append(part.pk)
    if not running:
        break
    Part.objects.filter(pk=running.pop(0)).update(status="done")
print(json.dumps(taken))
"""


def taken(folder, *jobs, slots: int = 4) -> list[str]:
    """The job of each part, in the order in which they start: `jobs`, from the oldest, as (name, person, somebody waits, parts) and, if its
    parts need the tool, "batch" or "upload"."""
    environ = environ_of(folder, "http://nobody", SERVICES_URL="http://127.0.0.1", ADAPTER_SOURCE="nano", **KEYCLOAK)
    subprocess.run([sys.executable, "-m", "django", "migrate", "--no-input"], env=environ, cwd=folder, check=True, capture_output=True)
    return json.loads(subprocess.run([sys.executable, "-c", ORDER, json.dumps([jobs, slots])], env=environ, cwd=folder, check=True,
                                     capture_output=True, text=True).stdout)


def test_a_long_job_does_not_leave_the_others_of_the_same_person_waiting(tmp_path):
    """A document for a notebook does not wait until the recording of three hours of the same person ends."""
    order = taken(tmp_path, ("recording", "ana", False, 40), ("document", "ana", False, 1), ("batch", "ana", False, 6))
    assert order.index("document") < 6 and [n for n, job in enumerate(order) if job == "batch"][-1] < 16


def test_what_somebody_waits_for_and_the_other_people_go_first(tmp_path):
    order = taken(tmp_path, ("recording", "ana", False, 40), ("of-luis", "luis", False, 3), ("picture", "ana", True, 1))
    assert order[0] == "picture" and [n for n, job in enumerate(order) if job == "of-luis"][-1] < 9


def test_the_batches_leave_room_on_a_tool_for_what_is_uploaded(tmp_path):
    """Two books of a batch are not converted at once: the document that somebody puts in a notebook would wait for minutes."""
    order = taken(tmp_path, ("books", "ana", False, 3, "batch"), ("more-books", "luis", False, 3, "batch"), ("notes", "eva", False, 1, "upload"))
    assert order[:2] == ["books", "notes"] and len(order) == 7
