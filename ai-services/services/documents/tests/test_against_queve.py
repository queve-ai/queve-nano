"""The documents against a deployed queve where they are not installed (docs/service-development-guide.md, 8; the class A of
section 23): the service in this process, used by its API as a program would use it with the key of a person (an expert
created, a document uploaded and published, a search and a question), and the models of that queve through its real
door (the embeddings of the fragments and of the question, the reranker and the chat), which charges the person of the
key. Only against a queve: scripts/test.sh against-queve documents (a slot of the deployment that is running, without
restarting it) or scripts/service-dev.sh test services/documents --queve <url>.

What is not of this mode: what the service asks as its process (its people, the owners of a project, its jobs, the
notices), whose credential queve does not give outside its network (process_not_against). Here the double of the
standalone mode answers it, as it answers the context, and the test runs the indexing as the worker of queve would (each
part batch.run, asked to the real embeddings). The jobs in the real queue, and what queve does towards the service, are
of the installed pass and of the tests of the deployment (the class B of section 23)."""

import json
import time

import pytest
from django.conf import settings

from .common import upload

pytestmark = [pytest.mark.queve, pytest.mark.django_db]
API = "/api/queve/v1/"
TEXT = ("# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo de fin de grado.\n"
        "\n## Tribunal\n\nEl tribunal tiene tres miembros.\n")


def spent(deployed_queve) -> float:
    """What the person of the key has spent this week (or the project, if the person has no limit of their own)."""
    usage = deployed_queve.client.get("/api/queve/v1/me/usage").json()
    return float((usage.get("week") or usage.get("project_week") or {}).get("spent") or 0)


def charged(deployed_queve, before: float) -> bool:
    """The door sends what it measured to the ledger every second: wait for it."""
    for _ in range(30):
        if spent(deployed_queve) > before:
            return True
        time.sleep(1)
    return False


def call(client, method: str, path: str, body=None, **extra):
    """The API of the documents as a program uses it, with the key of the person (the standalone one, whose context
    gives the double; against queve, what the service asks on their behalf goes with the key of that queve, so a token
    of context would not be one there: queve signs no links for a key)."""
    headers = {"HTTP_AUTHORIZATION": f"Bearer {settings.STANDALONE_KEY}", **extra}
    return client.generic(method, API + path, json.dumps(body) if body is not None else "",
                          content_type="application/json", **headers)


def embedded(part: dict, data: bytes) -> bytes:
    """What the worker of queve answers to a part batch.run of the indexing: each line of the Batch API asked to the
    real embeddings of that queve (the models of the platform of the service, with the key)."""
    from documents import llm

    out = []
    for raw in data.decode().splitlines():
        line = json.loads(raw)
        vectors = llm.service().embeddings(line["body"]["input"], model=line["body"]["model"])
        out.append(json.dumps({"custom_id": line["custom_id"], "response": {"status_code": 200, "body": {
            "data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]}}, "error": None}))
    return ("\n".join(out) + "\n").encode()


@pytest.fixture
def queue(monkeypatch):
    """What the service asks as its process (its people, the owners of a project, its jobs, the notices), which queve
    gives only inside its network: here, the double of the standalone mode, as the context; and its queue of the
    indexing run by the test with the real embeddings (Double.run, the hooks of the documents in this process).
    Returns a function that runs the indexing that waits."""
    from queve_service import web
    from queve_service.connection import TOKEN

    connection, double = web.connection("documents"), web.double_of("documents")
    send = connection.send

    def to_the_double(kind, method, url, *, headers=None, **kwargs):
        if kind != "queve" or TOKEN not in (headers or {}):
            return send(kind, method, url, headers=headers, **kwargs)
        real, connection.queve = connection.queve, ""
        try:
            return send(kind, method, url, headers=headers, **kwargs)
        finally:
            connection.queve = real

    monkeypatch.setattr(connection, "send", to_the_double)
    # The hooks of the documents answer with this connection (Double.run gives it to the receiver).
    monkeypatch.setattr(double, "connection", connection, raising=False)

    def run() -> None:
        for job_id, job in list(double.jobs.items()):
            if job["type"] == "document-index" and job["status"] in ("queued", "running"):
                files = double.files[job_id]
                assert double.run(job_id, lambda part, files=files: embedded(part, files.get(part["input"], b"")))["status"] \
                    == "completed", double.jobs[job_id]

    return run


@pytest.fixture
def expert(client, queue, settings, django_capture_on_commit_callbacks):
    """An expert of the project of the person, created by the API, with a document uploaded, reviewed and published."""
    settings.DOCUMENTS_RERANK_THRESHOLD = 0.0      # the reranker of a queve of development may be a double
    project = settings.STANDALONE_PROJECT
    created = call(client, "POST", f"projects/{project}/experts", {"name": "Normativa", "accept_terms": True,
                                                                  "api_access": True})
    assert created.status_code == 201, created.content
    slug = created.json()["id"]
    with django_capture_on_commit_callbacks(execute=True):        # its conversion, after the upload
        added = client.post(f"{API}experts/{slug}/documents", {"file": upload("normativa.md", TEXT), "title": "Normativa"},
                            HTTP_AUTHORIZATION=f"Bearer {settings.STANDALONE_KEY}")
    assert added.status_code == 201, added.content
    doc = added.json()["data"][0]["id"]
    version = call(client, "GET", f"experts/{slug}/documents/{doc}/versions/1").json()
    assert version["status"] == "review", version
    published = call(client, "POST", f"experts/{slug}/documents/{doc}/versions/1/publish")
    assert published.status_code == 200, published.content
    queue()
    assert call(client, "GET", f"experts/{slug}/documents/{doc}/versions/1").json()["status"] == "published"
    return slug


def test_the_real_embeddings_index_a_document_and_find_it(client, expert):
    found = call(client, "POST", f"experts/{expert}/search", {"query": "¿Cuántos miembros tiene el tribunal?"})
    assert found.status_code == 200, found.content
    assert found.json()["results"] and found.json()["results"][0]["document_id"]


def test_a_question_is_answered_by_the_models_of_queve_and_charged_to_the_person(client, expert, deployed_queve):
    before = spent(deployed_queve)
    asked = call(client, "POST", f"experts/{expert}/ask", {"question": "¿Cuántas convocatorias hay por curso?"})
    assert asked.status_code == 200, asked.content
    answer = asked.json()
    assert answer["found"] and answer["answer"] and answer["sources"]
    assert answer["usage"]["input_tokens"] > 0
    assert charged(deployed_queve, before), "the door did not charge the answer to the person of the key"


def test_the_answer_streamed_by_the_door(client, expert):
    asked = call(client, "POST", f"experts/{expert}/ask", {"question": "¿Cuántas convocatorias hay?", "stream": True})
    assert asked.status_code == 200 and asked["Content-Type"].startswith("text/event-stream")
    text = b"".join(asked.streaming_content).decode()
    seen = [json.loads(line[5:]) for line in text.split("\n\n") if line.startswith("data:")]
    assert seen[0]["type"] == "sources" and seen[-1]["type"] == "done"
    assert "".join(e.get("text", "") for e in seen if e["type"] == "delta")
