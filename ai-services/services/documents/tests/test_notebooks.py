"""The notebooks (docs/design/notebooks.md): who creates them and who sees them (only their author), their sources
(published by themselves, also a pasted text), their chat (the sources whole when they fit, the goal and the length of
its answers), their conversations in the server, their notes, the materials of the panel «Estudio» through the queue of
the jobs service (the worker simulated) with the audio overview, the overview of the notebook made by itself, the pages
and the API."""

from __future__ import annotations

import json
import types

import pytest

from documents import notebooks
from documents.models import Collection, Material, Note
from .conftest import Conformance

from .conftest import boot, boot_answer, publish_markdown, run_queue, upload
from .conftest import feature_off, features_on
from .conftest import INSTALLED

if INSTALLED:       # what of queve the tests marked in_queve look at
    from projects import catalog

pytestmark = pytest.mark.django_db
API = "/api/queve/v1/"
BACKEND = "accounts.auth.KeycloakBackend"
CONFORMANCE = Conformance()
TEXT = ("# Óptica\n\n## Refracción\n\nLa luz cambia de dirección al pasar de un medio a otro: es la refracción, que "
        "describe la ley de Snell.\n\n## Reflexión\n\nEl ángulo de incidencia es igual al de reflexión.\n")


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


def login(client, user):
    client.force_login(user, backend=BACKEND)
    return client


def call(client, method, path, body=None, **headers):
    response = client.generic(method, API + path, json.dumps(body) if body is not None else "",
                              content_type="application/json", HTTP_X_REQUESTED_WITH="documents", **headers)
    if not getattr(response, "streaming", False):
        CONFORMANCE.check(method, API + path, response)
    return response


def new_notebook(client, world, user=None, **body):
    login(client, user or world.lead)
    response = call(client, "POST", f"projects/{world.project.slug}/notebooks", body or None)
    assert response.status_code == 201, response.content
    return Collection.objects.get(slug=response.json()["id"])


@pytest.fixture
def notebook(world):
    """A notebook of the owner, with a published source."""
    from documents.forms import NotebookForm

    form = NotebookForm({"name": "Física", "chat_goal": "default", "answer_length": "default", "model": "llm-chat"},
                        project=world.project)
    assert form.is_valid(), form.errors
    return notebooks.create(world.lead, world.project, form)


@pytest.fixture
def source(world, notebook, gateway):
    return publish_markdown(world.lead, notebook, "Óptica", TEXT)


# -- Who creates them and who sees them ------------------------------------------------------------------------

def test_the_owners_create_them_and_the_members_if_they_are_let(client, world, settings):
    created = new_notebook(client, world)
    assert created.kind == Collection.Kind.NOTEBOOK and created.is_personal and created.created_by == world.lead.username
    assert created.name == notebooks.DEFAULT_NAME
    login(client, world.student)
    refused = call(client, "POST", f"projects/{world.project.slug}/notebooks", {"name": "Mío"})
    assert refused.status_code == 403
    world.project.member_creation_allowed = ["notebooks"]
    world.project.member_creation_offered = ["notebooks"]
    world.project.save()
    settings.DOCUMENTS_MEMBER_MAX_NOTEBOOKS = 1
    mine = new_notebook(client, world, world.student, name="Mío")
    assert mine.name == "Mío" and mine.created_by == world.student.username
    over = call(client, "POST", f"projects/{world.project.slug}/notebooks", {"name": "Otro"})
    assert over.status_code == 409 and over.json()["error"]["code"] == "limit_reached"
    # Each one sees only their own.
    listed = call(client, "GET", f"projects/{world.project.slug}/notebooks").json()
    assert [n["id"] for n in listed["data"]] == [mine.slug] and listed["member"] and listed["project"]["member_limit"] == 1


def test_without_the_service_nobody_creates_them(client, world):
    world.project.services_offered = [s for s in world.project.services_offered if s != "notebooks"]
    world.project.save()
    login(client, world.lead)
    assert call(client, "POST", f"projects/{world.project.slug}/notebooks", {}).status_code == 403


