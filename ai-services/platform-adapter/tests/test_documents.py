"""The experts and the notebooks (services/documents) in the container, on its PostgreSQL: their pages, in a browser, and what a project
that no longer exists leaves. Without the executor of their conversions, which is another container."""

from __future__ import annotations

import os
import re
from pathlib import Path

import psycopg
import pytest
from playwright.sync_api import expect

from behind import SUBJECT
from people import OTHER, People, container, files_of
from running import serving
from test_container import free_port
from test_container_browser import BUILT, page  # noqa: F401
from test_data import database  # noqa: F401
from test_events import PROJECT, UID, state, until

PAGES = os.environ.get("SERVICES_TEST_DOCUMENTS", "")
pytestmark = pytest.mark.skipif(len(BUILT) != 3 or not PAGES, reason="without the pages built (scripts/test.sh quick adapter)")


@pytest.fixture
def place(tmp_path, tmp_path_factory, database):  # noqa: F811
    people, port = People(), free_port()
    files = files_of(tmp_path_factory.mktemp("files"), *BUILT, documents=Path(PAGES))
    with serving(lambda request: people(request)) as people.url:
        people.project("humanities", "Humanidades", SUBJECT, OTHER)
        with container(tmp_path, people, port, files, QUEVE_SERVICES="documents", SERVICE_DATABASE_URL=database, SERVICES_PERIOD="1",
                       ADAPTER_APPLICATIONS_URL=f"{people.url}/applications") as url:
            yield people, tmp_path, url, database


def rows(database: str, sql: str, *values) -> list[tuple]:  # noqa: F811
    with psycopg.connect(database) as db:
        return db.execute(sql, values).fetchall()


def test_an_expert_from_its_page_to_the_end_of_its_project(place, page):  # noqa: F811
    people, folder, url, database = place  # noqa: F811
    page.goto(url)
    page.get_by_role("link", name="Entrar").click()
    page.get_by_role("link", name="Soy Eva").click()
    expect(page.locator("a", has_text="Cuadernos")).to_be_visible()

    # From the page of the frame to the own one of the service, whose address has the name of the project.
    page.locator("a", has_text="Expertos").click()
    page.get_by_role("link", name="Nuevo experto").click()
    page.get_by_label("Nombre").fill("Normas")
    page.get_by_label("Acepto las condiciones").check()
    page.get_by_role("button", name="Crear").click()
    page.wait_for_url(re.compile("/p/humanities/experts/[^/]+/manage/$"))
    document = {"name": "normas.md", "mimeType": "text/markdown", "buffer": "# Normas\n\nHay que saludar.\n".encode()}
    page.set_input_files("input[type=file]", files=[document])
    expect(page.get_by_role("link", name="Revisar y publicar")).to_be_visible()
    # The PDF to look at it is made by the queue: without it, it is said.
    expect(page.get_by_text("Sin PDF: se verá el texto")).to_be_visible()

    # And back to the frame, with that name.
    page.goto(f"{url}/p/humanities/experts/")
    expect(page.get_by_role("link", name="Normas", exact=True)).to_be_visible()
    page.goto(f"{url}/p/humanities/notebooks/")
    expect(page.get_by_role("button", name="Crear un cuaderno")).to_be_visible()

    [(project, subject)] = rows(database, "SELECT project_id, created_by FROM documents_collection")
    assert (project, subject) == (PROJECT, SUBJECT)
    kept = [file for file in (folder / "objects").rglob("*") if file.is_file()]
    assert kept
    people.projects.clear()
    people.gone.add(UID)
    until(lambda: state(folder) == "deleted")
    for table in ("collection", "document", "documentversion"):
        assert rows(database, f"SELECT count(*) FROM documents_{table}") == [(0,)]
    assert not [file for file in kept if file.exists()]
    # Its periodic task and its check, in each pass, too.
    said = (folder / "log").read_text()
    assert not re.search("Traceback|did not|were not|was not|failed", said), said
