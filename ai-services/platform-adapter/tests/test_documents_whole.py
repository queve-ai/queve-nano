"""The documents of the container from end to end, by the API that their pages ask: conversion, index, search, answers with their
citations, batches, notebooks and what is lacking, with the executor and the doubles of library.py."""

from __future__ import annotations

import io
import json
import time
import zipfile

import httpx
import pytest

from adapter import SPENT
from batches import Batches
from behind import SUBJECT
from database import postgresql
from library import EMBEDDING, behind, library, pdf, until
from people import OTHER, Browser
from test_data import database  # noqa: F401
from running import serving
from test_jobs import JOBS, page
from test_media import executor  # noqa: F401

V1 = "/api/queve/v1"
RULES = "# Préstamo\n\n## Artículo 1. Plazo\n\nEl telescopio se presta veintiún días.\n\n## Artículo 2. Fianza\n\nLa fianza son cuarenta euros.\n"


@pytest.fixture(scope="module")
def place(tmp_path_factory, database):  # noqa: F811
    with behind(tmp_path_factory.mktemp("work")) as (people, settings), \
            library(tmp_path_factory.mktemp("library"), people, database, **settings) as url:
        people.project("humanities", "Humanidades", SUBJECT, OTHER)
        people.project("small", "Pequeño", SUBJECT, OTHER, models=["llm"])
        yield people, url


class Person:
    """Somebody signed in, with the page of the documents of a project."""

    def __init__(self, people, url: str, subject: str = SUBJECT, project: str = "humanities"):
        self.browser = Browser(url)
        people.forge = {"sub": subject}
        self.browser.sign_in()
        people.forge = {}
        self.project, self.api = project, page(self.browser, "documents", project)

    def close(self) -> None:
        self.api.close()
        self.browser.close()

    def expert(self, name: str = "Reglas", **more) -> str:
        made = self.api.post(f"{V1}/projects/{self.project}/experts", json={"name": name, "scope": "project", "accept_terms": True, **more})
        assert made.status_code == 201, made.text
        return f"{V1}/experts/{made.json()['id']}"

    def add(self, expert: str, name: str, content: bytes, kind: str = "text/markdown") -> dict:
        added = self.api.post(f"{expert}/documents", files={"file": (name, content, kind)}, data={"title": name.split(".")[0]})
        assert added.status_code == 201, added.text
        return self.ready(f"{expert}/documents/{added.json()['data'][0]['id']}")

    def ready(self, document: str) -> dict:
        """The document, with its version, once nothing is being done with it."""
        found = until(lambda: self.api.get(f"{document}/versions/1").json(), lambda v: v["status"] not in ("converting", "indexing"))
        return {"id": document.rsplit("/", 1)[1], "version": found}

    def publish(self, expert: str, document: dict) -> dict:
        said = self.api.post(f"{expert}/documents/{document['id']}/versions/1/publish")
        assert said.status_code == 200, said.text
        return self.ready(f"{expert}/documents/{document['id']}")


@pytest.fixture
def eva(place):
    people, url = place
    people.bodies.clear()
    person = Person(people, url)
    yield person
    person.close()


def ask(api: httpx.Client, where: str, question: str) -> list[dict]:
    said = api.post(f"{where}/ask", json={"question": question, "stream": True})
    assert said.status_code == 200, said.text
    return [json.loads(line[6:]) for line in said.text.splitlines() if line.startswith("data: {")]


@pytest.fixture
def bruno(place):
    person = Person(*place, subject=OTHER)
    yield person
    person.close()


def test_the_frame_takes_to_the_page_of_the_batches(eva):
    """«Documentos» has no page of the frame, only its own: its tile said that it was only for programs."""
    [service] = [s for s in eva.browser.state()["services"] if s["id"] == "documents"]
    assert service["own"] == "/p/:project/documents/"
    id_ = next(p["id"] for p in eva.browser.state()["projects"] if p["name"] == "Humanidades")
    assert 'data-element="queve-my-documents"' in eva.browser.get(service["own"].replace(":project", id_)).text


