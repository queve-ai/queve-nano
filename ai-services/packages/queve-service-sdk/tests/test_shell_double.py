"""The visual double of the shell (queve_service.standalone.shell_double; docs/service-development-guide.md, 7.1): with the build of
the shell in STANDALONE_SHELL, a page of a service alone is the page of the shell, and what the shell asks of the API
is answered with fixed example data. The build here is a fake one (shell.json and a few files); the real one, with
scripts/service-dev.sh shots services/hello. That the answers keep the shape of those of queve:
portal/tests/test_shell_double.py."""

from __future__ import annotations

import json
import types
from importlib import metadata

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import clear_url_caches, path

from queve_service.standalone import pages as standalone, shell_double

SPEC = standalone.Page("hello", "hello/", "queve-hello", "hello/page.js", "Saludos", tab="services")


@pytest.fixture
def built(tmp_path, settings):
    """A build of the shell for this SDK, and the routes of the standalone mode with it."""
    (tmp_path / "static/assistant/assets").mkdir(parents=True)
    (tmp_path / "static/assistant/assets/shell-abc.js").write_text("// the shell")
    (tmp_path / "static/portal.css").write_text("/* portal */")
    (tmp_path / "site").mkdir()
    (tmp_path / "site/site.css").write_text("/* site */")
    (tmp_path / "branding").mkdir()
    (tmp_path / "branding/icon.svg").write_text("<svg/>")
    (tmp_path / "shell.json").write_text(json.dumps({"sdk": metadata.version("queve-service-sdk"),
                                                     "script": "/static/assistant/assets/shell-abc.js"}))
    shell_double.build.cache_clear()
    settings.STANDALONE_SHELL = str(tmp_path)
    urls = types.ModuleType("shell_double_urls")
    urls.urlpatterns = [path("p/<str:slug>/hello/", standalone._page, {"spec": SPEC}),
                        *shell_double.urlpatterns([SPEC])]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    yield tmp_path
    shell_double.build.cache_clear()
    clear_url_caches()


def test_the_page_of_a_service_is_the_page_of_the_shell_with_its_script(client, built, settings):
    text = client.get(f"/p/{settings.STANDALONE_PROJECT}/hello/").content.decode()
    assert 'id="queve-app"' in text and 'src="/static/assistant/assets/shell-abc.js"' in text
    assert 'href="/site/site.css"' in text and 'href="/static/portal.css"' in text and "<title>Saludos · " in text
    assert client.get("/p/otro0proj1/hello/").status_code == 404


def test_the_static_files_of_the_build_are_served(client, built):
    for address in ("/static/assistant/assets/shell-abc.js", "/static/portal.css", "/site/site.css",
                    "/branding/icon.svg"):
        assert client.get(address).status_code == 200, address
    assert client.get("/static/nada.css").status_code == 404
    assert client.get("/site/../shell.json").status_code == 404


def test_the_pages_of_the_service_as_queve_gives_them(client, built):
    assert client.get("/api/queve/v1/shell").json() == {"pages": [
        {"service": "hello", "path": "/p/:project/hello/", "title": "Saludos", "element": "queve-hello",
         "script": "/static/hello/page.js", "styles": [], "tab": "services"}], "notices": [], "browser_errors": None,
        "report_url": None}


def test_the_frame_and_the_header_are_fixed_and_change_with_the_person(client, built, settings):
    head = f"/api/queve/v1/projects/{settings.STANDALONE_PROJECT}/head"
    owner, frame = client.get(head).json(), client.get("/api/queve/v1/me/frame").json()
    assert frame["person"]["name"] == "Ada Martin" and owner["role"] == "Propietario"
    assert [t["id"] for t in owner["tabs"]] == ["services", "usage", "api", "members", "manage", "about"]
    assert owner["project"]["id"] == settings.STANDALONE_PROJECT and client.get(head).json() == owner
    client.cookies[shell_double.COOKIE] = "member"
    member = client.get(head).json()
    assert member["role"] == "Miembro" and "manage" not in [t["id"] for t in member["tabs"]]
    assert client.get("/api/queve/v1/me/frame").json()["person"]["initials"] == "PS"
    assert client.get("/api/queve/v1/projects/otro0proj1/head").status_code == 404


def test_the_token_of_context_is_that_of_the_standalone_mode(client, built, settings):
    answer = client.post("/api/queve/v1/me/context-token", json.dumps({"project": settings.STANDALONE_PROJECT}),
                         content_type="application/json")
    assert answer.status_code == 200 and answer.json()["token"] == settings.STANDALONE_TOKEN
    assert client.get("/api/queve/v1/me/context-token").status_code == 405


def test_a_build_for_another_version_of_the_sdk_is_refused(built):
    (built / "shell.json").write_text(json.dumps({"sdk": "0.0.0-other", "script": "/x.js"}))
    shell_double.build.cache_clear()
    with pytest.raises(ImproperlyConfigured, match="build it again"):
        shell_double.build(str(built))


def test_without_the_build_there_is_no_double(settings):
    settings.STANDALONE_SHELL = ""
    assert shell_double.urlpatterns([SPEC]) == []


def test_the_static_files_of_the_build_of_a_page_come_before_those_of_its_folder(rf, tmp_path, settings):
    """A page with a build of its own (frontend/ of the service; docs/service-development-guide.md, 7.2): its output,
    static/<app>/ of STANDALONE_STATIC, which scripts/service-dev.sh build makes; nothing outside it."""
    from django.http import Http404

    # Any installed app: that of the SDK (queve_service.state), whose folder has no static/.
    (tmp_path / "queve_sdk").mkdir()
    (tmp_path / "queve_sdk/page.js").write_text("customElements.define('queve-x', X)")
    (tmp_path / "secret.txt").write_text("no")
    settings.STANDALONE_STATIC = str(tmp_path)
    served = standalone._static(rf.get("/static/queve_sdk/page.js"), "page.js", "queve_sdk")
    assert served.status_code == 200 and b"queve-x" in b"".join(served.streaming_content)
    for name in ("../secret.txt", "nada.js"):
        with pytest.raises(Http404):
            standalone._static(rf.get(f"/static/queve_sdk/{name}"), name, "queve_sdk")