def test_only_their_author_sees_them(client, world, notebook, source):
    login(client, world.lead)
    assert call(client, "GET", f"notebooks/{notebook.slug}").status_code == 200
    assert client.get(notebook.get_absolute_url()).status_code == 200
    for user in (world.student, world.admin, world.other_student):
        login(client, user)
        assert call(client, "GET", f"notebooks/{notebook.slug}").status_code == 404
        assert call(client, "GET", f"collections/{notebook.slug}/documents").status_code == 404
        assert call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿Qué es?"}).status_code == 404
        assert boot_answer(client, notebook.get_absolute_url()).status_code == 404
    # Nor as an expert.
    login(client, world.lead)
    assert call(client, "GET", f"experts/{notebook.slug}").status_code == 404
    assert notebook.slug not in [e["id"] for e in call(client, "GET", "experts").json()["data"]]


@pytest.mark.in_queve("the tokens of management of queve and its audit")
def test_a_token_does_not_reach_them(client, world, notebook):
    from .test_experts_api import token_of

    response = client.get(f"{API}notebooks/{notebook.slug}", HTTP_AUTHORIZATION=f"Bearer {token_of(world.lead, world.project)}")
    assert response.status_code == 403
    CONFORMANCE.check("GET", f"{API}notebooks/{notebook.slug}", response)


@pytest.mark.in_queve("the keys of API of queve and its audit")
def test_the_key_of_its_author_uses_it_without_access_by_api(client, world, notebook, source, gateway):
    from .test_experts_api import key_of

    assert not notebook.api_access
    headers = {"HTTP_AUTHORIZATION": f"Bearer {key_of(world.lead, world.project)}"}
    assert client.get(f"{API}notebooks/{notebook.slug}", **headers).status_code == 200
    asked = client.post(f"{API}collections/{notebook.slug}/ask", json.dumps({"question": "¿Qué es la refracción?"}),
                        content_type="application/json", **headers)
    assert asked.status_code == 200, asked.content
    other = {"HTTP_AUTHORIZATION": f"Bearer {key_of(world.student, world.project)}"}
    assert client.get(f"{API}notebooks/{notebook.slug}", **other).status_code == 404


# -- Its sources -----------------------------------------------------------------------------------------------

def test_its_sources_are_published_by_themselves(client, world, notebook, gateway, django_capture_on_commit_callbacks):
    login(client, world.lead)
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(f"{API}collections/{notebook.slug}/documents", {"file": upload("tema.md", TEXT)},
                               HTTP_X_REQUESTED_WITH="documents")
    assert response.status_code == 201, response.content
    doc_id = response.json()["data"][0]["id"]
    run_queue()
    run_queue()            # converted, it is published by itself: its index
    docs = call(client, "GET", f"collections/{notebook.slug}/documents").json()["data"]
    assert docs[0]["id"] == doc_id and docs[0]["published"] and docs[0]["last"]["status"] == "published"


def test_a_pasted_text_is_a_source(client, world, notebook, gateway, django_capture_on_commit_callbacks):
    login(client, world.lead)
    with django_capture_on_commit_callbacks(execute=True):
        response = call(client, "POST", f"collections/{notebook.slug}/documents",
                        {"title": "Mis apuntes", "text": "La difracción ocurre al pasar por una rendija."})
    assert response.status_code == 201, response.content
    run_queue()
    run_queue()
    doc = notebook.documents.get()
    assert doc.title == "Mis apuntes" and doc.current_version is not None
    assert doc.current_version.text.startswith("# Mis apuntes")
    empty = call(client, "POST", f"collections/{notebook.slug}/documents", {"text": ""})
    assert empty.status_code == 400


def test_a_notebook_has_at_most_its_sources(client, world, notebook, settings, gateway):
    settings.DOCUMENTS_NOTEBOOKS_SOURCES_MAX = 1
    login(client, world.lead)
    assert call(client, "POST", f"collections/{notebook.slug}/documents", {"text": "Uno"}).status_code == 201
    over = call(client, "POST", f"collections/{notebook.slug}/documents", {"text": "Dos"})
    assert over.status_code == 409 and over.json()["error"]["code"] == "limit_reached"


# -- Its chat --------------------------------------------------------------------------------------------------

def test_the_sources_go_whole_when_they_fit(client, world, notebook, source, gateway, settings):
    login(client, world.lead)
    answer = call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿De qué trata?"}).json()
    chunks = source.current_version.chunks.count()
    assert len(answer["sources"]) == chunks and answer["found"]
    assert not any(c[0] == "rerank" for c in gateway.calls)          # nothing was searched
    system = gateway.calls[-1][3]
    assert "Fragmentos de las fuentes" in system[1]["content"] and "ley de Snell" in system[1]["content"]
    assert "cuaderno «Física»" in system[0]["content"]
    # With the reasoning of the model: only the materials go without it (docs/design/notebooks.md, 8.4).
    assert gateway.asked[-1] == {}
    # Too long: searched, as an expert, and with its reasoning too.
    settings.DOCUMENTS_NOTEBOOKS_CONTEXT_MAX_CHARACTERS = 10
    gateway.calls.clear()
    call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿Qué es la refracción?"})
    assert any(c[0] == "rerank" for c in gateway.calls)
    assert gateway.asked[-1] == {}