def test_two_people_share_an_expert(place, eva, bruno):
    people, url = place
    expert = eva.expert()
    first = eva.add(expert, "prestamo.md", RULES.encode())
    draft = eva.add(expert, "borrador.pdf", pdf("Un borrador que nadie ha revisado"), "application/pdf")
    assert (first["version"]["status"], draft["version"]["status"]) == ("review", "review"), draft
    unseen = bruno.api.get(f"{expert}/documents")
    assert (unseen.status_code, unseen.json()["error"]["code"]) == (404, "not_found")       # nothing published yet
    assert eva.publish(expert, first)["version"]["status"] == "published"
    assert [d["slug"] for d in bruno.api.get(f"{expert}/documents").json()["data"]] == ["prestamo"]
    people.bodies.clear()
    events = ask(bruno.api, expert, "¿Cuánto es la fianza del telescopio?")
    [cited] = next(e for e in events if e["type"] == "sources")["sources"][:1]
    assert "/docs/prestamo?hl=" in cited["url"] and cited["url"].endswith("#art-2"), cited
    assert not [e for e in events if e["type"] == "notice"]
    # Each one pays what they ask; and nobody asks for a reranker, which there is not.
    assert people.bodies and all(people.who(key) == {"user_id": OTHER, "team_id": "humanities"} for _, key, _ in people.bodies)
    assert "/v1/rerank" not in {path for path, _, _ in people.bodies}
    # Who manages it knows what its search does without; the others, nothing to do about it.
    assert "reordene" in eva.api.get(expert).json()["search_notes"][0]
    assert "search_notes" not in bruno.api.get(expert).json()
    assert bruno.api.post(f"{expert}/documents", files={"file": ("a.md", b"# A")}, data={"title": "A"}).status_code == 403
    # From another project of the same person, nothing.
    people.project("other", "Otro", OTHER)
    elsewhere = Person(people, url, OTHER, "other")
    assert elsewhere.api.get(expert).status_code in (403, 404)
    assert expert.rsplit("/", 1)[1] not in elsewhere.api.get(f"{V1}/projects/other/experts").text
    elsewhere.close()


def test_a_notebook_is_of_its_author_until_it_is_shared(eva, bruno):
    made = eva.api.post(f"{V1}/projects/humanities/notebooks", json={"name": "Apuntes"}).json()
    assert "id" in made, made
    notebook, collection = f"{V1}/notebooks/{made['id']}", f"{V1}/collections/{made['id']}"
    assert not made["audio"] and "locución" in made["audio_missing"]
    source = eva.add(collection, "prestamo.md", RULES.encode())
    assert source["version"]["status"] == "published"
    assert bruno.api.get(notebook).status_code == 404
    shared = eva.api.put(f"{notebook}/sharing", json={"scope": "project", "view": "notebook"})
    assert shared.status_code == 200, shared.text
    assert bruno.api.get(notebook).json()["name"] == "Apuntes"
    assert next(e for e in ask(bruno.api, collection, "¿Cuánto es la fianza?") if e["type"] == "sources")["sources"]


def test_what_a_person_reads_when_a_model_is_not_of_the_project_or_nothing_is_left(place, eva):
    people, url = place
    small = Person(people, url, project="small")
    refused = small.api.post(f"{V1}/projects/small/experts", json={"name": "Reglas", "accept_terms": True})
    assert refused.json()["error"]["message"] == f"El proyecto «Pequeño» no permite usar «{EMBEDDING}», y este servicio lo necesita."
    people.project("mute", "Mudo", SUBJECT, OTHER, models=[EMBEDDING])
    refused = eva.browser.page_token("mute", "documents")
    assert refused.json()["error"]["message"] == "El proyecto «Mudo» no permite usar «llm», y este servicio lo necesita."
    people.denies = {"/v1/chat/completions": (422, {"message": "Budget has been exceeded! Current cost: 5.0, Max budget: 5.0", "type": "budget_exceeded", "code": "422"})}
    ok = eva.expert("Otra")
    eva.publish(ok, eva.add(ok, "prestamo.md", RULES.encode()))
    said = ask(eva.api, ok, "¿Cuánto es la fianza?")[-1]
    assert (said["type"], said["code"]) == ("error", "quota_exhausted") and said["message"].startswith(SPENT)
    made = eva.api.post(JOBS, data={"type": "documents"}, files=[("file", ("otras.md", RULES.encode() + b"\nOtras.\n", "text/markdown"))])
    done = until(lambda: eva.api.get(f"{JOBS}/{made.json()['id']}").json(), lambda j: j["status"] in ("completed", "failed"))
    people.denies = {}
    assert (done["status"], done["error"]) == ("failed", SPENT)


