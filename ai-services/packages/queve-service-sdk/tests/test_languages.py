"""The language of each request (queve_service.languages), and the texts of a manifest in it (capabilities.said)."""

import json

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from queve_common.texts import language, speaking

from queve_service import errors, pages
from queve_service.capabilities import absent, said
from queve_service.languages import COOKIE, middleware


@pytest.fixture
def service(tmp_path, monkeypatch):
    folder = tmp_path / "spoken_service"
    (folder / "locale").mkdir(parents=True)
    (folder / "__init__.py").touch()
    (folder / "locale" / "es.json").write_text(json.dumps({"Summaries": "Resúmenes"}))
    monkeypatch.syspath_prepend(tmp_path)
    return folder.name


def test_a_text_of_a_manifest_is_said_with_the_catalogue_of_its_service(service):
    with speaking("es"):
        assert (said(service, "Summaries"), said(service, "Without translation")) == ("Resúmenes", "Without translation")
        assert (said("no_such_service", "Summaries"), said("", "Summaries"), said(service, "")) == ("Summaries", "Summaries", "")
    with speaking("en"):
        assert said(service, "Summaries") == "Summaries"


@pytest.mark.parametrize(("address", "cookie", "browser", "spoken"), [
    ("/", "en", "es", "en"), ("/", "", "fr, en;q=0.8, es;q=0.5", "en"), ("/?lang=en", "es", "es", "en"), ("/", "", "", "es")])
def test_each_request_is_answered_in_its_language(address, cookie, browser, spoken):
    request = RequestFactory().get(address, headers={"Accept-Language": browser} if browser else {})
    request.COOKIES.update({COOKIE: cookie} if cookie else {})
    answer = middleware(lambda request: HttpResponse(f"{language()} {absent('files@1').message}"))(request)
    words = {"en": "en This platform does not have", "es": "es Esta plataforma no tiene"}[spoken]
    assert answer.content.decode().startswith(words)
    assert (COOKIE in answer.cookies) == ("lang=" in address)


def test_the_errors_and_the_own_pages_are_in_the_language_of_the_request():
    with speaking("en"):
        assert errors.Unavailable().message == "queve does not answer now: try in a moment."
        assert '<html lang="en">' in pages.render(pages.Page("queve-x", "/x.js", "X"), "0000000001", "x").content.decode()
    with speaking("es"):
        assert '<html lang="es">' in pages.render(pages.Page("queve-x", "/x.js", "X"), "0000000001", "x").content.decode()