def test_the_goal_and_the_length_of_its_answers(client, world, notebook, source, gateway):
    login(client, world.lead)
    changed = call(client, "PATCH", f"notebooks/{notebook.slug}", {"chat_goal": "learning", "answer_length": "shorter"})
    assert changed.status_code == 200 and changed.json()["settings"]["chat_goal"] == "learning"
    call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿De qué trata?"})
    system = gateway.calls[-1][3][0]["content"]
    assert "guía de aprendizaje" in system and "respuestas breves" in system
    # Custom: its instructions are needed, and go only then.
    refused = call(client, "PATCH", f"notebooks/{notebook.slug}", {"chat_goal": "custom", "instructions": ""})
    assert refused.status_code == 400 and "instructions" in refused.json()["error"]["fields"]["notebook"]
    call(client, "PATCH", f"notebooks/{notebook.slug}", {"chat_goal": "custom", "instructions": "Habla como un pirata."})
    call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿De qué trata?"})
    assert "Habla como un pirata." in gateway.calls[-1][3][0]["content"]
    call(client, "PATCH", f"notebooks/{notebook.slug}", {"chat_goal": "default"})
    call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿De qué trata?"})
    assert "pirata" not in gateway.calls[-1][3][0]["content"]


def test_without_sources_it_does_not_answer(client, world, notebook, gateway):
    login(client, world.lead)
    response = call(client, "POST", f"collections/{notebook.slug}/ask", {"question": "¿Qué?"})
    assert response.status_code == 409 and response.json()["error"]["code"] == "no_documents"


# -- Its conversations -----------------------------------------------------------------------------------------

def test_its_conversations_are_kept_in_the_server(client, world, notebook):
    login(client, world.lead)
    messages = [{"id": "m1", "role": "user", "kind": "ask", "text": "¿Qué es la refracción?", "sources": [],
                 "status": "done"},
                {"id": "m2", "role": "assistant", "kind": "ask", "text": "Es el cambio de dirección [1].",
                 "sources": [{"n": 1, "document": "Óptica", "url": "/x"}], "status": "done", "found": True}]
    created = call(client, "PUT", f"notebooks/{notebook.slug}/conversations/c1abcd", {"messages": messages})
    assert created.status_code == 201 and created.json()["title"] == "¿Qué es la refracción?"
    again = call(client, "PUT", f"notebooks/{notebook.slug}/conversations/c1abcd",
                 {"title": "Refracción", "messages": messages})
    assert again.status_code == 200 and again.json()["title"] == "Refracción"
    listed = call(client, "GET", f"notebooks/{notebook.slug}/conversations").json()["data"]
    assert [c["id"] for c in listed] == ["c1abcd"] and "messages" not in listed[0]
    got = call(client, "GET", f"notebooks/{notebook.slug}/conversations/c1abcd").json()
    assert got["messages"][1]["text"] == "Es el cambio de dirección [1]."
    bad = call(client, "PUT", f"notebooks/{notebook.slug}/conversations/c1abcd", {"messages": [{"role": "system"}]})
    assert bad.status_code == 400
    assert call(client, "PUT", f"notebooks/{notebook.slug}/conversations/x", {"messages": []}).status_code == 400
    assert call(client, "DELETE", f"notebooks/{notebook.slug}/conversations/c1abcd").status_code == 204
    assert call(client, "GET", f"notebooks/{notebook.slug}/conversations/c1abcd").status_code == 404


# -- Its notes -------------------------------------------------------------------------------------------------