def test_the_error_of_the_model_of_the_search_is_said_when_an_expert_is_published(place, eva):
    people, _ = place
    expert = eva.expert()
    document = eva.add(expert, "prestamo.md", RULES.encode())
    people.denies = {"/v1/embeddings": (422, {"message": "Budget has been exceeded!", "type": "budget_exceeded"})}
    found = eva.publish(expert, document)["version"]
    people.denies = {}
    assert found["status"] == "review" and SPENT in found["error"], found


def test_a_batch_that_is_cancelled(place, eva):
    people, _ = place
    people.takes = 3
    made = eva.api.post(JOBS, data={"type": "documents"}, files=[("file", ("cancelado.md", b"# Se cancela\n\nUn texto.", "text/markdown"))]).json()
    time.sleep(1)
    assert eva.api.post(f"{JOBS}/{made['id']}/cancel").json()["status"] == "cancelled"
    people.takes = 0
    rows = eva.api.get(f"{V1}/batches/{made['id']}/documents").json()["data"]
    assert [r["file"] for r in rows] == ["cancelado.md"], rows


@pytest.fixture
def own_database():
    """For a container of its own, while that of the others runs: one database has one queue."""
    with postgresql() as url:
        yield url


def test_a_batch_without_what_reads_the_references_is_delivered_and_says_it(tmp_path, own_database):
    with behind(tmp_path / "work") as (people, settings):
        settings["SERVICES_TOOLS"] = ",".join(tool for tool in settings["SERVICES_TOOLS"].split(",") if not tool.startswith("grobid"))
        people.project("humanities", "Humanidades", SUBJECT)
        (tmp_path / "place").mkdir()
        with library(tmp_path / "place", people, own_database, **settings) as url:
            eva = Person(people, url)
            files = [("file", ("articulo.pdf", pdf("Abstract", "References"), "application/pdf"))]
            assert eva.api.post(f"{V1}/batches/estimate", files=files).json()["references_available"] is False       # not offered
            made = eva.api.post(JOBS, data={"type": "documents", "references": "true"}, files=files).json()
            done = until(lambda: eva.api.get(f"{JOBS}/{made['id']}").json(), lambda j: j["status"] in ("completed", "failed"))
            assert done["status"] == "completed", done["error"]
            content = zipfile.ZipFile(io.BytesIO(eva.api.get(f"{JOBS}/{made['id']}/result").content))
            table = next(content.read(name).decode() for name in content.namelist() if name.endswith(".csv"))
            assert "Aquí falta «grobid»" in table, table
            eva.close()


