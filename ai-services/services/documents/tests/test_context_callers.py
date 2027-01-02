"""The API of the experts, of the collections and of the notebooks with a token of context (documents/api/callers.py;
docs/design/software-architecture.md, 2.5): the person of the token, as with the session, only in the project of the
token and without the CSRF token. The session and the CSRF still work as before (test_experts_api.py)."""

from __future__ import annotations

import pytest
from django.test import Client

from .test_experts_api import Api, code, make_public, published  # noqa: F401 - the fixture
from .conftest import INSTALLED, add_member, context_token as token_of, features_on, key_of

pytestmark = pytest.mark.django_db
# The tests that look at the identity of queve (its tokens, their signature and their audit; docs/backlog/
# service-sdk.md, 17 and 24): only installed. The others, alone: the double gives the token of context of each person.
IDENTITY = "the tokens of context of the identity of queve: their signature, their kinds and their audit"


@pytest.fixture(autouse=True)
def signing(settings):
    if INSTALLED:
        from tests.test_context_tokens import new_key

        settings.CONTEXT_KEY, settings.CONTEXT_KEY_PREVIOUS = new_key(), ""
    features_on(settings)


def api_of(token: str) -> Api:
    """Without the session: a browser that enforces the CSRF token, as a component outside the pages would be."""
    return Api(Client(enforce_csrf_checks=True), token)


def test_a_member_reads_searches_and_asks_with_the_token(world, collection, published):  # noqa: F811
    api = api_of(token_of(world.student, world.project))
    assert [e["id"] for e in api("GET", "experts").json()["data"]] == [collection.slug]
    assert api("GET", f"experts/{collection.slug}").status_code == 200
    # Without X-Requested-With nor the CSRF token: there is no cookie to protect.
    found = api("POST", f"experts/{collection.slug}/search", {"query": "convocatorias por curso"})
    assert found.status_code == 200 and found.json()["results"]
    asked = api("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"})
    assert asked.status_code == 200 and asked.json()["found"]


@pytest.mark.in_queve(IDENTITY)
def test_an_owner_manages_with_the_token_without_the_csrf_token(world, collection, published):  # noqa: F811
    from audit.models import AuditEvent
    from identity import context

    api = api_of(token_of(world.lead, world.project))
    changed = api("PATCH", f"experts/{collection.slug}", {"name": "Redes II"})
    assert changed.status_code == 200 and changed.json()["name"] == "Redes II"
    event = AuditEvent.objects.order_by("-pk").first()
    assert event.actor == world.lead and event.details["via"] == "context-token"
    assert event.details["client"] == context.QUEVE
    # As with the session: a member does not manage.
    refused = api_of(token_of(world.student, world.project))("PATCH", f"experts/{collection.slug}", {"name": "Otro"})
    assert refused.status_code in (403, 404)


def test_the_token_reaches_only_its_project(world, collection, published):  # noqa: F811
    # A member of both projects, with the token of the other one.
    add_member(world.other, world.student)
    api = api_of(token_of(world.student, world.other))
    assert api("GET", f"experts/{collection.slug}").status_code == 404
    assert api("GET", f"projects/{world.project.slug}/experts").status_code == 404
    assert api("GET", "experts").json()["data"] == []
    assert api_of(token_of(world.student, world.project))("GET", f"experts/{collection.slug}").status_code == 200
    # Even what is public of another project is used as anybody uses it, not as the person.
    make_public(collection)
    assert api("GET", f"experts/{collection.slug}").status_code == 404


@pytest.mark.in_queve(IDENTITY)
def test_a_visitor_uses_what_is_public_with_their_account(world, collection, published, settings):  # noqa: F811
    """Anybody with an account gets a token of visitor (identity/context.holder): what is public, as with the session
    before, without the limits of an anonymous visitor; a project that does not exist, nothing, as one that exists."""
    from identity import context
    from identity.context import VISITOR, Grant

    visitor = api_of(context.issue(Grant(world.outsider, VISITOR, slug=world.project.slug))[0])
    assert visitor("GET", f"experts/{collection.slug}").status_code == 404
    make_public(collection)
    settings.DOCUMENTS_VISITOR_PER_MINUTE = 1
    for _ in range(2):
        asked = visitor("POST", f"experts/{collection.slug}/ask", {"question": "¿Cuántas convocatorias hay?"})
        assert asked.status_code == 200
    assert visitor("PATCH", f"experts/{collection.slug}", {"name": "Otro"}).status_code == 403
    nowhere = api_of(context.issue(Grant(world.outsider, VISITOR, slug="9zzzzzzzzz"))[0])
    assert nowhere("GET", f"experts/{collection.slug}").status_code == 404
    assert nowhere("GET", "projects/9zzzzzzzzz/experts").status_code == 404


@pytest.mark.in_queve(IDENTITY)
def test_the_administration_manages_with_its_token_in_any_project(world, collection, published):  # noqa: F811
    from identity import context
    from identity.context import holder

    admin = api_of(context.issue(holder(world.admin, world.project))[0])
    changed = admin("PATCH", f"experts/{collection.slug}", {"name": "Redes II"})
    assert changed.status_code == 200 and changed.json()["name"] == "Redes II"


def test_what_the_person_can_is_that_of_now(world, collection, published):  # noqa: F811
    token = token_of(world.student, world.project)
    add_member(world.project, world.student, status="suspended")
    assert api_of(token)("GET", f"experts/{collection.slug}").status_code == 404


