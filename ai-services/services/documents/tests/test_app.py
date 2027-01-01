"""The app of the collections in their own pages (documents/pages.py, own-pages@1): the same page for everybody at
every address of an expert, without the session, with the component of its kind and the build of the app from its
manifest; what the person may do, its bootstrap in the API (GET collections/{c}/app, documents/app.py)."""

import json
import re

import pytest
from django.contrib.staticfiles.storage import ManifestStaticFilesStorage
from django.test import Client

from documents.models import Collection

from .conftest import api, at, publish_markdown
from .conftest import feature_off, features_on

pytestmark = pytest.mark.django_db
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"


@pytest.fixture
def app_on(settings, tmp_path):
    features_on(settings)
    dist = tmp_path / "pages/documents"
    dist.mkdir(parents=True)
    (dist / "manifest.json").write_text(json.dumps({"src/main.tsx": {
        "file": "assets/app-abc.js", "css": ["assets/app-abc.css"], "isEntry": True}}))
    settings.SERVICE_PAGES_DIST = str(tmp_path / "pages")
    yield settings


@pytest.fixture
def published(world, collection, gateway):
    guide = publish_markdown(world.lead, collection, "Guía", TEXT, visibility="public")
    notes = publish_markdown(world.lead, collection, "Apuntes", TEXT)
    return guide, notes


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


def post(client, url, data):
    return client.post(url, json.dumps(data), **JSON_API)


def node(response) -> dict:
    """What the own page carries for its component (queve_service/pages.py, render)."""
    found = re.search(rb'<div id="queve-own-page" ([^>]*)>', response.content)
    assert found, response.content[:500]
    data = dict(re.findall(r'data-([a-z-]+)="([^"]*)"', found.group(1).decode()))
    return {**data, "attributes": json.loads(data["attributes"].replace("&quot;", '"'))}


def boot_api(query: str = "") -> str:
    """GET collections/{c}/app: the bootstrap of the app of the expert of the tests (`api` is its route as an expert)."""
    from .conftest import cid

    return f"/api/queve/v1/collections/{cid()}/app{query}"


def title(response) -> str:
    return re.search(rb"<title>(.*?)</title>", response.content).group(1).decode()


def test_on_the_expert_is_its_own_page_the_same_for_everybody(client, world, collection, published, app_on):
    login(client, world.student)
    r = client.get(at())
    assert r.status_code == 200 and "Set-Cookie" not in r and r["Cache-Control"] == "no-cache"
    assert b'src="/static/documents/assets/app-abc.js"' in r.content
    assert b'href="/static/documents/assets/app-abc.css"' in r.content
    assert b'href="/branding/colors.css"' in r.content
    found = node(r)
    assert found["element"] == "queve-expert" and found["project"] == world.project.slug
    assert found["attributes"] == {"collection": collection.slug} and "frame" not in found
    # Nothing of who looks at it: the same without a session, and a name only if it is public.
    assert Client().get(at()).content == r.content and title(r).startswith("Experto · ")
    # Its documents and its management are the same page: the app reads the path.
    for path in ("docs/apuntes?hl=3", "manage/", "manage/settings"):
        assert client.get(at(path)).content == r.content
    # A restricted document does not travel in the page.
    assert b"Hay dos convocatorias" not in client.get(at("docs/apuntes")).content
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    assert title(client.get(at())).startswith(f"{collection.name} · ")
    # Under another project, or another kind, there is none (never a redirection).
    assert client.get(at().replace(world.project.slug, world.other.slug)).status_code == 404
    assert client.get(at().replace("/experts/", "/notebooks/")).status_code == 404


def test_the_bootstrap_in_the_api_says_what_each_one_may_do(client, world, collection, published, app_on):
    login(client, world.student)
    data = client.get(boot_api()).json()
    assert data["mode"] == "page" and data["page"] == "assistant"
    assert data["base"] == at()
    assert data["assistant"]["id"] == collection.slug and data["assistant"]["hasDocuments"]
    assert data["viewer"] == {**data["viewer"], "anonymous": False, "member": True, "manage": False, "staff": False}
    assert data["features"]["documents_public"] and data["chatUrl"] == f"/p/{world.project.address}/chat/"
    login(client, world.lead)
    assert client.get(boot_api()).json()["viewer"]["manage"]
    # Without an account: nothing until what is public is approved; then, as anonymous.
    anonymous = Client()
    assert anonymous.get(boot_api()).status_code == 404
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    viewer = anonymous.get(boot_api()).json()["viewer"]
    assert viewer["anonymous"] and viewer["restrictedHidden"]


def test_the_bootstrap_says_where_to_report_a_problem_as_queve_does(client, world, published, app_on, monkeypatch):
    """null without a manager of the incidents (its form is a 404), and that of the portal if queve cannot be asked."""
    from documents import app

    login(client, world.student)
    cau = "https://cau.example.org/nueva"
    for shell, expected in (({"report_url": None}, None), ({"report_url": cau}, cau), ({}, "/report/")):
        monkeypatch.setattr(app, "_shell", lambda shell=shell: shell)
        assert client.get(boot_api()).json()["reportUrl"] == expected