def test_its_notes_and_a_note_as_a_source(client, world, notebook, gateway, django_capture_on_commit_callbacks):
    login(client, world.lead)
    created = call(client, "POST", f"notebooks/{notebook.slug}/notes",
                   {"title": "Refracción", "text": "Cambia de dirección [1].", "origin": "answer",
                    "sources": [{"n": 1, "document": "Óptica", "url": "/p/x/notebooks/y/docs/optica?hl=3", "text": "…"}]})
    assert created.status_code == 201, created.content
    note = created.json()
    assert note["origin"] == "answer" and note["sources"][0]["url"].startswith("http://testserver/")
    changed = call(client, "PATCH", f"notebooks/{notebook.slug}/notes/{note['id']}", {"text": "La luz cambia [1]."})
    assert changed.json()["text"] == "La luz cambia [1]." and changed.json()["title"] == "Refracción"
    with django_capture_on_commit_callbacks(execute=True):
        made = call(client, "POST", f"notebooks/{notebook.slug}/notes/{note['id']}/source")
    assert made.status_code == 201 and made.json()["title"] == "Refracción"
    run_queue()
    run_queue()
    doc = notebook.documents.get()
    assert "[1]" not in doc.current_version.text and "La luz cambia" in doc.current_version.text
    assert Note.objects.get(pk=note["id"]).document == doc
    assert call(client, "POST", f"notebooks/{notebook.slug}/notes/{note['id']}/source").status_code == 409
    assert call(client, "DELETE", f"notebooks/{notebook.slug}/notes/{note['id']}").status_code == 204
    assert notebook.documents.exists()                    # the source stays


# -- Its materials ---------------------------------------------------------------------------------------------

def worker():
    from jobs.models import Worker

    found, _ = Worker.objects.get_or_create(name="test-notebooks", defaults={"kind": "service", "slots": [
        {"name": "llm-chat", "resource": "llm-chat", "server": "local", "day": 4, "night": 4},
        {"name": "tts", "resource": "tts", "server": "local", "day": 4, "night": 4},
        {"name": "cpu", "resource": "cpu", "server": "local", "day": 4, "night": 4},
        {"name": "embedding", "resource": "embedding", "server": "local", "day": 4, "night": 4}]})
    return found