@pytest.mark.in_queve(IDENTITY)
@pytest.mark.parametrize("bad", ["expired", "another key", "changed", "another issuer", "unknown person"])
def test_a_token_that_is_not_valid_is_refused(world, collection, published, settings, bad):  # noqa: F811
    import time

    from identity import context
    from projects.models import Membership
    from queve_common.context import LocalIssuer

    m = Membership.objects.get(user=world.student, project=world.project)
    if bad == "expired":
        token = context.issue(m, now=time.time() - 3600)[0]
    elif bad == "another key":
        token = LocalIssuer(project=world.project.slug, person=world.student.username,
                            issuer=context.issuer()).token()
    elif bad == "changed":
        head, claims, signature = context.issue(m)[0].split(".")
        token = f"{head}.{claims[:-4]}AAAA.{signature}"
    elif bad == "another issuer":
        settings.PUBLIC_URL = "https://another.example"
        token = context.issue(m)[0]
        settings.PUBLIC_URL = "https://ai.test"
    else:
        token = context.issue(m)[0]
        world.student.is_active = False
        world.student.save()
    refused = api_of(token)("GET", f"experts/{collection.slug}")
    assert refused.status_code == 401 and code(refused) == "invalid_token"


def test_the_notebooks_with_the_token(world):
    world.project.member_creation_allowed = ["notebooks"]
    world.project.member_creation_offered = ["notebooks"]
    world.project.save()
    api = api_of(token_of(world.student, world.project))
    created = api("POST", f"projects/{world.project.slug}/notebooks", {"name": "Mío"})
    assert created.status_code == 201, created.content
    assert [n["id"] for n in api("GET", f"projects/{world.project.slug}/notebooks").json()["data"]] == \
        [created.json()["id"]]


# -- The bootstrap of the app for a shell (collections/{c}/app) and the minimal shell of the SDK ---------------------

def test_the_shell_gets_the_bootstrap_of_the_app_with_the_token(world, collection, published, client):  # noqa: F811
    found = api_of(token_of(world.student, world.project))("GET", f"collections/{collection.slug}/app")
    assert found.status_code == 200, found.content
    boot = found.json()
    assert "shell" not in boot and boot["csrf"] == "" and boot["mode"] == "page"
    assert boot["collection"]["id"] == collection.slug and boot["viewer"]["member"] is True
    assert boot["viewer"]["name"] and boot["base"] == collection.get_absolute_url()
    # Not a person in a page: a key; nor whoever does not see it.
    assert Api(client, key_of(world.student, world.project))("GET", f"collections/{collection.slug}/app").status_code == 404
    assert Api(Client())("GET", f"collections/{collection.slug}/app").status_code == 404
    make_public(collection)
    assert Api(Client())("GET", f"collections/{collection.slug}/app").json()["viewer"]["anonymous"] is True


def test_the_minimal_shell_only_where_the_tools_of_the_tests_are(client, settings):
    settings.ALLOW_TEST_TOOLS = False
    assert client.get("/sdk/shell/").status_code == 404
    settings.ALLOW_TEST_TOOLS = True
    page = client.get("/sdk/shell/")
    assert page.status_code == 200 and b'data-client="queve-shell"' in page.content


# -- The links to the files, signed for who calls with a token of context ------------------------------------------

def test_the_links_to_the_files_come_signed_for_the_token_and_open_without_it(world, collection,
                                                                              published):  # noqa: F811
    """The browser asks for them by itself (a link, the player, pdf.js), without the header (callers.signed_link)."""
    from documents.api import callers

    api = api_of(token_of(world.lead, world.project))
    found = api("GET", f"experts/{collection.slug}/documents/{published.pk}").json()
    path, _, query = found["original"].partition("?")
    assert path == f"/api/queve/v1/experts/{collection.slug}/documents/{published.pk}/original"
    assert query.startswith(f"{callers.LINK}=")
    assert found["last"]["original"].partition("?")[2].startswith(f"{callers.LINK}=")
    # The same link in the next answer: the app does not load the file again.
    assert api("GET", f"experts/{collection.slug}/documents/{published.pk}").json()["original"] == found["original"]
    browser = Client()
    assert browser.get(found["original"]).status_code == 200
    assert browser.get(found["original"] + "&download=1").status_code == 200
    # Only that path, and not changed.
    other = found["original"].replace("/original?", "/pdf?")
    assert browser.get(other).status_code == 401
    assert browser.get(found["original"][:-3] + "abc").status_code == 401
    # What the person can is that of now.
    add_member(world.project, world.lead, "owner", status="suspended")
    assert browser.get(found["original"]).status_code == 404


@pytest.mark.in_queve("the signed links of the identity of queve (identity/links.py)")
def test_a_signed_link_expires(world, collection, published, monkeypatch):  # noqa: F811
    import time

    from identity import links

    found = api_of(token_of(world.lead, world.project))("GET", f"experts/{collection.slug}/documents/{published.pk}")
    link = found.json()["original"]
    later = time.time() + links.SECONDS + links.ROUND

    monkeypatch.setattr(links.time, "time", lambda: later)
    refused = Client().get(link)
    assert refused.status_code == 401 and code(refused) == "invalid_token"


def test_without_a_token_the_links_are_not_signed(world, collection, published, client):  # noqa: F811
    found = Api(client, key_of(world.lead, world.project))("GET", f"experts/{collection.slug}/documents/{published.pk}")
    assert "?" not in found.json()["original"]