def test_a_public_document_carries_its_text_for_who_reads_without_javascript(client, world, collection, published,
                                                                             app_on):
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    r = Client().get(at("docs/guia"))
    assert title(r).startswith("Guía · ") and b"Hay dos convocatorias" in r.content and b'id="convocatorias"' in r.content
    r = Client().get(at("docs/apuntes"))
    assert b"Hay dos convocatorias" not in r.content and b"Apuntes" not in r.content


class LenientManifest(ManifestStaticFilesStorage):
    """The manifest of Django without collectstatic: what is not in it keeps its name."""

    def stored_name(self, name):
        try:
            return super().stored_name(name)
        except ValueError:
            return name


def test_the_entry_keeps_the_name_that_vite_gave_it(client, world, published, app_on, settings):
    """With the manifest of Django (production), the entry is not renamed again: its chunks import
    it by the name of Vite, and two names would load React twice."""
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {"BACKEND": f"{__name__}.LenientManifest"}}
    assert b'src="/static/documents/assets/app-abc.js"' in client.get(at()).content


def test_without_build_the_page_still_says_what_it_is(client, world, published, app_on, settings, tmp_path):
    settings.SERVICE_PAGES_DIST = settings.STANDALONE_STATIC = str(tmp_path / "missing")
    r = client.get(at())
    assert r.status_code == 200 and b'src="/static/documents/app.js"' in r.content