def model_answer(content: str) -> bytes:
    return (json.dumps({"custom_id": "line-0", "response": {"status_code": 200, "body": {
        "choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 50, "completion_tokens": 20}}},
        "error": None}) + "\n").encode()


def run_parts(answer=None, seen: list | None = None) -> int:
    """The parts of the materials as the worker would run them: the model answers `answer` (a text, a JSON, or what a
    function gives for the body of the request); the voice, some bytes; the merge, an MP3."""
    from jobs.files import storage as job_storage
    from jobs.queue import claiming, part_life, undelivered

    w, ran = worker(), 0
    while ran < 200:
        part = claiming.claim(w)
        if part is None:
            undelivered.deliver_events()
            part = claiming.claim(w)
            if part is None:
                break
        if seen is not None:
            seen.append((part, job_storage.read_bytes(part.input_path) if part.input_path else b""))
        if part.kind == "batch.run":
            line = json.loads(job_storage.read_bytes(part.input_path).decode().splitlines()[0])
            if line["url"] == "/v1/embeddings":
                from .conftest import fake_vector

                out = json.dumps({"custom_id": line["custom_id"], "response": {"status_code": 200, "body": {
                    "data": [{"index": i, "embedding": fake_vector(t)} for i, t in enumerate(line["body"]["input"])]}},
                    "error": None}) + "\n"
                part_life.complete(w, part.pk, out.encode(), {"input_tokens": 10})
            else:
                content = (answer(line["body"]) if callable(answer) else
                           answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False))
                part_life.complete(w, part.pk, model_answer(content), {"input_tokens": 50, "output_tokens": 20})
        elif part.kind == "speech.run":
            part_life.complete(w, part.pk, b"fLaC fake", {"characters": int(part.units)})
        elif part.kind == "speech.merge":
            part_life.complete(w, part.pk, b"ID3 fake mp3", {"seconds": 42.0})
        else:
            part_life.complete(w, part.pk, b"{}", {})
        ran += 1
    undelivered.deliver_events()
    return ran


CARDS = {"title": "Óptica en tarjetas", "cards": [{"front": "¿Qué es la refracción?", "back": "El cambio de dirección [1]."},
                                                 {"front": "Ley de la reflexión", "back": "Ángulos iguales [2]."}]}


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_a_material_is_a_deferred_job_with_structured_output(client, world, notebook, source):
    login(client, world.lead)
    kinds = call(client, "GET", f"notebooks/{notebook.slug}/materials").json()["kinds"]
    assert {k["kind"] for k in kinds} >= {"study_guide", "flashcards", "quiz", "mind_map", "audio"}
    asked = call(client, "POST", f"notebooks/{notebook.slug}/materials",
                 {"kind": "flashcards", "options": {"focus": "la refracción", "difficulty": "hard", "count": "more"}})
    assert asked.status_code == 201, asked.content
    material = asked.json()
    assert material["status"] == "pending" and material["options"]["difficulty"] == "hard"
    seen = []
    run_parts(CARDS, seen)
    part, data = seen[0]
    line = json.loads(data)
    assert part.resource == "llm-chat" and line["body"]["response_format"]["type"] == "json_schema"
    system = line["body"]["messages"][0]["content"]
    assert "la refracción" in system and "difícil" in system and "unas 20" in system
    assert "ley de Snell" in line["body"]["messages"][1]["content"]
    ready = call(client, "GET", f"notebooks/{notebook.slug}/materials/{material['id']}").json()
    assert ready["status"] == "ready" and ready["title"] == "Óptica en tarjetas"
    assert ready["result"]["cards"][0]["back"] == "El cambio de dirección [1]."
    assert ready["sources"][0]["document"] == "Óptica" and ready["sources"][0]["url"].startswith("http://testserver/")
    # As a source of the notebook.
    made = call(client, "POST", f"notebooks/{notebook.slug}/materials/{material['id']}/source")
    assert made.status_code == 201 and made.json()["title"] == "Óptica en tarjetas"


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
@pytest.mark.parametrize("kind", ["quiz", "flashcards", "audio"])
def test_a_material_is_asked_without_reasoning(client, world, notebook, source, kind):
    """A model that reasons (Qwen) spends the max_tokens of a material reasoning and gives it cut (in the classroom,
    94 % of the quizzes); the materials and the script of the audio ask it not to reason, with the fields that the
    catalog of compute says for their model (docs/design/notebooks.md, 8.4)."""
    from queve_common.model_doubles import chat as double

    bodies = []

    def reasoning_model(body: dict) -> str:
        """The double of a model that reasons all its max_tokens unless it is asked not to."""
        bodies.append(body)
        _, pieces, _ = double.written(double.answer(body), body, reasoning=body["max_tokens"])
        return "".join(pieces)

    login(client, world.lead)
    material = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": kind}).json()
    run_parts(reasoning_model)
    found = call(client, "GET", f"notebooks/{notebook.slug}/materials/{material['id']}").json()
    assert found["status"] == "ready", found
    assert bodies[0]["chat_template_kwargs"] == {"enable_thinking": False}


def test_a_material_with_the_quota_exhausted_is_a_422_budget_exceeded(client, world, notebook, source, monkeypatch):
    """As LiteLLM 1.114.1 answers a budget that ran out (docs/design/custom-services.md, 4.7): queve refuses the job
    with 422 quota_exceeded, and the notebook says it with its code, quota_exhausted, and the type budget_exceeded."""
    from documents import governance

    class Refusing:
        def create(self, *args, **kwargs):
            raise governance.JobRefused("Has alcanzado tu límite semanal en el proyecto «Física».", "quota_exceeded",
                                        422)

    monkeypatch.setattr(governance, "jobs", Refusing)
    login(client, world.lead)
    asked = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "flashcards"})
    error = asked.json()["error"]
    assert (asked.status_code, error["code"], error["type"]) == (422, "quota_exhausted", "budget_exceeded")
    assert error["message"].startswith("Has alcanzado tu límite semanal")


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_an_answer_without_its_shape_fails_the_material(client, world, notebook, source):
    login(client, world.lead)
    material = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "quiz"}).json()
    run_parts("esto no es JSON")
    failed = call(client, "GET", f"notebooks/{notebook.slug}/materials/{material['id']}").json()
    assert failed["status"] == "failed" and "formato" in failed["error"]
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "nada"}).status_code == 400
    assert call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "overview"}).status_code == 400


def test_a_material_whose_model_does_not_answer_does_not_speak_of_its_format(world, notebook):
    material = Material.objects.create(collection=notebook, kind="quiz", created_by=world.lead.username)
    line = {"id": "1", "error": {"message": "BadRequestError: Priority scheduling is not enabled."}}
    notebooks.script_done(types.SimpleNamespace(params={"material": material.pk}), None, json.dumps(line).encode())
    material.refresh_from_db()
    assert material.status == "failed" and material.error.startswith("El modelo no ha contestado")
    assert "formato" not in material.error and "BadRequest" not in material.error


