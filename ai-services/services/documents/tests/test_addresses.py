"""The addresses of the portal (docs/design/addresses.md): every page of /p/<project>/ with the
identifier and with the name, the redirection to the main form, what is never redirected, and
the 404 for who cannot see something."""

import json

import pytest

from documents.models import Collection

from .conftest import publish_markdown

pytestmark = pytest.mark.django_db

# The addresses of queve (its pages, the names of the projects, their redirections, its shell): only installed
# (docs/service-development-guide.md, 8). Alone, what the documents serve by themselves.
ADDRESSES = "the addresses of queve: the pages of a project, its names and redirections, its shell"

API = {"content_type": "application/json", "HTTP_X_REQUESTED_WITH": "documents"}
TEXT = "# Normas\n\n## Convocatorias\n\nHay dos convocatorias por curso."

# Pages of a project, as its owner sees them (the project of the tests offers every service).
PROJECT_PAGES = ["", "usage", "api", "images", "speech", "transcription", "batch", "members/", "members/add",
                 "manage/", "jobs/", "experts/?list",
                 "experts/new"]


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


@pytest.fixture
def published(world, collection, gateway):
    guide = publish_markdown(world.lead, collection, "Guía", TEXT, visibility="public")
    notes = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    collection.public_approved, collection.embed_origins = True, "https://www.example.es"
    collection.save()
    return guide, notes


@pytest.fixture
def named(world):
    from projects import names

    names.grant(world.admin, world.project, "redes-ii", reason="Asignatura")
    return "redes-ii"


def assistant_pages(collection) -> list[str]:
    return ["", "manage/", "manage/settings", "docs/guia", "docs/apuntes", "manage/docs/apuntes/"]


@pytest.mark.in_queve(ADDRESSES)
def test_every_page_of_a_project_answers_with_the_identifier(client, world, collection, published):
    login(client, world.lead)
    base = f"/p/{world.project.slug}/"
    for rest in PROJECT_PAGES:
        assert client.get(base + rest).status_code == 200, rest
    for rest in assistant_pages(collection):
        assert client.get(f"{base}experts/{collection.slug}/{rest}").status_code == 200, rest
    login(client, world.admin)        # those only for the administration
    for rest in ("manage/edit", "manage/slots/new"):
        assert client.get(base + rest).status_code == 200, rest


@pytest.mark.in_queve(ADDRESSES)
def test_the_addresses_of_the_assistants_lead_to_those_of_the_experts_for_good(client, world, collection, published):
    """Before 27/11/2026 the experts were assistants, under /assistants/: links and webs that embed
    one keep working, with the same method (docs/design/addresses.md)."""
    base = f"/p/{world.project.slug}/"
    for old, new in ((f"{base}assistants/", f"{base}experts/"),
                     (f"{base}assistants/{collection.slug}/docs/guia?hl=3", f"{base}experts/{collection.slug}/docs/guia?hl=3"),
                     (f"{base}assistants/{collection.slug}/widget.js", f"{base}experts/{collection.slug}/widget.js"),
                     (f"{base}assistants.json", f"{base}experts.json"),
                     ("/admin/assistants/", "/admin/experts/"), ("/help/assistants", "/help/experts")):
        r = client.get(old)
        assert r.status_code == 301 and r["Location"] == new, old
    r = client.post(f"{base}assistants/{collection.slug}/ask?widget=1", "{}", content_type="application/json")
    assert r.status_code == 308 and r["Location"] == f"{base}experts/{collection.slug}/ask?widget=1"


@pytest.mark.in_queve(ADDRESSES)
def test_with_a_name_it_is_the_main_address_and_the_identifier_redirects(client, world, collection, published,
                                                                       named):
    login(client, world.lead)
    for rest in PROJECT_PAGES + [f"experts/{collection.slug}/{r}" for r in assistant_pages(collection)]:
        assert client.get(f"/p/{named}/{rest}").status_code == 200, rest
        r = client.get(f"/p/{world.project.slug}/{rest}")
        assert r.status_code == 302 and r["Location"] == f"/p/{named}/{rest}", rest
    # The addresses that the portal writes are the main ones.
    head = client.get(f"/api/queve/v1/projects/{named}/head").json()
    assert f"/p/{named}/usage" in [t["url"] for t in head["tabs"]] and f"/p/{world.project.slug}/usage" not in str(head)
    collection.refresh_from_db()                              # its project, read again: with its name
    assert collection.get_absolute_url() == f"/p/{named}/experts/{collection.slug}/"


@pytest.mark.in_queve(ADDRESSES)
def test_what_programs_frames_and_downloads_ask_for_is_never_redirected(client, world, collection, published, named,
                                                                       monkeypatch):
    monkeypatch.setattr("projects.history.gateway_rows", lambda p, since: [])
    login(client, world.lead)
    base = f"/p/{world.project.slug}/experts/{collection.slug}/"
    for rest in ("embed", "widget.js"):
        r = client.get(base + rest)
        assert r.status_code == 200, rest
    assert client.get(f"/p/{world.project.slug}/usage.csv").status_code == 200
    # The widget is published with the identifiers, which never change.
    assert f"/p/{world.project.slug}/experts/{collection.slug}/embed".encode() in client.get(
        base + "widget.js").content
    # Asking and searching are in the API, by the identifier of the expert, whatever its project is called.
    r = client.post(f"/api/queve/v1/experts/{collection.slug}/search", json.dumps({"query": "convocatorias"}), **API)
    assert r.status_code == 200 and r.json()["results"]


