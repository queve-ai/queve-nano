from django.db import models


class PendingEvent(models.Model):
    """An event of a service that queve has not taken yet (Service.emit): written in the transaction of its change, and
    deleted when queve takes it or refuses it (outbox.py)."""

    service = models.CharField(max_length=60, db_index=True)
    event_id = models.CharField(max_length=64, unique=True)
    type = models.CharField(max_length=120)
    project = models.CharField(max_length=40, null=True, blank=True)
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class ForgottenEvent(models.Model):
    """An event that made a process of a service forget what it kept of a project or a person (forgets.py): queve
    delivers it to one process, and the others read it here and forget the same before they use what they kept. Kept
    a few minutes (forgets.KEEP_SECONDS: longer than anything is kept)."""

    service = models.CharField(max_length=60)
    event = models.CharField(max_length=120, blank=True, default="")
    project = models.CharField(max_length=40, blank=True, default="")
    person = models.CharField(max_length=150, blank=True, default="")
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["service", "id"], name="queve_forgotten_service_id")]


class IdempotentAnswer(models.Model):
    """The answer of a deferred call to a route of the service, by the Idempotency-Key of its execution (deferred.py):
    the same key of the same job again gives it without running the view. Kept deferred.KEEP_DAYS."""

    service = models.CharField(max_length=60)
    job = models.CharField(max_length=64)
    key = models.CharField(max_length=200)
    status = models.PositiveSmallIntegerField()
    headers = models.JSONField(default=dict)
    body = models.BinaryField()
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "queve_service_idempotency"
        constraints = [models.UniqueConstraint(fields=["service", "job", "key"], name="queve_idempotency_unique")]