def test_the_answers_of_the_model_are_checked(client):
    from documents import notebook_prompts as prompts

    quiz = prompts.check("quiz", {"title": "T", "questions": [
        {"question": "¿?", "options": ["a", "b", "c", "d"], "answer": 9, "hint": "", "explanation": ""},
        {"question": "¿Bien?", "options": ["a", "b", "c", "d"], "answer": 1, "hint": "h", "explanation": "e [1]"}]})
    assert len(quiz["questions"]) == 1 and quiz["questions"][0]["answer"] == 1
    tree = prompts.check("mind_map", {"title": "", "root": {"label": "Óptica", "children": [
        {"label": "Refracción", "children": [{"label": "Snell", "children": [{"label": "Hondo"}]}]}]}})
    assert tree["title"] == "Óptica" and tree["root"]["children"][0]["children"][0]["label"] == "Snell"
    with pytest.raises(prompts.Invalid):
        prompts.check("flashcards", {"cards": []})
    # What does not cite goes without citations, and a card that was only one goes.
    cards = prompts.check("flashcards", {"title": "T", "cards": [{"front": "[1]", "back": "Algo [1]."},
                                                                 {"front": "¿Qué es TCP? [2]", "back": "Un protocolo [2]."}]})
    assert cards["cards"] == [{"front": "¿Qué es TCP?", "back": "Un protocolo [2]."}]
    assert notebooks.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    # What is copied from the example goes: its title, and the cards equal to its own.
    copied = prompts.check("flashcards", {"title": "Repaso de la fotosíntesis", "cards": [
        {"front": "¿Dónde ocurre la fotosíntesis?", "back": "En los cloroplastos [2]."},
        {"front": "¿Qué es TCP?", "back": "Un protocolo [1]."}]})
    assert copied == {"title": "", "cards": [{"front": "¿Qué es TCP?", "back": "Un protocolo [1]."}]}
    # The example that each template shows the model has the shape of its kind, and goes in its instructions.
    for kind in prompts.TEMPLATES:
        prompts.check(kind, prompts.EXAMPLES[kind])
        assert "Forma de la respuesta" in prompts.instructions(kind, prompts.clean_options(kind, {}))


def test_the_script_of_the_audio_has_no_turns_of_one_word():
    """The voice makes sounds up with one or two words: a filler goes and a short turn goes with that beside it of its presenter;
    what is an answer, or has none beside it, stays in its place."""
    from documents import notebook_prompts as prompts

    def turns(*given):
        return [(t["speaker"], t["text"]) for t in
                prompts.check("audio", {"turns": [{"speaker": s, "text": t} for s, t in given]})["turns"]]

    a, b = ("A", "La luz cambia de dirección en el agua."), ("B", "Y por eso el lápiz parece roto.")
    assert turns(a, ("B", "¡Exacto!"), ("A", "Eso es la refracción de la luz."), ("B", "¿Y eso por qué?"), b) == [
        a, ("A", "Eso es la refracción de la luz."), b]
    assert turns(a, ("A", "Ni más ni menos"), b) == [("A", f"{a[1]} Ni más ni menos"), b]
    assert turns(("B", "Atención"), b, a) == [("B", f"Atención. {b[1]}"), a]
    asks = ("A", "¿Y le pasa a toda la luz?")
    assert turns(asks, ("B", "Sí."), a, b) == [asks, ("B", "Sí."), a, b]
    assert turns(a, ("B", "Solo en el agua."), asks) == [a, ("B", "Solo en el agua."), asks]
    assert turns(("A", "Exacto."), ("B", "Claro.")) == [("A", "Exacto."), ("B", "Claro.")]
    assert "«exacto»" not in prompts.instructions("audio", {}) and "frase completa" in prompts.instructions("audio", {})


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_the_audio_overview(client, world, notebook, source):
    login(client, world.lead)
    script = {"title": "La luz", "turns": [{"speaker": "A", "text": "Hola, hoy hablamos de la luz."},
                                           {"speaker": "B", "text": "¿Y qué es la refracción?"},
                                           {"speaker": "A", "text": "El cambio de dirección de la luz."}]}
    asked = call(client, "POST", f"notebooks/{notebook.slug}/materials",
                 {"kind": "audio", "options": {"format": "debate", "length": "short"}})
    assert asked.status_code == 201, asked.content
    seen = []
    run_parts(script, seen)
    voices = [(p.params["voice"], data.decode()) for p, data in seen if p.kind == "speech.run"]
    assert [v for v, _ in voices] == ["ef_dora", "em_alex", "ef_dora", "em_alex"]   # the notice first, then each turn
    assert "inteligencia artificial" in voices[0][1] and voices[2][1] == "¿Y qué es la refracción?"
    material = call(client, "GET", f"notebooks/{notebook.slug}/materials/{asked.json()['id']}").json()
    assert material["status"] == "ready" and material["audio"] and material["result"]["seconds"] == 42.0
    assert material["result"]["turns"][1]["speaker"] == "B"
    audio = client.get(material["audio"])
    assert audio.status_code == 200 and audio["Content-Type"] == "audio/mpeg"
    assert b"".join(audio.streaming_content) == b"ID3 fake mp3"
    assert call(client, "DELETE", f"notebooks/{notebook.slug}/materials/{material['id']}").status_code == 204
    assert not Material.objects.filter(pk=material["id"]).exists()


