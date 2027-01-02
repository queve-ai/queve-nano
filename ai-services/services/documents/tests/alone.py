"""The world of the tests of the documents alone (conftest.py takes it only there): the same names as in_queve.py, on
the double of queve of the SDK (the fixture queve; docs/service-development-guide.md, 13.5) instead of the real
Governance and Distribution: its projects and their members (Queve.open_project, join), the browser of the app of queve
with the token of context of each person, and the queue of the jobs, which the double carries through the hooks of the
documents (Double.run) with the outputs that a worker would give. What both passes share: common.py."""

from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from django.test import Client
from django.urls import Resolver404, resolve

from .common import FAKE_DOCLING, experts_api, fake_vector, upload

# The double of the test in course (the fixture queve), for the helpers that the tests call without it.
_current: list = []


def double():
    assert _current, "the double of queve is not there: a fixture of the documents alone needs the fixture queve"
    return _current[-1]


def changed() -> None:
    """The world changed (a project, a member): the service forgets what it read of queve, as the events of queve
    make it forget (queve_service: the cache of the connection)."""
    connection = getattr(double(), "connection", None)
    if connection is not None:
        connection.cache.clear()


@pytest.fixture(autouse=True)
def documents_double(request):
    """Every test of the documents alone, on the double of queve; not those against a deployed queve (marked queve),
    whose connection is that of the mode «against queve» (test_against_queve.py)."""
    if request.node.get_closest_marker("queve") is not None:
        yield None
        return
    queve = request.getfixturevalue("queve")
    _current.append(queve)
    yield queve
    _current.pop()


def features_on(settings, *off: str) -> None:
    """Every feature on in this test, but those of `off`: what the SDK answers (queve_service.features), as queve
    with FEATURE_FLAGS; the fixture queve leaves them as they were."""
    from queve_service import features

    features.use(lambda name: name not in off)


def feature_off(settings, name: str) -> None:
    """That feature off in this test, the others as they were."""
    from queve_service import features

    before = features.answer()
    features.use(lambda given: given != name and (before(given) if before is not None
                                                  else features.from_environment(given)))


class Person:
    """A person of the world of a test, with what the tests read of a user of queve."""

    is_authenticated = True

    def __init__(self, subject: str, email: str):
        self.username = self.pk = subject
        self.email = email

    @property
    def _row(self) -> dict:
        return double().people[self.username]

    @property
    def is_staff(self) -> bool:
        return bool(self._row.get("is_staff"))

    @is_staff.setter
    def is_staff(self, value: bool) -> None:
        self._row["is_staff"] = bool(value)

    is_superuser = is_staff

    @property
    def is_active(self) -> bool:
        return bool(self._row.get("is_active", True))

    @is_active.setter
    def is_active(self, value: bool) -> None:
        self._row["is_active"] = bool(value)

    def save(self, *args, **kwargs) -> None:
        pass

    def refresh_from_db(self) -> None:
        pass

    def __eq__(self, other) -> bool:
        return getattr(other, "username", other) == self.username

    def __hash__(self) -> int:
        return hash(self.username)


# What a new project offers in the tests (open_project of the tests of the portal: every service of the catalog that
# queve has, as catalog.everything()).
OFFERED = ("chat", "web-search", "experts", "notebooks", "skills", "connectors", "documents", "transcription", "speech",
           "image", "video", "music")


class Project:
    """A project of the world of a test: what the tests read and change of a project of queve, which save() gives to
    the double (Double.open_project)."""

    def __init__(self, slug: str, name: str):
        self.slug = self.pk = slug
        self.name = name
        self.status = "active"
        self.address_name = None            # its name in the address, if it has one
        self.personal_of = None
        self.origin = ""
        self.storage_mb = None
        # The services that it offers (those of the catalog of queve; None: all), and whose creation by the members
        # the administration offers and the owners allow.
        self.services_offered = [*OFFERED]
        self.member_creation_offered: list[str] = []
        self.member_creation_allowed: list[str] = []
        self.save()

    @property
    def address(self) -> str:
        """The main form of its address (/p/<address>/): its name, if it has one, or its identifier."""
        return self.address_name or self.slug

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def is_deleted(self) -> bool:
        return self.status == "deleted"

    def get_absolute_url(self) -> str:
        return f"/p/{self.address}/"

    def save(self, *args, **kwargs) -> None:
        create = [s for s in self.member_creation_offered if s in self.member_creation_allowed]
        double().open_project(self.slug, self.name, status=self.status, personal=self.personal_of is not None,
                              services=self.services_offered, members_create=create, storage_mb=self.storage_mb,
                              address=self.address_name)
        changed()

    def refresh_from_db(self) -> None:
        found = double().projects[self.slug]
        self.status, self.name, self.address_name = found["status"], found["name"], found["address"]

    def __str__(self) -> str:
        return self.name


_numbers: list[int] = [100]


def open_project(name: str = "Proyecto", **_ignored) -> Project:
    """A new open project of the world of the test (open_project of the tests of the portal)."""
    _numbers[0] += 1
    return Project(f"{_numbers[0]:010d}", name)


def make_user(email: str, admin: bool = False) -> Person:
    subject = f"sub-{email}"
    double().staff(subject, admin)
    double().people[subject]["email"] = email
    return Person(subject, email)


def add_member(project: Project, user: Person, role: str = "member", status: str = "active") -> None:
    """The person, a member of the project (Membership of the portal), or changed."""
    double().join(user.username, project.slug, role, status=status, email=user.email)
    changed()


def key_of(user: Person, project: Project) -> str:
    """The key of API of the person in the project, which the double takes as queve (Double.key_of)."""
    return double().key_of(user.username, project.slug)