@pytest.mark.in_queve(ADDRESSES)
def test_a_form_is_served_with_the_identifier_without_a_redirection(client, world, named):
    login(client, world.lead)
    # (The forms of the pages are in the API now: the download of the history of use is one that stays in Django.)
    r = client.get(f"/p/{world.project.slug}/usage.csv")
    assert r.status_code == 200 and "Location" not in r


@pytest.mark.in_queve(ADDRESSES)
def test_a_retired_name_leads_to_the_identifier(client, world, named):
    from django.urls import reverse

    from projects import names

    login(client, world.lead)
    names.retire(world.admin, world.project)
    r = client.get(f"/p/{named}/usage")
    assert r.status_code == 302 and r["Location"] == f"/p/{world.project.slug}/usage"
    assert client.get(f"/p/{world.project.slug}/usage").status_code == 200
    assert reverse("project_usage", args=[world.project.slug]) == f"/p/{world.project.slug}/usage"


@pytest.mark.in_queve(ADDRESSES)
def test_not_found_for_who_is_not_a_member_and_for_unknown_addresses(client, world, named):
    login(client, world.outsider)
    for address in (world.project.slug, named):
        assert client.get(f"/p/{address}/").status_code == 404
        assert client.get(f"/p/{address}/usage").status_code == 404
    login(client, world.lead)
    assert client.get("/p/no-existe/").status_code == 404           # a name nobody has
    assert client.get("/p/0000000000/").status_code == 404          # an identifier nobody has
    assert client.get("/p/Redes/").status_code == 404               # neither an identifier nor a name
    assert client.get("/p/1abc/").status_code == 404


@pytest.mark.in_queve(ADDRESSES)
def test_an_assistant_only_answers_under_its_own_project(client, world, collection, published, named):
    other = Collection.objects.create(project=world.other, name="Otra asignatura", scope="project",
                                      created_by=world.other_lead.username)
    for who in (world.admin, world.other_lead, world.lead):
        login(client, who)
        for project in (world.project.slug, named):
            for rest in ("", "manage/", "embed", "widget.js"):
                assert client.get(f"/p/{project}/experts/{other.slug}/{rest}").status_code == 404, (who, rest)
            assert client.post(f"/p/{project}/experts/{other.slug}/ask", "{}", **API).status_code == 404
    # Nor the other way round, without an account.
    client.logout()
    assert client.get(f"/p/{world.other.slug}/experts/{collection.slug}/docs/guia").status_code == 404
    collection.refresh_from_db()
    assert client.get(collection.get_absolute_url() + "docs/guia").status_code == 200


@pytest.mark.parametrize("title", ["Search", "Embed", "Ask", "Widget.js", "Manage"])
def test_a_document_with_the_title_of_a_word_of_queve_opens(client, world, collection, gateway, title):
    doc = publish_markdown(world.lead, collection, title, TEXT, visibility="public")
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    page = client.get(doc.get_absolute_url())
    assert page.status_code == 200 and f"<title>{title} · " in page.content.decode()
    assert doc.get_absolute_url().endswith(f"/docs/{doc.slug}")


@pytest.mark.in_queve(ADDRESSES)
def test_the_default_assistant_of_a_project(client, world, collection, published):
    """/p/<project>/experts/ is a page of the shell ([[page]]): its component takes to the expert by default of the
    project who does not manage it (frontend/src/lists/ExpertsPage.tsx), with the list of the API."""
    url = f"/p/{world.project.slug}/experts/"
    listed = f"/api/queve/v1/projects/{world.project.slug}/experts"
    login(client, world.student)
    assert client.get(url).status_code == 200 and client.get(listed).json()["default"] is None
    login(client, world.lead)
    default = f"/api/queve/v1/projects/{world.project.slug}/experts/default"
    client.put(default, json.dumps({"expert": collection.slug}), content_type="application/json")
    assert Collection.default_of(world.project) == collection
    login(client, world.student)
    assert client.get(url).status_code == 200 and client.get(listed).json()["default"] == collection.slug
    client.logout()                                                 # without a session: to log in
    assert client.get(url).status_code == 302
    login(client, world.lead)
    client.put(default, json.dumps({"expert": None}), content_type="application/json")
    assert Collection.default_of(world.project) is None


@pytest.mark.in_queve(ADDRESSES)
def test_the_words_of_the_first_level(client, world):
    login(client, world.student)
    assert client.get("/projects/").url == "/" and client.get("/experts/").url == "/"
    for path in ("/calendar", "/settings", "/usage", "/jobs/"):
        assert client.get(path).status_code == 200, path
    assert client.get("/help/experts").status_code == 302          # to their part of the guide of the owners
    for path in ("/admin/", "/admin/projects/", "/admin/names/", "/admin/audit", "/admin/experts/"):
        assert client.get(path).status_code in (302, 403), path
    login(client, world.admin)
    for path in ("/admin/", "/admin/projects/", "/admin/projects/new", "/admin/names/", "/admin/audit",
                 "/admin/experts/", "/admin/jobs/"):
        assert client.get(path).status_code == 200, path
    for gone in ("/documents/", "/d/x", "/audit", "/tasks/run", "/oidc/authenticate/", "/projects/x/"):
        assert client.get(gone).status_code == 404, gone