@pytest.mark.parametrize("said, both", [
    ([("ef_dora", "Dora"), ("em_alex", "Álex")], {"A": "em_alex", "B": "ef_dora"}),
    ([("vivian", "Vivian"), ("ryan", "Ryan"), ("eric", "Eric")], {"A": "ryan", "B": "vivian"}),
    ([("vivian", "Vivian")], {"A": "vivian", "B": "vivian"}),
    ([], {"A": "", "B": ""})])
def test_the_presenters_speak_with_the_voices_of_the_place(settings, said, both):
    """A model of speech that is not that of queve refuses the names of its voices. Without names, that of the model by default."""
    settings.JOBS_TTS_VOICES = said
    assert notebooks.presenters() == both


def test_the_audio_overview_says_what_it_waits_for(client, world, notebook, settings):
    """Where the voice is made in a batch of the platform, that takes hours; and where nobody says so, nothing."""
    login(client, world.lead)
    assert call(client, "GET", f"notebooks/{notebook.slug}").json()["audio_waits"] == ""
    settings.JOBS_TTS_WAITS = "Puede tardar horas."
    assert call(client, "GET", f"notebooks/{notebook.slug}").json()["audio_waits"] == "Puede tardar horas."


def test_a_notebook_whose_search_goes_only_by_words_says_so(client, world, notebook, source, settings):
    """To whoever sees its sources, and with what can be done there: a source has no «Publicar»."""
    login(client, world.lead)
    where = f"notebooks/{notebook.slug}"
    assert call(client, "GET", where).json()["words_only"] == ""
    settings.DOCUMENTS_EMBEDDING_MODEL = "another"
    said = call(client, "GET", where).json()["words_only"]
    assert said.startswith("1 fuente se busca ahora solo por palabras") and "vuelve a añadirla" in said and "Publicar" not in said
    settings.DOCUMENTS_EMBEDDING_MODEL = ""
    assert "no tiene un modelo que busque por el significado" in call(client, "GET", where).json()["words_only"]


@pytest.mark.in_queve("the catalog of services of queve")
def test_the_audio_overview_needs_the_speech(client, world, notebook, source):
    world.project.services_offered = [s for s in world.project.services_offered if s != catalog.SPEECH]
    world.project.save()
    login(client, world.lead)
    refused = call(client, "POST", f"notebooks/{notebook.slug}/materials", {"kind": "audio"})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "not_offered"
    assert "audio" not in {k["kind"] for k in call(client, "GET", f"notebooks/{notebook.slug}/materials").json()["kinds"]}


@pytest.mark.in_queve("its parts run by the worker on the real queue (run_parts, run)")
def test_the_overview_is_made_by_itself_and_names_the_notebook(client, world, notebook, source):
    Collection.objects.filter(pk=notebook.pk).update(name=notebooks.DEFAULT_NAME)
    notebooks.sources_changed(notebook.pk)
    overview = notebook.materials.get(kind="overview")
    notebooks.sources_changed(notebook.pk)                   # one at a time: this one, made again at the end
    assert notebook.materials.filter(kind="overview").count() == 1
    assert Material.objects.get(pk=overview.pk).options["stale"]
    run_parts({"title": "La luz y sus cambios", "summary": "Trata de la refracción [1].",
               "questions": ["¿Qué es?", "¿Por qué?", "¿Cómo?"]})
    notebook.refresh_from_db()
    assert notebook.name == "La luz y sus cambios"
    login(client, world.lead)
    data = call(client, "GET", f"notebooks/{notebook.slug}").json()
    assert data["overview"]["result"]["questions"] == ["¿Qué es?", "¿Por qué?", "¿Cómo?"]
    # Without a title of its own (copied from the example), that of its first source.
    Collection.objects.filter(pk=notebook.pk).update(name=notebooks.DEFAULT_NAME)
    notebooks.sources_changed(notebook.pk)
    run_parts({"title": "La fotosíntesis", "summary": "Trata de la luz [1].", "questions": ["¿A?", "¿B?", "¿C?"]})
    notebook.refresh_from_db()
    assert notebook.name == "Óptica"