def jobs_ordered() -> int:
    """How many jobs were ordered (to the double)."""
    return len(double().jobs)


def context_token(user: Person, project: Project) -> str:
    """The token of context of the person in the project (Double.token_of)."""
    return double().token_of(user.username, project.slug)


def remove_member(project: Project, user: Person) -> None:
    double().leave(user.username, project.slug)
    changed()


@pytest.fixture
def objects_store(queve):
    """The folder of the files of the service in this test (the store of objects of queve, installed)."""
    return queve.connection.objects.root


@pytest.fixture
def world(queve):
    """A project "asig" with an owner and a student; another project with its own owner and
    another student, who is not in "asig"; and an outsider, in no project."""
    project = open_project(name="Redes")
    lead = make_user("prof@example.org")
    student = make_user("ana@example.org")
    other_student = make_user("luis@example.org")
    outsider = make_user("out@example.org")
    admin = make_user("admin@example.org", admin=True)
    add_member(project, lead, "owner")
    add_member(project, student)
    other = open_project(name="Otro")
    other_lead = make_user("jefa@example.org")
    add_member(other, other_lead, "owner")
    add_member(other, other_student)
    return type("World", (), dict(project=project, lead=lead, student=student,
                                  other_student=other_student, outsider=outsider, admin=admin, other=other,
                                  other_lead=other_lead))


def _project_of(kwargs: dict) -> str | None:
    """The project of a route of the API of the documents, as the app of queve takes it (its page)."""
    from documents.models import Collection

    ref = kwargs.get("expert") or kwargs.get("collection") or kwargs.get("notebook")
    if ref:
        found = Collection.objects.filter(slug=ref).first()
        return found.project_id if found is not None else None
    ref = kwargs.get("ref") or kwargs.get("project")
    projects = double().projects
    if ref in projects:
        return ref
    return next((pid for pid, p in projects.items() if ref and p["address"] == ref), None)


class AppClient(Client):
    """The browser with the app of queve (portal/tests/app_client.py), on the double: each request to the API of the
    documents that does not carry its own Authorization goes with the token of context of the person who entered
    (force_login) in the project of the route; nobody, without anything."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.person: Person | None = None

    def force_login(self, user, backend=None) -> None:
        self.person = user

    def logout(self) -> None:
        self.person = None

    def _token(self, path: str) -> str:
        if self.person is None or not self.person.is_active:
            return ""
        try:
            match = resolve(path)
        except Resolver404:
            return ""
        if not getattr(match.func, "__module__", "").startswith(("documents.api", "documents.views_chat")):
            return ""
        project = _project_of(match.kwargs)
        if project is None and not any(k in match.kwargs for k in ("expert", "collection", "notebook", "ref", "project")):
            # A route of no project (the experts of every project): the administration, with its token without one.
            return double().admin_token(self.person.username) if self.person.is_staff else ""
        return double().token_of(self.person.username, project) if project else ""

    def request(self, **request):
        if "HTTP_AUTHORIZATION" not in request and "HTTP_ORIGIN" not in request:
            token = self._token(request.get("PATH_INFO", ""))
            if token:
                request["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        return super().request(**request)


@pytest.fixture
def client():
    return AppClient()


def _output(part: dict, data: bytes) -> bytes:
    """What a worker answers to a part of the documents (in_queve.py, run_queue): the embeddings of a batch, the
    Markdown of a conversion."""
    if part["kind"] == "batch.run":
        out = []
        for raw in data.decode().splitlines():
            line = json.loads(raw)
            vectors = [fake_vector(t) for t in line["body"]["input"]]
            out.append(json.dumps({"custom_id": line["custom_id"], "response": {"status_code": 200, "body": {
                "data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]}}, "error": None}))
        return ("\n".join(out) + "\n").encode()
    if part["kind"] == "document.convert":
        return json.dumps({"markdown": FAKE_DOCLING, "errors": []}).encode()
    return b""


def run_queue(max_parts: int = 100) -> int:
    """Run the jobs of the documents that wait, as queve's Distribution with the worker of the services VM would
    (embeddings with the fake vectors), by the double; returns how many parts ran."""
    fake, ran = double(), 0
    for job_id, job in list(fake.jobs.items()):
        if job["status"] not in ("queued", "running") or ran >= max_parts:
            continue
        files = fake.files[job_id]
        before = len(fake.parts[job_id])
        fake.run(job_id, lambda part, files=files: _output(part, files.get(part["input"], b"")))
        ran += len(fake.parts[job_id]) - before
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
    """What the page of the experts of a project shows to a person (frontend/src/lists/ExpertsPage.tsx)."""
    client = AppClient()
    client.force_login(user)
    found = client.get(experts_api(project))
    assert found.status_code == 200, found.content
    data = found.json()
    return {"usable": [c for c in data["data"] if c["usable"]], "managed": [c for c in data["data"] if c["manage"]],
            "canCreate": data["can_create"], "offered": data["project"]["offered"], "manage": data["manage"],
            "project": {"limit": data["project"]["limit_mb"], "used": data["project"]["used_mb"]}}


@contextmanager
def acting(user, project):
    """What the documents do in a request of `user` in `project` (the context of their token), for the tests that call
    their functions directly."""
    from documents import governance
    from documents.sdk import service

    token = double().token_of(user.username, project.slug)
    ctx = service.connection.context(method="GET", path="/", headers={"authorization": f"Bearer {token}"},
                                     project=project.slug)
    current = governance.current.set(ctx)
    try:
        yield ctx
    finally:
        governance.current.reset(current)