def test_a_place_with_a_reranker_uses_it_and_the_person_pays_it(tmp_path, own_database):
    """The one that the place registers in LiteLLM: its public address has no /v1/rerank, and the container does not go through it."""
    with behind(tmp_path / "work") as (people, settings):
        people.models["/v1/rerank"] = people.models["/v1/embeddings"]
        people.project("humanities", "Humanidades", SUBJECT)
        (tmp_path / "place").mkdir()
        with library(tmp_path / "place", people, own_database, **settings, ADAPTER_MODELS=f"chat=llm,embedding={EMBEDDING},rerank=order") as url:
            eva = Person(people, url)
            expert = eva.expert()
            eva.publish(expert, eva.add(expert, "prestamo.md", RULES.encode()))
            assert next(e for e in ask(eva.api, expert, "¿Cuánto es la fianza?") if e["type"] == "sources")["sources"]
            assert [people.who(key)["user_id"] for path, key, _ in people.bodies if path == "/v1/rerank"] == [SUBJECT]
            assert not any("reordene" in note for note in eva.api.get(expert).json().get("search_notes", []))
            # A project that does not allow it has its experts all the same, without it, and who manages them reads it.
            people.project("small", "Pequeño", SUBJECT, models=["llm", EMBEDDING])
            people.bodies.clear()
            small = Person(people, url, project="small")
            expert = small.expert("Sin orden")
            small.publish(expert, small.add(expert, "prestamo.md", RULES.encode()))
            events = ask(small.api, expert, "¿Cuánto es la fianza?")
            assert next(e for e in events if e["type"] == "sources")["sources"] and not [e for e in events if e["type"] == "notice"]
            assert "/v1/rerank" not in {path for path, _, _ in people.bodies}
            assert "Este proyecto no permite usar el modelo que reordena" in small.api.get(expert).json()["search_notes"][0]
            small.close()
            eva.close()


def test_a_restart_in_the_middle_of_a_batch(tmp_path, own_database):
    """The conversion that was running and the summary that was being written are done by the process that comes after."""
    with behind(tmp_path / "work") as (people, settings):
        people.project("humanities", "Humanidades", SUBJECT)
        (tmp_path / "place").mkdir()
        people.takes = 2
        files = [("file", (f"acta-{n}.pdf", pdf(f"Acta numero {n}"), "application/pdf")) for n in range(4)]
        with library(tmp_path / "place", people, own_database, **settings) as url:
            eva = Person(people, url)
            made = eva.api.post(JOBS, data={"type": "documents"}, files=files).json()
            until(lambda: people.bodies, bool)
            assert eva.api.get(f"{JOBS}/{made['id']}").json()["status"] == "running"
            eva.close()
        people.takes = 0
        with library(tmp_path / "place", people, own_database, **settings) as url:
            eva = Person(people, url)
            done = until(lambda: eva.api.get(f"{JOBS}/{made['id']}").json(), lambda j: j["status"] in ("completed", "failed"))
            assert (done["status"], done["details"]["documents"]["done"]) == ("completed", 4), done
            eva.close()


def test_a_batch_is_estimated_converted_and_summarised(place, eva):
    people, _ = place
    files = [("file", ("acta.pdf", pdf("Acta de la reunion", "Segundo punto"), "application/pdf")), ("file", ("notas.md", RULES.encode(), "text/markdown"))]
    said = eva.api.post(f"{V1}/batches/estimate", files=files)
    assert said.status_code == 200, said.text
    assert (said.json()["new"], said.json()["pages"]) == (2, 3)
    made = eva.api.post(JOBS, data={"type": "documents"}, files=files)
    assert made.status_code == 201, made.text
    done = until(lambda: eva.api.get(f"{JOBS}/{made.json()['id']}").json(), lambda j: j["status"] in ("completed", "failed"))
    assert done["status"] == "completed", done["error"]
    assert eva.browser.get(f"/frame/jobs/{done['id']}").json()["team"] is True
    chats = [key for path, key, _ in people.bodies if path == "/v1/chat/completions"]
    assert chats and all(people.who(key) == {"user_id": SUBJECT, "team_id": "humanities"} for key in chats)


def test_the_team_reads_its_jobs_by_the_api_too(place, eva):
    """As in the pages: a consumer does not see them, and only who ordered one changes it."""
    people, url = place
    made = eva.api.post(JOBS, data={"type": "documents"}, files=[("file", ("notas.md", RULES.encode(), "text/markdown"))]).json()
    until(lambda: eva.api.get(f"{JOBS}/{made['id']}").json(), lambda j: j["status"] == "completed")
    project = next(p for p in people.projects if p["id"] == "humanities")
    before = project["members"]
    try:
        other = Person(people, url, OTHER)
        assert other.api.get(f"{JOBS}/{made['id']}").status_code == 404
        assert other.api.get(f"{JOBS}?team=true").json()["data"] == []
        other.close()
        project["members"] = (OTHER, SUBJECT)
        other = Person(people, url, OTHER)
        assert other.api.get(f"{JOBS}/{made['id']}").json()["status"] == "completed"
        assert made["id"] in [j["id"] for j in other.api.get(f"{JOBS}?team=true").json()["data"]]
        assert made["id"] not in [j["id"] for j in other.api.get(JOBS).json()["data"]]
        assert other.api.get(f"{JOBS}/{made['id']}/result").status_code == 200
        assert other.api.post(f"{JOBS}/{made['id']}/cancel").status_code == 404
        other.close()
    finally:
        project["members"] = before


