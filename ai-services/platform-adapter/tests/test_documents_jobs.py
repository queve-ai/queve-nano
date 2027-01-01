"""The documents (services/documents) through the queue of the container: the conversion, with the real steps of its executor against
doubles of the engines, the indexing and a material of a notebook; and what they do without an executor, a tool or a model of
embeddings. By the API of the service, as its page calls it; on a real PostgreSQL."""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
import zlib
from http.server import ThreadingHTTPServer

import httpx
import pytest
from queve_common.executors import server as executor_server

from behind import SUBJECT
from people import OTHER, ROOT, Browser, People, container
from running import serving
from sources import project_id
from test_container import free_port
from test_data import database  # noqa: F401
from test_documents import rows

PROJECT, API = project_id("uid-of-humanities"), "/api/queve/v1/"
TEXT = "# Préstamos\n\nCada persona puede tener diez libros a la vez.\n\n# Sanciones\n\nUn retraso se paga con días sin préstamo.\n"
OVERVIEW = {"summary": "Un resumen.", "topics": ["libros"], "questions": ["¿Cuántos libros?"]}


class Platform(People):
    """With a model of embeddings: the words of each text, in the 1024 numbers of bge-m3."""

    def __init__(self):
        super().__init__()
        self.embeddings: list[tuple[str, dict]] = []
        self.said = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/embeddings":
            key, body = request.headers.get("Authorization", "").removeprefix("Bearer "), json.loads(request.content)
            if key not in self.keys or body["model"] != "bge-m3":
                return httpx.Response(401 if key not in self.keys else 400, json={"error": {"message": "No."}})
            self.embeddings.append((key, body))
            return httpx.Response(200, json={"data": [{"index": n, "embedding": vector(text)} for n, text in enumerate(body["input"])],
                                             "usage": {"prompt_tokens": 7}})
        found = super().__call__(request)
        if request.url.path == "/v1/chat/completions" and self.said and found.status_code == 200:
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": self.said}, "finish_reason": "stop"}]})
        return found


def vector(text: str) -> list[float]:
    found = [0.01] * 1024
    for word in text.lower().split():
        found[zlib.crc32(word.strip(".,¿?#").encode()) % 1024] += 1
    return found


