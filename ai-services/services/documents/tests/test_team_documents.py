"""The documents of the team (access.team_documents): what an owner or an editor converts with a batch in a shared project is
of all of them, and of nobody else. What a consumer converts, and what anybody attaches in their chat, stays only theirs. An
editor of queve-nano comes here with the role `owner`, as an owner does (queve_service: ctx.role)."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from django.utils import timezone

from documents import access, governance, retention, storage
from documents.access import RULES, Identity, Kind
from documents.batch import order, result
from documents.batch.hooks import Documents
from documents.governance import JobRefused
from documents.models import Collection, Document

from .alone import changed, context_token, double, remove_member
from .conftest import add_member, boot, features_on, key_of, make_user, open_project, upload

pytestmark = pytest.mark.django_db
API = "/api/queve/v1/"
NOTES = "# Apuntes de redes\n\nEl protocolo TCP garantiza la entrega ordenada.\n"
PDF = (Path(__file__).with_name("pdfs") / "columns.pdf").read_bytes()
PLAIN = {"summary": "false", "card": "false", "references": "false"}


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


@pytest.fixture
def editor(world):
    """Another one who manages the project: an editor."""
    person = make_user("editora@example.org")
    add_member(world.project, person, "owner")
    return person


def read(part: dict) -> bytes:
    """What the worker answers to the reading of a PDF."""
    return json.dumps({"markdown": "# Leído\n\nEl texto del PDF.\n", "errors": []}).encode() if part["kind"] == "documents.pages" else b"{}"


def run(job_id: str) -> None:
    """A batch carried to its end, with its state in its job, as queve keeps it (the double has it apart)."""
    fake = double()
    fake.states[job_id] = dict(fake.jobs[job_id].get("metadata") or {})
    fake.run(job_id, read)
    fake.jobs[job_id]["metadata"] = fake.states[job_id]


def converted(user, project, name: str = "apuntes.md", data: bytes = NOTES.encode(), **params):
    """A batch of one document, ordered by the person and carried to its end."""
    job = order.create(governance.caller(project, user), [(name, data)], {**PLAIN, **params})
    run(job.id)
    return governance.jobs().get(job.id)


def team_of(project) -> Collection | None:
    return Collection.objects.filter(kind=Kind.TEAM_DOCUMENTS, project_id=project.slug).first()


@pytest.fixture
def theirs(world, editor, gateway):
    """A document that the owner converted for the team."""
    converted(world.lead, world.project)
    return team_of(world.project).documents.get()


def get(client, user, path: str):
    client.force_login(user)
    return client.get(path)


# -- Where each thing goes ---------------------------------------------------------------------------------------------

def test_the_rules_of_the_documents_of_the_team():
    team = RULES[Kind.TEAM_DOCUMENTS]
    assert team.available and team.managers and team.private and team.service is None and team.auto_publish
    assert not (team.shared or team.public or team.project_experts or team.indexed or team.chat)
    assert access.kinds(managers=True) == [Kind.TEAM_DOCUMENTS]


def test_a_batch_of_who_manages_a_shared_project_is_of_the_team(world, editor, theirs):
    team = theirs.collection
    assert (team.scope, team.created_by) == ("project", "") and not team.is_personal
    assert theirs.current_version.status == "published" and not theirs.current_version.chunks.exists()
    job = converted(editor, world.project, "otro.md", b"# Otro\n\nTexto.\n")
    assert job.params["team"] is True and team.documents.count() == 2           # one for the project
    assert access.my_documents(world.lead, world.project, create=False) is None


def test_what_a_consumer_converts_stays_only_theirs(world, editor, gateway):
    job = converted(world.student, world.project)
    assert job.params["team"] is False and team_of(world.project) is None
    mine = access.my_documents(world.student, world.project, create=False)
    assert mine.documents.count() == 1
    for user in (world.lead, editor, world.admin):
        assert not access.can_use(Identity(user), mine)


def test_in_a_personal_project_nothing_changes(world, gateway):
    own = open_project(name="Personal")
    own.personal_of = world.lead
    own.save()
    add_member(own, world.lead, "owner")
    converted(world.lead, own)
    assert team_of(own) is None and access.team_documents(world.lead, own) is None
    assert access.my_documents(world.lead, own, create=False).documents.count() == 1


@pytest.mark.parametrize("now", ["true", "false"])
def test_what_is_attached_in_the_chat_is_never_of_the_team(client, world, editor, gateway, now):
    """Nor its job, which says so for whoever shows the jobs of the team."""
    window = f"/p/{world.project.slug}/documents/chat/"
    client.force_login(world.lead)
    made = client.post(window + "process", {"file": upload("adjunto.pdf", PDF), "now": now})
    assert made.status_code == 201, made.content
    job = made.json()["id"]
    run(job)
    assert governance.jobs().get(job).params["team"] is False and team_of(world.project) is None
    mine = access.my_documents(world.lead, world.project, create=False)
    document = mine.documents.get()
    assert client.get(f"{window}docs/{document.pk}").status_code == 200
    # What is done again with it goes on being only theirs.
    redone = order.again(governance.caller(world.project, world.lead), [document.pk], PLAIN, "repeat")
    run(redone.id)
    assert redone.params["team"] is False and team_of(world.project) is None and mine.documents.get().pk == document.pk
    for user in (editor, world.student, world.admin):
        assert get(client, user, f"{API}collections/{mine.slug}/documents/{document.pk}").status_code == 404


def test_the_same_file_attached_in_the_chat_and_then_in_a_batch(client, world, gateway):
    """The attachment is not «already converted» for the team, nor the document of the team for the chat."""
    client.force_login(world.lead)
    job = client.post(f"/p/{world.project.slug}/documents/chat/process", {"file": upload("a.pdf", PDF)}).json()["id"]
    run(job)
    found = converted(world.lead, world.project, "a.pdf", PDF)
    assert [r["reused"] for r in result.table(found)] == [False]
    mine = access.my_documents(world.lead, world.project, create=False)
    assert mine.documents.count() == team_of(world.project).documents.count() == 1


def test_what_is_only_of_somebody_is_not_copied_to_the_team(client, world, theirs):
    converted(world.lead, world.project, "b.md", b"# B\n\nTexto.\n", origin="chat")
    mine = access.my_documents(world.lead, world.project, create=False)
    client.force_login(world.lead)
    answer = client.post(f"{API}collections/{theirs.collection.slug}/documents/copy",
                         json.dumps({"from": mine.slug, "documents": [mine.documents.get().pk]}), content_type="application/json")
    assert answer.status_code == 403 and theirs.collection.documents.count() == 1


def test_a_batch_by_the_api_of_the_jobs(world, editor, gateway):
    """As queve passes it on, with its files; its summary says whose it is."""
    for user, team in ((editor, True), (world.student, False)):
        made = double().order("documents", PLAIN, {"file": ("a.md", "text/markdown", NOTES.encode())}, token=context_token(user, world.project))
        job = governance.jobs().get(made["job"])
        assert job.params["team"] is team and Documents().summary(job)["team"] is team
    assert team_of(world.project).documents.count() == 1


# -- Who sees them -----------------------------------------------------------------------------------------------------

def test_only_the_owners_and_the_editors_reach_them(world, editor, theirs):
    team = theirs.collection
    for user in (world.lead, editor):
        who = Identity(user)
        assert access.can_use(who, team) and access.can_manage(user, team) and access.is_member(who, team)
        assert access.visible_collection(who, team.slug) == team
        assert list(access.readable_documents(who)) == [theirs]
        assert not access.usable_ids(who, governance.project(world.project.slug)) and team not in access.usable_collections(who)
    for user in (world.student, world.admin, world.other_lead, world.other_student, world.outsider):
        who = Identity(user)
        assert not access.can_use(who, team) and not access.can_manage(user, team) and not access.is_member(who, team)
        assert access.visible_collection(who, team.slug) is None and not access.readable_documents(who).exists()
        assert access.team_documents(user, world.project) is None
    # Though somebody made it public, as an expert.
    Collection.objects.filter(pk=team.pk).update(public_approved=True, default_visibility="public", api_access=True)
    team.refresh_from_db()
    for who in (Identity(), Identity(world.student), Identity(within=world.project.slug, integration=True)):
        assert not access.can_use(who, team) and not access.readable_documents(who).exists()


def paths(document) -> list[str]:
    team = f"{API}collections/{document.collection.slug}"
    return [team, f"{team}/app", f"{team}/documents", *(f"{team}/documents/{document.pk}{rest}" for rest in (
        "", "/original", "/versions", "/versions/1", "/versions/1/original"))]


def test_the_api_with_the_token_and_with_the_key_of_each_one(client, world, editor, theirs):
    answers = {}
    for name, user in {"owner": world.lead, "editor": editor, "consumer": world.student, "admin": world.admin}.items():
        client.force_login(user)
        answers[name] = [client.get(path).status_code for path in paths(theirs)]
    assert answers["owner"] == answers["editor"] and set(answers["owner"]) <= {200, 405}
    assert set(answers["consumer"]) | set(answers["admin"]) <= {404, 405}
    for user, status in ((world.lead, 200), (editor, 200), (world.student, 404)):
        auth = {"HTTP_AUTHORIZATION": f"Bearer {key_of(user, world.project)}"}
        for path in paths(theirs)[2:5]:
            assert client.get(path, **auth).status_code == status, (user.email, path)
    # The key of the same owner in another project.
    add_member(world.other, world.lead, "owner")
    auth = {"HTTP_AUTHORIZATION": f"Bearer {key_of(world.lead, world.other)}"}
    assert client.get(paths(theirs)[2], **auth).status_code == 404
    client.logout()
    assert {client.get(path).status_code for path in paths(theirs)} <= {404, 405}


def test_a_consumer_changes_and_searches_nothing_of_them(client, world, theirs):
    team = f"{API}collections/{theirs.collection.slug}"
    client.force_login(world.student)
    for method, path, body in (("POST", f"{team}/search", {"query": "TCP"}), ("POST", f"{team}/ask", {"question": "¿TCP?"}),
                               ("PATCH", f"{team}/documents/{theirs.pk}/versions/1", {"markdown": "x"}),
                               ("DELETE", f"{team}/documents/{theirs.pk}", None),
                               ("POST", f"{team}/documents/batch", {"action": "remove", "documents": [theirs.pk]})):
        assert client.generic(method, path, json.dumps(body), content_type="application/json").status_code == 404, path
    with pytest.raises(JobRefused) as refused:
        order.again(governance.caller(world.project, world.student), [theirs.pk], PLAIN, "rebuild")
    assert refused.value.status == 404 and Document.objects.filter(pk=theirs.pk).exists()


def test_an_editor_corrects_downloads_sends_and_deletes_what_another_converted(client, world, editor, collection, theirs):
    team = f"{API}collections/{theirs.collection.slug}"
    client.force_login(editor)
    listed = client.get(f"{team}/documents").json()["data"]
    assert [d["id"] for d in listed] == [theirs.pk] and listed[0]["uploaded_by"] == double().people[world.lead.username]["name"]
    assert listed[0]["url"].endswith(f"/p/{world.project.slug}/documents/team/docs/{theirs.slug}")
    fixed = client.patch(f"{team}/documents/{theirs.pk}/versions/1", json.dumps({"markdown": "# Apuntes\n\nCorregido.\n"}),
                         content_type="application/json")
    assert client.get(f"{team}/documents").json()["data"][0]["corrected_by"] == double().people[editor.username]["name"]
    assert fixed.status_code == 200 and client.post(f"{team}/documents/{theirs.pk}/versions/1/publish").status_code == 200
    assert b"".join(client.get(f"{team}/documents/{theirs.pk}/original").streaming_content) == NOTES.encode()
    # With the corrections, in a batch of their own.
    again = order.again(governance.caller(world.project, editor), [theirs.pk], PLAIN, "rebuild")
    run(again.id)
    assert again.params["team"] is True
    assert any(b"Corregido." in data for name, data in double().files[again.id].items() if name.endswith(".md"))
    sent = client.post(f"{API}experts/{collection.slug}/documents/copy",
                       json.dumps({"from": theirs.collection.slug, "documents": [theirs.pk]}), content_type="application/json")
    assert sent.status_code == 201, sent.content
    assert client.delete(f"{team}/documents/{theirs.pk}").status_code == 204 and not theirs.collection.documents.exists()


def test_the_name_of_who_uploaded_it_is_left_out_if_it_is_not_known(client, world, editor, theirs):
    double().people[world.lead.username]["name"] = ""
    changed()
    assert get(client, editor, f"{API}collections/{theirs.collection.slug}/documents").json()["data"][0]["uploaded_by"] == ""


def test_who_stops_being_an_editor_stops_seeing_them(client, world, editor):
    job = converted(editor, world.project, "a.pdf", PDF)
    document = team_of(world.project).documents.get()
    client.force_login(editor)
    batch = f"{API}batches/{job.id}/documents"

    def statuses():
        auth = {"HTTP_AUTHORIZATION": f"Bearer {context_token(editor, world.project)}"}
        return [client.get(path, **auth).status_code for path in (paths(document)[2], batch, f"{batch}/1/result")]

    assert statuses() == [200, 200, 200]
    add_member(world.project, editor, "member")
    assert statuses() == [404, 404, 404]
    assert access.team_documents(editor, world.project) is None
    assert "team" not in boot(client, f"/p/{world.project.slug}/documents/")["collection"]
    remove_member(world.project, editor)
    assert not access.can_use(Identity(editor), document.collection)
    assert team_of(world.project).documents.count() == 1                        # it stays for the others


def test_what_was_ordered_for_the_team_reaches_it_though_who_ordered_it_is_a_consumer_now(world, editor, gateway):
    job = order.create(governance.caller(world.project, editor), [("a.pdf", PDF)], PLAIN)
    add_member(world.project, editor, "member")
    run(job.id)
    assert team_of(world.project).documents.count() == 1
    assert access.my_documents(editor, world.project, create=False) is None


# -- The page ----------------------------------------------------------------------------------------------------------

def test_the_page_says_where_those_of_the_team_are_only_to_who_manages_the_project(client, world, theirs):
    page = f"/p/{world.project.slug}/documents/"
    team = theirs.collection
    assert team.get_absolute_url() == f"{page}team/"
    client.force_login(world.lead)
    for path in ("", "team/", f"team/docs/{theirs.slug}", f"team/manage/docs/{theirs.slug}/v/1/review"):
        found = boot(client, page + path)["collection"]
        assert found["kind"] == "my_documents" and found["id"] != team.slug
        assert found["team"] == {"id": team.slug, "base": f"{page}team/"}
    client.force_login(world.student)
    for path in ("", f"team/docs/{theirs.slug}"):
        response = client.get(page + path)
        assert response.status_code == 200 and theirs.title.encode() not in response.content    # the same for everybody
        assert "team" not in boot(client, page + path)["collection"]


# -- Their room, their time and their end ------------------------------------------------------------------------------

def test_the_team_has_one_room(world, editor, theirs, settings):
    from documents import ingest

    settings.DOCUMENTS_MY_DOCUMENTS_MB = 0
    with pytest.raises(ingest.IngestError, match="equipo"):
        ingest.check_space(theirs.collection, 10)
    with pytest.raises(JobRefused, match="equipo"):
        order.create(governance.caller(world.project, editor), [("b.md", b"# B\n\nTexto.\n")], PLAIN)


def test_they_go_after_their_days_without_use_by_anybody(client, world, editor, theirs, settings):
    old = timezone.now() - timedelta(days=settings.DOCUMENTS_MY_DOCUMENTS_DAYS + 1)
    Document.objects.filter(pk=theirs.pk).update(used_at=old)
    assert get(client, editor, f"{API}collections/{theirs.collection.slug}/documents/{theirs.pk}").status_code == 200
    assert retention.apply()["my_documents_unused"] == 0
    Document.objects.filter(pk=theirs.pk).update(used_at=old)
    assert retention.apply()["my_documents_unused"] == 1 and not theirs.collection.documents.exists()


def test_they_stay_when_who_converted_them_leaves_or_is_forgotten(client, world, editor, theirs, queve, settings):
    remove_member(world.project, world.lead)
    assert queve.emit("member.removed", world.project.slug, {"subject": world.lead.username, "person": 1})[0] == 200
    later = timezone.now() + timedelta(days=getattr(settings, "RETENTION_LEFT_MEMBER_DAYS", 30) + 1)
    Document.objects.filter(pk=theirs.pk).update(used_at=later)
    retention.apply(later)
    assert queve.emit("person.deleted", "", {"subject": world.lead.username, "person": 1})[0] == 200
    shown = get(client, editor, f"{API}collections/{theirs.collection.slug}/documents").json()["data"]
    assert [d["uploaded_by"] for d in shown] == [""]
    assert not theirs.versions.exclude(created_by="").exists()


def test_they_go_with_the_project(world, theirs, queve):
    path = theirs.current_version.original_path
    assert storage.exists(path)
    team = theirs.collection
    assert queve.emit("project.deleting", world.project.slug)[0] == 200
    assert not Collection.objects.filter(pk=team.pk).exists() and not Document.objects.filter(pk=theirs.pk).exists()
    assert not [f for f in queve.connection.objects.root.rglob("*") if f.is_file() and f"c{team.pk}/" in str(f)]


def test_who_cannot_use_the_service_is_told_so_and_who_can_change_it(world):
    world.project.services_offered = [s for s in world.project.services_offered if s != "documents"]
    world.project.save()
    with pytest.raises(JobRefused, match="un propietario puede permitirlo"):
        order.create(governance.caller(world.project, world.student), [("a.md", NOTES.encode())], {})


@pytest.mark.django_db(transaction=True)
def test_the_migration_goes_back_and_forth_and_touches_no_document():
    """What was in «My documents» stays there, and going back loses nothing of the team either."""
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    def migrate(name: str):
        executor = MigrationExecutor(connection)
        executor.migrate([("documents", name)])
        return MigrationExecutor(connection).loader.project_state([("documents", name)]).apps.get_model("documents", "Collection")

    before, after = "0002_documentversion_embedding_model", "0003_team_documents"
    try:
        old = migrate(before)
        for person in ("ana", "luis"):
            old.objects.create(project_id="1abcdefghj", kind="my_documents", name="M", created_by=person, scope="personal",
                               slug=f"1{person:0<9}")
        new = migrate(after)
        new.objects.create(project_id="1abcdefghj", kind="team_documents", name="T", scope="project", slug="1teamteam1")
        assert migrate(before).objects.count() == 3
    finally:
        new = migrate(after)
    assert sorted(new.objects.values_list("kind", "created_by")) == [
        ("my_documents", "ana"), ("my_documents", "luis"), ("team_documents", "")]