def test_the_window_of_the_chat_reads_a_document_whole(eva):
    """What the script of the chat asks (services/chat/frontend/src/chat_attach/), until the text that it attaches."""
    id_ = next(p["id"] for p in eva.browser.state()["projects"] if p["name"] == "Humanidades")
    window = f"/p/{id_}/documents/chat"
    said = eva.api.get(f"{window}/config").json()
    assert (said["enabled"], said["priced"], said["notices"], said["contexts"]) == (True, False, False, {"llm": 32768}), said
    file = {"file": ("bases.pdf", pdf("Bases del premio", "Segunda base"), "application/pdf")}
    seen = eva.api.post(f"{window}/analyze", files=file)
    assert seen.status_code == 200 and seen.json()["quota"]["fits"] and seen.json()["documents"][0]["pages"] == 2, seen.text
    made = eva.api.post(f"{window}/process", files=file, data={"now": "true", "pages": "1-2"})
    assert made.status_code == 201, made.text
    done = until(lambda: eva.api.get(f"{window}/batches/{made.json()['id']}").json(), lambda j: j["status"] in ("completed", "failed"))
    assert done["status"] == "completed" and done["document"], done
    assert eva.browser.get(f"/frame/jobs/{made.json()['id']}").json()["team"] is False      # though she owns the project, it is only hers
    read = eva.api.get(f"{window}/docs/{done['document']}?budget=20000&images=0").json()
    assert read["name"].endswith(".md") and "texto leído con la lectura completa" in read["markdown"] and "Bases del premio" in read["markdown"], read


def test_a_notebook_is_read_aloud_where_media_is_installed(tmp_path, own_database, executor):  # noqa: F811
    """The two services in one container: the script, a normal request; the voices, those of the place, a batch of queve-nano."""
    with behind(tmp_path / "work") as (people, settings):
        people.project("humanities", "Humanidades", SUBJECT)
        spoken = Batches(lambda: people.keys)
        settings["SERVICES_EXECUTORS"] += f",{executor}"
        (tmp_path / "place").mkdir()
        with serving(lambda request: spoken(request)) as nano, library(
                tmp_path / "place", people, own_database, **settings, QUEVE_SERVICES="documents,media", ADAPTER_BATCHES_URL=f"{nano}/v1",
                ADAPTER_MODELS=f"chat=llm,embedding={EMBEDDING},tts=habla", SERVICES_VOICES="vivian=Vivian,ryan=Ryan") as url:
            eva = Person(people, url)
            made = eva.api.post(f"{V1}/projects/humanities/notebooks", json={"name": "Apuntes"}).json()
            assert made["words_only"] == "" and made["audio"] and not made["audio_missing"] and "puede tardar minutos u horas" in made["audio_waits"]
            eva.add(f"{V1}/collections/{made['id']}", "prestamo.md", RULES.encode())
            asked = eva.api.post(f"{V1}/notebooks/{made['id']}/materials", json={"kind": "audio"})
            assert asked.status_code == 201, asked.text
            where = f"{V1}/notebooks/{made['id']}/materials/{asked.json()['id']}"
            done = until(lambda: eva.api.get(where).json(), lambda m: m["status"] in ("ready", "failed"), 60)
            assert done["status"] == "ready", done
            assert eva.api.get(done["audio"]).content[:3] == b"ID3"
            assert {body.get("voice") for _, _, body in spoken.made} == {"vivian", "ryan"}
            eva.close()