@pytest.fixture(scope="module")
def engines():
    """docling and Gotenberg."""
    sys.path[:0] = [str(ROOT / "gpu-services/conversion/tests")]
    import doubles

    class Docling(doubles.Handler):
        """With a figure at the end, when they are asked for."""

        def convert(self, body: bytes) -> None:
            self.figure = doubles.field(body, "include_images") == b"true"
            super().convert(body)

        def _json(self, status: int, payload: dict) -> None:
            if getattr(self, "figure", False):
                payload["document"]["md_content"] += "\n\n![Figura](data:image/png;base64,AAAA)"
            super()._json(status, payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Docling)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def executor(tmp_path_factory):
    """That of the image exec-documents, in this process."""
    sys.path[:0] = [str(ROOT / "worker")]
    from executors import load

    load("conversion")
    server = executor_server.make_server(("127.0.0.1", 0), executor_server.Executor(tmp_path_factory.mktemp("work")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


class Page:
    """The documents, asked from their page."""

    def __init__(self, eva: Browser):
        self._eva = eva

    def __call__(self, method: str, path: str, status: int = 200, **more) -> dict:
        token = self._eva.page_token(PROJECT, "documents").json()["token"]
        found = httpx.request(method, f"{self._eva.url}{API}{path}", timeout=30, **more,
                              headers={"Authorization": f"Bearer {token}", "Origin": self._eva.url})
        assert found.status_code == status, found.text
        return found.json()

    def expert(self, **more) -> str:
        return self("POST", f"projects/{PROJECT}/experts", 201, json={"name": "Normas", "accept_terms": True, **more})["id"]

    def upload(self, where: str, name: str, content: bytes) -> str:
        found = self("POST", f"{where}/documents", 201, files={"file": (name, content)}, data={"title": "Normas de la biblioteca"})["data"][0]
        return f"{where}/documents/{found['id']}"

    def version(self, document: str, *statuses: str, seconds: float = 25) -> dict:
        end = time.monotonic() + seconds
        while (found := self("GET", f"{document}/versions/1"))["status"] not in statuses or found["view_pdf"] == "pending":
            assert time.monotonic() < end, found
            time.sleep(0.2)
        return found


@contextlib.contextmanager
def place(folder, database, people: People, models: str = "chat=llm,embedding=bge-m3", **more):  # noqa: F811
    port = free_port()
    with serving(lambda request: people(request)) as people.url:
        people.project("humanities", "Humanidades", SUBJECT, OTHER)
        with container(folder, people, port, QUEVE_SERVICES="documents", SERVICE_DATABASE_URL=database, ADAPTER_MODELS=models,
                       ADAPTER_APPLICATIONS_URL=f"{people.url}/applications", SERVICES_INTERNAL_URL=f"http://localhost:{port}", **more) as url, \
                Browser(url) as eva:
            eva.sign_in()
            yield Page(eva)


def test_a_document_is_converted_indexed_and_found(tmp_path, database, engines, executor):  # noqa: F811
    from documents import pdf

    people = Platform()
    with place(tmp_path, database, people, SERVICES_EXECUTORS=executor, SERVICES_TOOLS=f"docling={engines},pdf-render={engines}") as api:
        expert = f"experts/{api.expert(describe_figures=True)}"
        document = api.upload(expert, "normas.pdf", pdf("Cada persona puede tener diez libros", "Un retraso se paga con dias"))
        version = api.version(document, "review", "failed")
        assert version["status"] == "review", version
        assert "diez libros" in version["markdown"] and version["view_pdf"] == "ready"
        # Its figure, described by a model: also through the container, with the key of the person.
        assert "Descripción de la figura: Hola, Eva" in version["markdown"], version
        api("POST", f"{document}/versions/1/publish")
        assert api.version(document, "published", "review")["status"] == "published"
        assert rows(database, "SELECT count(*) FROM documents_chunk WHERE NOT embedded") == [(0,)]
        # The person pays the indexing, in their project, giving way to whoever waits.
        given = {key for key, whose in people.keys.items() if whose["user_id"] == SUBJECT and whose["team_id"] == "humanities"}
        assert people.embeddings and {key for key, _ in people.embeddings} <= given
        found = api("POST", f"{expert}/search", json={"query": "¿Cuántos libros puede tener cada persona?"})
        assert "diez libros" in json.dumps(found, ensure_ascii=False)

        # An office document: its text, and its PDF made by the other engine.
        office = api.upload(expert, "acta.docx", b"Acta de la reunion")
        version = api.version(office, "review", "failed")
        assert (version["status"], version["view_pdf"]) == ("review", "ready"), version
    assert "Traceback" not in (tmp_path / "log").read_text()


def test_a_notebook_and_its_overview(tmp_path, database):  # noqa: F811
    people = Platform()
    people.said = json.dumps(OVERVIEW)
    with place(tmp_path, database, people) as api:
        made = api("POST", f"projects/{PROJECT}/notebooks", 201, json={"name": "Biblioteca"})
        document = api.upload(f"collections/{made['id']}", "normas.md", TEXT.encode())
        assert api.version(document, "published", "review", "failed")["status"] == "published"
        end = time.monotonic() + 25
        while not (found := [m for m in api("GET", f"notebooks/{made['id']}/materials")["data"] if m["status"] in ("ready", "failed")]):
            assert time.monotonic() < end
            time.sleep(0.2)
        assert found[0]["status"] == "ready", found
    assert "Traceback" not in (tmp_path / "log").read_text()


def test_what_the_notebook_has_already_given_up_does_not_go_on_apart(tmp_path, database):  # noqa: F811
    """Its overview, without anything left to spend: the notebook says it and makes it again itself, so its job does not offer to go on."""
    people = Platform()
    with place(tmp_path, database, people) as api:
        people.refuses = [(422, {"message": "Budget has been exceeded!", "type": "budget_exceeded"})] * 9
        made = api("POST", f"projects/{PROJECT}/notebooks", 201, json={"name": "Biblioteca"})
        api.upload(f"collections/{made['id']}", "normas.md", TEXT.encode())
        end = time.monotonic() + 25
        while not (found := [j for j in api._eva.get("/frame/jobs").json()["jobs"] if j["status"] == "failed"]):
            assert time.monotonic() < end
            time.sleep(0.2)
        assert [(j["type"], j["error_code"], j["goes_on"]) for j in found] == [("notebook-material", "quota_exceeded", False)]


def test_without_an_executor_nor_embeddings(tmp_path, database):  # noqa: F811
    """A PDF cannot be read, and it is said; a text is published and found by its words."""
    from documents import pdf

    people = Platform()
    with place(tmp_path, database, people, models="chat=llm") as api:
        expert = f"experts/{api.expert()}"
        version = api.version(api.upload(expert, "normas.pdf", pdf("Diez libros")), "failed")
        assert version["error"] == "Aquí no hay quien haga «document.convert»: falta su ejecutor, que añade quien administra este sitio."
        document = api.upload(expert, "normas.md", TEXT.encode())
        assert api.version(document, "review")["view_pdf"] == "failed"
        api("POST", f"{document}/versions/1/publish")
        assert api.version(document, "published", "review")["status"] == "published"
        found = api("POST", f"{expert}/search", json={"query": "libros"})
        assert "diez libros" in json.dumps(found, ensure_ascii=False) and not people.embeddings
    assert "Traceback" not in (tmp_path / "log").read_text()


def test_without_the_tool_of_a_step(tmp_path, database, executor):  # noqa: F811
    """The executor is there, but not docling: it is said at once, and not after hours."""
    from documents import pdf

    with place(tmp_path, database, Platform(), SERVICES_EXECUTORS=executor) as api:
        version = api.version(api.upload(f"experts/{api.expert()}", "normas.pdf", pdf("Diez libros")), "failed")
        assert version["error"] == "Aquí falta «docling», que hace ese paso: lo añade quien administra este sitio."