@pytest.mark.in_queve("a token of management of queve (projects.tokens)")
def test_a_new_expert_and_my_documents(client, world, published, app_on):
    """The pages of a project without a collection in their address: their component asks its bootstrap by the project
    (GET projects/{p}/app)."""
    base = f"/p/{world.project.slug}/"
    r = Client().get(base + "experts/new")
    assert r.status_code == 200 and node(r)["attributes"] == {"page": "new"} and title(r).startswith("Nuevo experto")
    login(client, world.lead)
    data = client.get(f"/api/queve/v1/projects/{world.project.slug}/app?page=new").json()
    assert data["page"] == "new" and data["collection"] is None
    login(client, world.student)
    r = client.get(f"/api/queve/v1/projects/{world.project.slug}/app?page=new")
    assert r.status_code == 403
    r = Client().get(base + "documents/")
    assert r.status_code == 200 and node(r)["element"] == "queve-my-documents"
    data = client.get(f"/api/queve/v1/projects/{world.project.slug}/app?page=my_documents").json()
    assert data["assistant"]["id"] == Collection.objects.get(kind="my_documents", created_by=world.student.username).slug
    assert client.get(f"/api/queve/v1/projects/{world.project.slug}/app?page=other").status_code == 400
    # Only for the person of a token of context: without a credential, 401; another web (a key, a token of
    # management: not a person in a page), 403 (openapi.yaml, getProjectApp).
    r = Client().get(f"/api/queve/v1/projects/{world.project.slug}/app?page=new")
    assert r.status_code == 401, r.content
    from datetime import timedelta

    from django.utils import timezone
    from projects import tokens

    token = tokens.create(world.lead, name="Pruebas", scopes=["experts:read"], project=world.project,
                          expires_at=timezone.now() + timedelta(days=1))[1]
    r = Client().get(f"/api/queve/v1/projects/{world.project.slug}/app?page=new", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert r.status_code == 403, r.content


# The JSON of the use (documents/views_api.py)

def test_the_documents_that_each_one_can_read(client, world, collection, published, app_on):
    login(client, world.student)
    data = client.get(api("documents")).json()["data"]
    assert [d["title"] for d in data] == ["Guía", "Apuntes"]
    assert data[0] == {**data[0], "slug": "guia", "kind": "md", "public": False, "downloadable": True,
                       "url": "http://testserver" + at("docs/guia")}
    # Who is not in the project reads nothing until what is public is approved.
    login(client, world.other_student)
    assert client.get(api("documents")).status_code == 404
    Collection.objects.filter(pk=collection.pk).update(public_approved=True)
    assert [d["title"] for d in client.get(api("documents")).json()["data"]] == ["Guía"]
    client.logout()
    data = client.get(api("documents")).json()["data"]
    assert [d["title"] for d in data] == ["Guía"] and data[0]["public"]
    Collection.objects.filter(pk=collection.pk).update(allow_download=False)
    assert not client.get(api("documents")).json()["data"][0]["downloadable"]
    # Who manages it can always download.
    login(client, world.lead)
    assert all(d["downloadable"] for d in client.get(api("documents")).json()["data"])


def test_one_document_with_its_index_and_its_text(client, world, collection, published, app_on):
    login(client, world.student)
    notes = published[1]
    data = client.get(api(f"documents/{notes.pk}")).json()
    assert data["title"] == "Apuntes" and data["version"] == 1 and data["norm"] is None and not data["official"]
    assert 'id="convocatorias"' in data["html"] and {"level": 2, "title": "Convocatorias", "anchor": "convocatorias"} in data["outline"]
    assert client.get(api("documents/999999")).status_code == 404
    client.logout()
    assert client.get(api(f"documents/{notes.pk}")).status_code == 404      # the API does not ask to log in
    login(client, world.other_student)
    assert client.get(api(f"documents/{notes.pk}")).status_code == 404


def test_the_json_of_the_use_with_the_documents_off(client, world, published, settings):
    feature_off(settings, "documents")
    login(client, world.student)
    assert client.get(api("documents")).json()["error"]["code"] == "feature_disabled"
    assert client.get(api(f"documents/{published[1].pk}")).status_code == 404


# Inside another web (documents/pages.py, embedded; documents/embed.py)

def test_the_embedding_is_its_own_page_only_in_the_authorised_webs(client, world, collection, published, app_on):
    Collection.objects.filter(pk=collection.pk).update(public_approved=True, embed_origins="https://web.example.org")
    r = Client().get(at("embed"))
    assert r.status_code == 200 and r["Content-Security-Policy"] == "frame-ancestors 'self' https://web.example.org"
    assert "X-Frame-Options" not in r
    found = node(r)
    assert found["frame"] == "1" and found["attributes"] == {"collection": collection.slug, "embed": "1"}
    # Its bootstrap: anonymous without the person entering in the frame (a session of queve does not count there).
    data = Client().get(boot_api("?embed=1&widget=1")).json()
    assert data["mode"] == "embed" and data["viewer"]["anonymous"] and data["embed"]["origins"] == ["https://web.example.org"]
    assert not data["embed"]["login"]
    # Its requests say so: only what is public.
    assert [d["title"] for d in Client().get(api("documents?widget=1")).json()["data"]] == ["Guía"]
    # Without webs, or without approval, there is nothing to embed.
    Collection.objects.filter(pk=collection.pk).update(embed_origins="")
    assert Client().get(at("embed")).status_code == 404 and Client().get(boot_api("?embed=1")).status_code == 404
    Collection.objects.filter(pk=collection.pk).update(embed_origins="https://web.example.org", public_approved=False)
    assert Client().get(at("embed")).status_code == 404


def test_the_script_of_the_floating_button(client, world, collection, published, app_on, settings):
    Collection.objects.filter(pk=collection.pk).update(public_approved=True, embed_origins="https://web.example.org")
    script = client.get(at("widget.js")).content.decode()
    assert f'"{getattr(settings, "PUBLIC_URL", "")}/p/{world.project.slug}/experts/{collection.slug}/embed"' in script
    assert "queve:expand" in script and "queve:shrink" in script and "event.source !== frame.contentWindow" in script
    Collection.objects.filter(pk=collection.pk).update(embed_origins="")
    assert client.get(at("widget.js")).status_code == 404


# Embedded with an account: the person enters in a window of queve (/frame-login, of the portal), which hands the
# frame its token of context (frontend/src/app/embed.ts).

WEB = "https://web.example.org"
JSON_API = {"HTTP_X_REQUESTED_WITH": "documents", "content_type": "application/json"}


@pytest.fixture
def embeddable(world, collection, published):
    Collection.objects.filter(pk=collection.pk).update(public_approved=True, embed_origins=WEB, embed_members=True)
    collection.refresh_from_db()
    return collection


def test_inside_the_frame_the_person_who_entered_asks_as_a_member(client, world, embeddable, app_on, gateway):
    assert Client().get(boot_api("?embed=1")).json()["embed"]["login"]
    login(client, world.student)
    data = client.get(boot_api("?embed=1&widget=1")).json()
    assert data["viewer"]["anonymous"] is False and data["viewer"]["member"]
    # The frame reads what the person reads, and asks as a member: paid from their part of the project.
    assert [d["title"] for d in client.get(api("documents?widget=1")).json()["data"]] == ["Guía", "Apuntes"]
    events = client.post(api("ask?widget=1"), json.dumps({"question": "¿Cuántas convocatorias hay?", "stream": True}),
                         **JSON_API)
    b"".join(events.streaming_content)
    _, payer, *_ = next(c for c in gateway.calls if c[0] == "stream")
    assert (payer.project, payer.subject) == (world.project.slug, world.student.username) and not payer.public
    from documents.models import QuestionLog

    log = QuestionLog.objects.get(operation="ask")
    assert log.channel == "widget" and not log.anonymous


def test_embeddable_with_an_account_needs_the_approval_and_a_project_assistant(client, world, collection, app_on):
    from documents.forms import CollectionForm

    form = CollectionForm(instance=collection)
    values = {name: form[name].value() for name in form.fields if name != "accept_terms"}
    personal = CollectionForm({**values, "accept_terms": True, "scope": "personal", "embed_members": True,
                               "default_visibility": "restricted"}, instance=collection)
    assert not personal.is_valid() and "embed_members" in personal.errors
    login(client, world.lead)
    r = client.patch(api(), json.dumps({**values, "accept_terms": True, "embed_members": True, "chat_opens_at": "",
                                        "chat_closes_at": ""}), content_type="application/json")
    assert r.status_code == 200 and r.json()["public"]["requested"]
    # Until it is approved, there is nothing to embed.
    Collection.objects.filter(pk=collection.pk).update(embed_origins=WEB)
    assert client.get(at("embed")).status_code == 404
