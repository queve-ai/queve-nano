"""The jobs, their parts and the files that a person or a service leaves here. Their content is in store.py, sealed."""

from __future__ import annotations

import secrets
from pathlib import Path

from django.db import models
from django.utils import timezone

from queve_common.texts import Texts

t = Texts(Path(__file__).resolve().parents[1])


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text



def file_id() -> str:
    return f"file-{secrets.token_hex(12)}"


class Job(models.Model):
    class Status(models.TextChoices):
        # The words of the jobs of queve (portal/jobs/models), which its pages show.
        QUEUED = "queued", later("Queued")
        SPLITTING = "splitting", later("Splitting")
        RUNNING = "running", later("Running")
        MERGING = "merging", later("Merging")
        COMPLETED = "completed", later("Completed")
        FAILED = "failed", later("Failed")
        CANCELLED = "cancelled", later("Cancelled")
        EXPIRED = "expired", later("Result expired")

    ACTIVE = (Status.QUEUED, Status.SPLITTING, Status.RUNNING, Status.MERGING)

    id = models.CharField(primary_key=True, max_length=60, editable=False)
    service = models.CharField(max_length=60)
    type = models.CharField(max_length=60)
    project = models.CharField(max_length=10)
    subject = models.CharField(max_length=64)
    team = models.BooleanField(default=False)           # the owners and the editors of its project see it too
    # How it was ordered: "key", by a program, whose key pays it (sealed here until it ends); "context", from a page.
    via = models.CharField(max_length=10)
    key = models.BinaryField(null=True)
    title = models.CharField(max_length=300)
    status = models.CharField(max_length=12, choices=Status.choices)
    held = models.BooleanField(default=False)
    now = models.BooleanField(default=False)            # somebody waits for it: before the others
    params = models.JSONField(default=dict)
    state = models.JSONField(default=dict)              # the `metadata` of its service
    results = models.JSONField(default=dict)            # {format: the name of its file in the job}
    error = models.TextField(default="")
    error_code = models.CharField(max_length=60, default="")
    idempotency_key = models.CharField(max_length=255, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    expires_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["subject", "project", "-created_at"], name="jobs_of_a_person"),
                   models.Index(fields=["status"], name="jobs_by_status"),
                   models.Index(fields=["project", "-created_at"], name="jobs_of_a_team", condition=models.Q(team=True))]
        constraints = [models.UniqueConstraint(fields=["subject", "project", "type", "idempotency_key"], name="one_job_for_each_order")]

    @property
    def is_active(self) -> bool:
        return self.status in self.ACTIVE


class Sent(models.Model):
    """A batch of the platform that does some parts of a job, and may take hours (away.py). It stays until nothing of it is left there that
    can be deleted, also without its job."""

    job = models.ForeignKey(Job, on_delete=models.SET_NULL, null=True, related_name="sent")
    subject = models.CharField(max_length=64, default="")       # of whom it is there, and with whose keys it can be deleted
    project = models.CharField(max_length=60, default="")
    name = models.CharField(max_length=40, unique=True)         # in its `metadata` there: how it is found, if its answer was lost
    key = models.BinaryField(null=True)                         # that which ordered it, sealed: to stop it when the job has none
    source = models.CharField(max_length=100, default="")       # its input there
    files = models.JSONField(default=list)                      # what else was left there for it
    trash = models.JSONField(null=True)                         # it is over: the files that are still to be deleted there
    tried = models.BooleanField(default=False)
    batch = models.CharField(max_length=100, default="")
    answered = models.PositiveIntegerField(default=0)
    moved_at = models.DateTimeField(default=timezone.now)       # when another of its requests was answered
    created_at = models.DateTimeField(default=timezone.now)
    failing_since = models.DateTimeField(null=True)
    not_before = models.DateTimeField(null=True)

    class Meta:
        ordering = ["created_at"]


class Part(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued"
        LEASED = "leased"
        DONE = "done"
        FAILED = "failed"
        CANCELLED = "cancelled"

    WAITING = (Status.QUEUED, Status.LEASED)

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="parts")
    seq = models.PositiveIntegerField()
    kind = models.CharField(max_length=80)
    resource = models.CharField(max_length=200)
    params = models.JSONField(default=dict)
    units = models.JSONField(default=int)
    input = models.CharField(max_length=300, default="")        # the names of its files in the job
    output = models.CharField(max_length=300, default="")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    usage = models.JSONField(default=dict)
    error = models.TextField(default="")
    # Of a part of several requests, those that have been answered: what the progress says.
    lines = models.PositiveIntegerField(default=0)
    lines_done = models.PositiveIntegerField(default=0)
    # Its service knows that it ended. Not yet, after a restart in between: it is told again.
    told = models.BooleanField(default=False)
    # The batch of the platform that does it, if one does: it is leased, and nothing runs here meanwhile.
    sent = models.ForeignKey(Sent, on_delete=models.SET_NULL, null=True, related_name="parts")
    # After a failure that is not its own (nobody answers): since when, and when it is tried again.
    failing_since = models.DateTimeField(null=True)
    not_before = models.DateTimeField(null=True)

    class Meta:
        ordering = ["job", "seq"]
        constraints = [models.UniqueConstraint(fields=["job", "seq"], name="one_part_for_each_number")]


class File(models.Model):
    """A file of a person in a project: one that they uploaded (/v1/files), or one that came in an order, lent to its service."""

    id = models.CharField(primary_key=True, max_length=40, default=file_id, editable=False)
    project = models.CharField(max_length=10)
    subject = models.CharField(max_length=64)
    service = models.CharField(max_length=60, default="")
    purpose = models.CharField(max_length=40, default="user_data")
    name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, default="application/octet-stream")
    size = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
