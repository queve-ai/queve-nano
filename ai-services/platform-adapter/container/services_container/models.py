from django.db import models


class PersonKey(models.Model):
    """The key with which a person pays in a project (payers.py), sealed."""

    subject = models.CharField(max_length=64)
    project = models.CharField(max_length=10)
    name = models.CharField(max_length=200)             # that of the project, to say which one is gone
    sealed = models.BinaryField()
    expires = models.DateTimeField(null=True)           # that of one that queve-nano gave to the container; null, a pasted one

    class Meta:
        constraints = [models.UniqueConstraint(fields=["subject", "project"], name="one_key_for_each_project")]
        ordering = ["pk"]


class SignIn(models.Model):
    """The tokens that Keycloak gave in a sign-in (tokens.py), sealed. Its number is in the session."""

    subject = models.CharField(max_length=64, db_index=True)
    sealed = models.BinaryField()
    ends = models.DateTimeField()
