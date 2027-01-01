"""Experts that the members create, when an owner lets them (docs/design/custom-services.md, 4.2):
always personal, within the limits of each member, and deleted some time after they leave."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from documents import retention
from documents.models import Collection
from projects.members import add_members, remove_membership
from projects.models import Membership

from .conftest import experts_api, page_data, publish_markdown

pytestmark = pytest.mark.django_db
BACKEND = "accounts.auth.KeycloakBackend"
FORM = {"name": "Mis apuntes", "default_visibility": "restricted", "template": "study", "model": "llm-chat",
        "accept_terms": True, "allow_download": True}
TEXT = "# Apuntes\n\n## Convocatorias\n\nHay dos convocatorias por curso.\n"
# A member who is not an owner: their form has neither «Quién lo usa» nor the visibility.
MEMBER_FORM = {k: v for k, v in FORM.items() if k != "default_visibility"}


def login(client, user):
    client.force_login(user, backend=BACKEND)
    return client


def post(client, url, data):
    return client.post(url, json.dumps(data), content_type="application/json")


def let_members_create(project, allowed=True, offered=True):
    project.member_creation_allowed = ["experts"] if allowed else []
    project.member_creation_offered = ["experts"] if offered else []
    project.save()


def test_by_default_only_the_owners_create(client, world):
    create = experts_api(world.project)
    login(client, world.student)
    response = post(client, create, FORM)
    assert response.status_code == 403
    # To a member, the generic reason (the detail, only to who manages it: what queve gives of the project).
    assert "no puedes crear en este servicio" in response.json()["error"]["message"]
    # Approved by the administration but not let by an owner: the same.
    let_members_create(world.project, offered=False)
    assert post(client, create, FORM).status_code == 403
    data = page_data(world.student, world.project)
    assert not data["canCreate"] and not data["managed"]
    assert client.get(create).json()["can_create"] is False


def test_a_member_creates_a_personal_expert_that_only_they_see(client, world):
    let_members_create(world.project)
    create = experts_api(world.project)
    login(client, world.student)
    data = client.get(create + "?describe=true").json()
    assert data["can_create"] and data["member"]
    fields = {f["name"] for f in data["form"]}
    assert "scope" not in fields and "default_visibility" not in fields and "embed_origins" not in fields
    # Asking for "of the project" is refused: those fields are not theirs.
    refused = post(client, create, {**MEMBER_FORM, "scope": "project", "default_visibility": "public"})
    assert refused.status_code == 400 and "scope" in refused.json()["error"]["message"]
    assert post(client, create, MEMBER_FORM).status_code == 201
    mine = Collection.objects.get(name="Mis apuntes")
    assert mine.is_personal and mine.created_by == world.student.username and mine.default_visibility == "restricted"
    publish_markdown(world.student, mine, "Apuntes", TEXT)
    login(client, world.lead)
    assert mine.slug not in {c["id"] for c in page_data(world.lead, world.project)["usable"]}
    assert mine.slug not in {e["id"] for e in client.get(experts_api(world.project)).json()["data"]}
    # Its author manages it, and cannot make it of the project: their form has no such field.
    login(client, world.student)
    url = f"/api/queve/v1/experts/{mine.slug}"
    values = {f["name"]: f["value"] for f in client.get(url + "?describe=true").json()["form"]}
    refused = client.patch(url, json.dumps({**values, "scope": "project"}), content_type="application/json")
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "invalid_body"
    assert client.patch(url, json.dumps({**values, "name": "Mis notas"}), content_type="application/json").status_code == 200
    mine.refresh_from_db()
    assert mine.is_personal and mine.name == "Mis notas"
    # Nor the default expert of the project.
    default = experts_api(world.project) + "/default"
    assert client.put(default, json.dumps({"expert": mine.slug}), content_type="application/json").status_code == 403
    # If an owner stops letting the members create: they keep using it, but do not manage it.
    let_members_create(world.project, offered=False)
    assert client.get(f"/p/{world.project.address}/experts/{mine.slug}/").status_code == 200
    assert client.get(url).json()["manage"] is False
    assert client.patch(url, json.dumps({"name": "x"}), content_type="application/json").status_code == 403


def test_the_limits_of_each_member(client, world, settings):
    from documents import ingest
    from documents.tests.conftest import upload

    settings.DOCUMENTS_MEMBER_MAX_EXPERTS, settings.MEMBER_STORAGE_MB = 1, 1
    let_members_create(world.project)
    create = experts_api(world.project)
    login(client, world.student)
    assert post(client, create, MEMBER_FORM).status_code == 201
    response = post(client, create, {**MEMBER_FORM, "name": "Otro"})
    assert response.status_code == 409 and "el máximo de cada miembro" in response.json()["error"]["message"]
    assert not page_data(world.student, world.project)["canCreate"]
    assert client.get(create).json()["can_create"] is False
    mine = Collection.objects.get(name="Mis apuntes")
    with pytest.raises(ingest.IngestError, match="el espacio de cada miembro"):
        ingest.create_document(world.student, mine, upload("grande.md", "x" * (1024 * 1024 + 1)), title="Grande")
    # The owners keep the limits of the project only.
    login(client, world.lead)
    assert post(client, create, {**FORM, "name": "Del profesor", "scope": "personal"}).status_code == 201
    assert post(client, create, {**FORM, "name": "Otro del profesor", "scope": "personal"}).status_code == 201


def test_who_leaves_loses_their_personal_experts_some_days_later(world, settings):
    settings.RETENTION_LEFT_MEMBER_DAYS = 30
    let_members_create(world.project)
    mine = Collection.objects.create(project=world.project, name="Mío", created_by=world.student.username, scope="personal")
    theirs = Collection.objects.create(project=world.project, name="Del proyecto", created_by=world.student.username,
                                       scope="project")
    m = Membership.objects.get(project=world.project, user=world.student)
    remove_membership(None, m)
    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert mine.author_left_at is not None and theirs.author_left_at is None
    # Back before the time: it stays.
    add_members(None, world.project, [world.student.email])
    Membership.objects.filter(project=world.project, user=world.student).update(status="active")
    from documents.apps import member_back

    member_back(world.student.username, world.project.slug)
    mine.refresh_from_db()
    assert mine.author_left_at is None
    # Out again, and the time goes by: it is deleted.
    remove_membership(None, Membership.objects.get(project=world.project, user=world.student))
    assert retention.apply()["left_members_assistants"] == 0
    Collection.objects.filter(pk=mine.pk).update(author_left_at=timezone.now() - timedelta(days=31))
    assert retention.apply()["left_members_assistants"] == 1
    assert not Collection.objects.filter(pk=mine.pk).exists() and Collection.objects.filter(pk=theirs.pk).exists()

