"""The documents alone on the SDK, with the double of queve (the fixture queve; docs/service-development-guide.md,
13.5): an owner of the project of the double creates an expert by the API with the token of context, its own page is
the same for everybody, and its bootstrap says what the person may do. Installed in queve, every other file of these
tests, with the real Governance."""

import json

import pytest

pytestmark = pytest.mark.django_db
API = "/api/queve/v1/"


def bearer(queve) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {queve.token}"}


def test_an_owner_creates_an_expert_and_opens_its_own_page(client, queve):
    listed = client.get(f"{API}projects/{queve.project}/experts", **bearer(queve))
    assert listed.status_code == 200, listed.content
    assert listed.json()["data"] == [] and listed.json()["manage"]
    made = client.post(f"{API}projects/{queve.project}/experts", json.dumps({"name": "Redes", "accept_terms": True}),
                       content_type="application/json", **bearer(queve))
    assert made.status_code == 201, made.content
    expert = made.json()["id"]
    # Its bootstrap, for the person of the token; nobody, without it (it is not public).
    boot = client.get(f"{API}collections/{expert}/app", **bearer(queve))
    assert boot.status_code == 200, boot.content
    assert boot.json()["collection"]["id"] == expert and boot.json()["viewer"]["manage"]
    assert client.get(f"{API}collections/{expert}/app").status_code == 404
    # Its own page: the same with and without the token, with the component of an expert of its project.
    page = client.get(f"/p/{queve.project}/experts/{expert}/")
    assert page.status_code == 200 and b'data-element="queve-expert"' in page.content
    assert f'data-project="{queve.project}"'.encode() in page.content and "Set-Cookie" not in page
    assert client.get(f"/p/{queve.project}/experts/{expert}/", **bearer(queve)).content == page.content
    # Under another project, none.
    assert client.get(f"/p/0000000009/experts/{expert}/").status_code == 404


def test_a_document_of_an_expert_may_be_a_file_of_queve(client, queve):
    """`file_id` instead of the file (docs/service-development-guide.md, 7): only one of who calls, and never read if it is
    larger than a document may be."""
    from django.conf import settings

    made = client.post(f"{API}projects/{queve.project}/experts", json.dumps({"name": "Redes", "accept_terms": True}),
                       content_type="application/json", **bearer(queve)).json()
    where = f"{API}experts/{made['id']}/documents"
    mine = queve.upload(b"# Redes\n\nUna red.", "redes.md", "text/markdown")["id"]
    added = client.post(where, {"file_id": mine}, **bearer(queve))
    assert added.status_code == 201, added.content
    assert [d["file"] if "file" in d else d["title"] for d in added.json()["data"]]
    queve.join("otra")
    theirs = queve.upload(b"# x", "redes.md", person="otra")["id"]
    refused = client.post(where, {"file_id": theirs}, **bearer(queve))
    assert refused.status_code == 404 and refused.json()["error"]["code"] == "file_not_found"
    large = queve.upload(b"x" * (settings.DOCUMENTS_MAX_FILE_BYTES + 1), "large.md")["id"]
    refused = client.post(where, {"file_id": large}, **bearer(queve))
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "file_too_large", refused.content
