"""The world of the tests of the documents installed in queve (conftest.py takes it only there): projects with
members of the real Governance, the browser of the app of queve and a helper that publishes a document through the
real queue of the jobs service (claim, complete, merge). What both passes share: common.py; alone, alone.py."""

from __future__ import annotations

import json
from contextlib import contextmanager

import pytest

from accounts.models import User
from projects.models import Membership
from tests.app_client import AppClient
from tests.conftest import open_project

from .common import FAKE_DOCLING, experts_api, fake_vector, upload


def features_on(settings, *off: str) -> None:
    """Every feature of queve on in this test, but those of `off`."""
    from config import features

    settings.FEATURE_FLAGS = {**{name: True for name in features.FEATURES}, **{name: False for name in off}}


def feature_off(settings, name: str) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, name: False}


@pytest.fixture
def client():
    """The browser with the app of queve: its requests to the API of the documents go, as the app's, with the token of
    context of the project of the route, for whoever has an account (tests/app_client.py); the API does not take the
    session."""
    return AppClient()


def make_user(email: str, admin: bool = False) -> User:
    return User.objects.create(username=f"sub-{email}", email=email, is_staff=admin, is_superuser=admin)


def key_of(user, project) -> str:
    """An API key of the person in the project (as projects/keys.generate leaves it, without the gateway)."""
    import hashlib

    from projects.models import ApiKey

    m = Membership.objects.get(project=project, user=user)
    key = f"sk-{user.pk}-{project.pk}-{m.pk}"
    ApiKey.objects.create(membership=m, token_hash=hashlib.sha256(key.encode()).hexdigest(), hint=key[:6])
    return key


def jobs_ordered() -> int:
    """How many jobs were ordered (in the queue of queve)."""
    from jobs.models import Job

    return Job.objects.count()


def context_token(user, project) -> str:
    """The token of context of the person in the project, as the identity of queve issues it for a page."""
    from identity import context

    return context.issue(Membership.objects.get(user=user, project=project))[0]


def add_member(project, user, role: str = "member", status: str = "active") -> None:
    """The person, a member of the project, or changed."""
    Membership.objects.update_or_create(project=project, user=user, defaults={"email": user.email, "role": role,
                                                                              "status": status})


@pytest.fixture
def world(db):
    """A project "asig" with an owner and a student; another project with its own owner and
    another student, who is not in "asig"; and an outsider, in no project."""
    project = open_project(name="Redes", allowed_models=["llm-chat", "llm-reasoning"])
    lead = make_user("prof@example.org")
    student = make_user("ana@example.org")
    other_student = make_user("luis@example.org")
    outsider = make_user("out@example.org")
    admin = make_user("admin@example.org", admin=True)
    Membership.objects.create(project=project, user=lead, email=lead.email,
                              role=Membership.Role.OWNER, status=Membership.Status.ACTIVE)
    Membership.objects.create(project=project, user=student, email=student.email,
                              status=Membership.Status.ACTIVE)
    other = open_project(name="Otro", allowed_models=["llm-chat"])
    other_lead = make_user("jefa@example.org")
    Membership.objects.create(project=other, user=other_lead, email=other_lead.email,
                              role=Membership.Role.OWNER, status=Membership.Status.ACTIVE)
    Membership.objects.create(project=other, user=other_student, email=other_student.email,
                              status=Membership.Status.ACTIVE)
    return type("World", (), dict(project=project, lead=lead, student=student,
                                  other_student=other_student, outsider=outsider, admin=admin, other=other,
                                  other_lead=other_lead))


def run_queue(max_parts: int = 100) -> int:
    """Run the parts of the queue as the worker of the services VM would (embeddings with the
    fake vectors); returns how many ran."""
    from jobs.models import Worker
    from jobs.queue import claiming, part_life, undelivered

    worker, _ = Worker.objects.get_or_create(name="test-service", defaults={"kind": "service", "slots": [
        {"name": "embedding", "resource": "embedding", "server": "local", "day": 4, "night": 4},
        {"name": "docling", "resource": "docling", "server": "local", "day": 1, "night": 1}]})
    ran = 0
    while ran < max_parts:
        part = claiming.claim(worker)
        if part is None:
            break
        from jobs.files import storage as job_storage

        data = job_storage.read_bytes(part.input_path)
        if part.kind == "batch.run":
            out, tokens = [], 0
            for raw in data.decode().splitlines():
                line = json.loads(raw)
                vectors = [fake_vector(t) for t in line["body"]["input"]]
                tokens += sum(len(t) // 4 for t in line["body"]["input"])
                out.append(json.dumps({"custom_id": line["custom_id"], "response": {"status_code": 200, "body": {
                    "data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]}}, "error": None}))
            part_life.complete(worker, part.pk, ("\n".join(out) + "\n").encode(), {"input_tokens": tokens})
        elif part.kind == "document.convert":
            part_life.complete(worker, part.pk, json.dumps({"markdown": FAKE_DOCLING, "errors": []}).encode(), {})
        ran += 1
    undelivered.deliver_events()
    return ran


def publish_markdown(user, collection, title: str, markdown: str, **kwargs):
    """Upload a Markdown document, accept its conversion and publish it, through the queue."""
    from documents import ingest
    from documents.models import DocumentVersion

    doc = ingest.create_document(user, collection, upload(f"{title}.md", markdown), title=title, **kwargs)
    version = doc.versions.get()
    ingest.start_conversion(user, version.pk)
    version.refresh_from_db()
    if version.status != DocumentVersion.Status.INDEXING:      # a notebook publishes it by itself
        assert version.status == DocumentVersion.Status.REVIEW, version.error
        ingest.publish(user, version)
    run_queue()
    doc.refresh_from_db()
    return doc


def page_data(user, project) -> dict:
    """What the page of the experts of a project shows to a person (frontend/src/lists/ExpertsPage.tsx), from
    the list of the API that it asks with the token of context of the person: the experts they use and those they manage,
    whether they create, whether the project offers them and its room."""
    client = AppClient()
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    found = client.get(experts_api(project))
    assert found.status_code == 200, found.content
    data = found.json()
    return {"usable": [c for c in data["data"] if c["usable"]], "managed": [c for c in data["data"] if c["manage"]],
            "canCreate": data["can_create"], "offered": data["project"]["offered"], "manage": data["manage"],
            "project": {"limit": data["project"]["limit_mb"], "used": data["project"]["used_mb"]}}


@contextmanager
def acting(user, project):
    """What the documents do in a request of `user` in `project` (the context of their token, as its route would set
    it: governance.current), for the tests that call their functions directly: the project as the person sees it, with
    its room (storage_mb), and their models and jobs on their behalf."""
    from identity import context
    from identity.context import holder

    from documents import governance
    from documents.sdk import service

    token = context.issue(holder(user, project))[0]
    ctx = service.connection.context(method="GET", path="/", headers={"authorization": f"Bearer {token}"},
                                     project=project.slug)
    current = governance.current.set(ctx)
    try:
        yield ctx
    finally:
        governance.current.reset(current)