# -- The pages -------------------------------------------------------------------------------------------------

@pytest.mark.in_queve("the pages of the shell of queve, which render the app")
def test_the_pages_of_the_notebooks(client, world, notebook, source):
    login(client, world.lead)
    page = client.get(f"/p/{world.project.slug}/notebooks/")
    assert page.status_code == 200 and b'id="queve-app"' in page.content       # the page of the shell
    # What its component shows (frontend/src/lists/NotebooksPage.tsx), and «Crear un cuaderno», untitled.
    listed = call(client, "GET", f"projects/{world.project.slug}/notebooks").json()
    assert listed["can_create"] and [c["name"] for c in listed["data"]] == ["Física"] and not listed["refusal"]
    created = call(client, "POST", f"projects/{world.project.slug}/notebooks", {})
    assert created.status_code == 201 and created.json()["name"] == notebooks.DEFAULT_NAME
    data = boot(client, notebook.get_absolute_url())
    assert data["collection"]["kind"] == "notebook" and data["collection"]["notebook"]["api"] == f"{API}notebooks/{notebook.slug}"
    assert data["collection"]["notebook"]["audio"] and data["viewer"]["manage"]
    assert client.get(f"{notebook.get_absolute_url()}docs/{source.slug}").status_code == 200
    # The card of the service in the project.
    from documents.contributions import custom_cards

    cards = {c["id"]: c for c in custom_cards(world.project, world.lead, True)}
    assert cards["notebooks"]["created"] == 2 and cards["notebooks"]["can_create"]
    login(client, world.student)
    assert b"F\xc3\xadsica" not in client.get(f"/p/{world.project.slug}/notebooks/").content


def test_with_the_feature_off_they_are_not_there(client, world, notebook, settings):
    feature_off(settings, "notebooks")
    login(client, world.lead)
    assert client.get(f"/p/{world.project.slug}/notebooks/").status_code == 404
    assert client.get(notebook.get_absolute_url()).status_code == 404
    response = call(client, "GET", f"notebooks/{notebook.slug}")
    assert response.status_code == 404 and response.json()["error"]["code"] == "feature_disabled"


@pytest.mark.in_queve("the catalog of services of queve")
def test_the_gateway_takes_the_notebooks_as_their_service(world):
    """What the portal asks on behalf of a member (pu:…) is checked against the notebooks if the project offers them
    and not the experts."""
    world.project.services_offered = [s for s in world.project.services_offered if s != catalog.EXPERTS]
    world.project.save()
    assert catalog.portal_service(world.project) == catalog.NOTEBOOKS
    world.project.services_offered = [*world.project.services_offered, catalog.EXPERTS]
    assert catalog.portal_service(world.project) == catalog.EXPERTS


def test_deleting_it(client, world, notebook, source):
    login(client, world.lead)
    assert call(client, "DELETE", f"notebooks/{notebook.slug}").status_code == 400
    assert call(client, "DELETE", f"notebooks/{notebook.slug}", HTTP_QUEVE_CONFIRM=notebook.slug).status_code == 204
    assert not Collection.objects.filter(pk=notebook.pk).exists()


def test_documents_of_my_documents_go_to_a_notebook(client, world, notebook, gateway, django_capture_on_commit_callbacks):
    """«Añadir a un cuaderno» from «Mis documentos»: copied with their conversion and published by themselves."""
    from documents import access

    from .test_kinds import add_mine

    mine = access.my_documents(world.lead, world.project)
    doc = add_mine(world.lead, mine, "Artículo")
    login(client, world.lead)
    with django_capture_on_commit_callbacks(execute=True):
        copied = call(client, "POST", f"collections/{notebook.slug}/documents/copy", {"from": mine.slug, "documents": [doc.pk]})
    assert copied.status_code == 201, copied.content
    run_queue()
    source = notebook.documents.get()
    assert source.title == "Artículo" and source.current_version is not None


def test_a_card_shows_the_overview_as_plain_text():
    assert notebooks.plain("## Óptica\n\nLa **refracción** [1] cambia la `dirección` [2, 3].") == "Óptica\n\nLa refracción cambia la dirección."
