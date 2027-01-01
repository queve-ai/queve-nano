"""The agent of the experts (documents/agent.py; docs/design/documents.md, 5.4): the search before the first turn,
the tools over the documents of the scope, the steps that the page shows, the text of the answer as it comes, and the
citations by reference, which the service completes and checks."""

import json

import pytest

from documents import agent
from documents.models import QuestionLog

from .conftest import api, publish_markdown

pytestmark = pytest.mark.django_db
API = {"HTTP_X_REQUESTED_WITH": "documents", "content_type": "application/json"}
TEXT = ("# Reglamento de evaluación\n\n"
        "## Artículo 1. Objeto\n\nEste reglamento regula la evaluación de los estudiantes de grado y de máster.\n\n"
        "## Artículo 2. Convocatorias\n\n"
        "Hay dos convocatorias por curso para cada asignatura, la ordinaria y la extraordinaria. "
        "La convocatoria extraordinaria se celebra en el mes de julio.\n\n"
        "## Artículo 3. Revisión\n\n"
        "El estudiante podrá pedir la revisión de su calificación en el plazo de cinco días hábiles.\n")


class Model:
    """The model, turn by turn: each turn, what it reasons, the tools it asks for or its final answer."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.asked = []

    def __call__(self, payer, model, messages, tools, max_tokens):
        self.asked.append({"payer": payer, "model": model, "messages": [dict(m) for m in messages], "tools": tools})
        turn = self.turns.pop(0)
        if turn.get("reasoning"):
            yield {"reasoning": turn["reasoning"]}
        if "calls" in turn:
            yield {"tool_calls": [{"id": f"c{i}", "name": n, "arguments": json.dumps(a, ensure_ascii=False)}
                                  for i, (n, a) in enumerate(turn["calls"])]}
        else:
            text = turn["answer"] if isinstance(turn["answer"], str) else json.dumps(turn["answer"], ensure_ascii=False)
            for i in range(0, len(text), 7):        # in pieces, as it comes
                yield {"delta": text[i:i + 7]}
        yield {"usage": {"prompt_tokens": 1000, "completion_tokens": 50}}


@pytest.fixture
def agent_on(settings):
    settings.DOCUMENTS_ANSWER_STRATEGY = "agent"
    return settings


@pytest.fixture
def norms(world, collection, gateway):
    return publish_markdown(world.lead, collection, "Reglamento", TEXT)


def login(client, user):
    client.force_login(user, backend="accounts.auth.KeycloakBackend")
    return client


def events(response) -> list[dict]:
    body = b"".join(response.streaming_content).decode()
    return [json.loads(line[5:]) for line in body.split("\n\n") if line.startswith("data:")]


def ask(client, question="¿Cuántas convocatorias hay?"):
    return events(client.post(api("ask"), json.dumps({"question": question, "stream": True}), **API))


def test_the_agent_searches_first_reads_and_answers_with_its_citations_checked(client, world, norms, gateway,
                                                                               agent_on, monkeypatch):
    model = Model({"reasoning": "Leo el artículo 2.", "calls": [("read", {"id": "artículo 2"})]},
                  {"answer": {"respuesta": "Hay dos convocatorias por curso [1], y la extraordinaria es en julio [2].",
                              "fuentes": [{"apartado": "art-2", "inicio": "Hay dos convocatorias por curso"},
                                          {"apartado": "art-2", "inicio": "La convocatoria extraordinaria se celebra"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    found = ask(client)
    kinds = [e["type"] for e in found]
    # The search before the first turn, then what the model thinks and reads, the answer as it comes and the check.
    steps = [(e["tool"], e["status"]) for e in found if e["type"] == "step"]
    assert steps == [("search", "running"), ("search", "done"), ("read", "running"), ("read", "done"),
                     ("check", "running"), ("check", "done")]
    assert next(e for e in found if e["type"] == "step" and e["tool"] == "read" and e["status"] == "done")[
        "label"] == "Leyendo Artículo 2. Convocatorias"
    assert "".join(e.get("text", "") for e in found if e["type"] == "thinking") == "Leo el artículo 2."
    assert kinds.index("thinking") < kinds.index("delta") < kinds.index("sources") < kinds.index("done")
    assert "".join(e["text"] for e in found if e["type"] == "delta") == (
        "Hay dos convocatorias por curso [1], y la extraordinaria es en julio [2].")
    sources = next(e for e in found if e["type"] == "sources")["sources"]
    assert [s["quote"] for s in sources] == [
        "Hay dos convocatorias por curso para cada asignatura, la ordinaria y la extraordinaria.",
        "La convocatoria extraordinaria se celebra en el mes de julio."]
    assert [s["n"] for s in sources] == [1, 2] and all("/docs/reglamento?hl=" in s["url"] for s in sources)
    # The first turn already has the search of the question, as a call of the model, and the tools.
    first = model.asked[0]
    assert [m["role"] for m in first["messages"]] == ["system", "user", "assistant", "tool"]
    assert first["messages"][2]["tool_calls"][0]["function"]["name"] == "search"
    assert "Hay dos convocatorias" in first["messages"][3]["content"]
    assert {t["function"]["name"] for t in first["tools"]} == {"search", "outline", "read"}
    # The rules of the expert go with the task; who pays, as with one search.
    assert "sugiere preguntar a el profesor" in first["messages"][0]["content"]
    assert (first["payer"].project, first["payer"].subject) == (world.project.slug, world.student.username)
    # The second turn has what it read.
    assert "id art-2 · Artículo 2. Convocatorias" in model.asked[1]["messages"][-1]["content"]
    log = QuestionLog.objects.get()
    assert (log.outcome, log.input_tokens, log.output_tokens, log.citations) == ("answered", 2000, 100, 2)


def test_a_citation_that_is_not_in_the_documents_is_not_shown(client, world, norms, gateway, agent_on, monkeypatch):
    model = Model({"answer": {"respuesta": "Hay dos convocatorias [1] y tres revisiones [2].", "fuentes": [
        {"apartado": "art-2", "inicio": "Hay dos convocatorias por curso"},
        {"apartado": "art-3", "inicio": "El estudiante tendrá tres revisiones al año"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    found = ask(client)
    sources = next(e for e in found if e["type"] == "sources")["sources"]
    assert [s["section"] for s in sources] == ["Artículo 2. Convocatorias"]
    check = [e for e in found if e["type"] == "step" and e["tool"] == "check" and e["status"] == "done"][0]
    assert check["error"] and check["summary"] == "1 cita comprobada; 1 no está en los documentos"
    assert any(e["type"] == "notice" and "no está en los documentos" in e["message"] for e in found)


def test_the_sources_keep_the_numbers_that_the_answer_cites(client, world, norms, gateway, agent_on, monkeypatch):
    """The text of the answer is on the page before its citations are checked: a citation that is not in the
    documents is left out without renumbering the others, or every [n] after it would point at the wrong source."""
    model = Model({"answer": {"respuesta": "Tres revisiones [1], dos convocatorias [2] y cinco días [3].", "fuentes": [
        {"apartado": "art-3", "inicio": "El estudiante tendrá tres revisiones al año"},
        {"apartado": "art-2", "inicio": "Hay dos convocatorias por curso"},
        {"apartado": "art-3", "inicio": "El estudiante podrá pedir la revisión"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    sources = next(e for e in ask(client) if e["type"] == "sources")["sources"]
    assert [(s["n"], s["section"]) for s in sources] == [(2, "Artículo 2. Convocatorias"), (3, "Artículo 3. Revisión")]


def test_an_answer_without_the_numbers_of_its_sources_ends_with_them(client, world, norms, gateway, agent_on, monkeypatch):
    """A model that gives the sources and forgets their [n]: the answer still leads to them."""
    model = Model({"answer": {"respuesta": "Hay dos convocatorias.", "fuentes": [
        {"n": 1, "apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    assert "".join(e["text"] for e in ask(client) if e["type"] == "delta") == "Hay dos convocatorias. [1]"
    assert "[1]" in model.asked[0]["messages"][1]["content"]


def test_an_answer_without_the_reranker_says_so(client, world, norms, gateway, agent_on, monkeypatch, settings):
    gateway.reranker = False
    model = Model({"calls": [("search", {"query": "convocatorias"})]},
                  {"answer": {"respuesta": "Hay dos [1].", "fuentes": [
                      {"apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    assert any(e["type"] == "notice" and "reordenador" in e["message"] for e in ask(client))
    settings.DOCUMENTS_ANSWER_STRATEGY = "rag"
    assert any(e["type"] == "notice" and "reordenador" in e["message"] for e in ask(client))


def test_an_expert_answers_with_the_agent_unless_the_rag_is_chosen(client, world, norms, gateway, monkeypatch,
                                                                    settings):
    """The answer in one step was right in 44 % of the questions of a norm, the agent in more than 90 %
    (study «Agentes para consultar documentos»): the agent is the default."""
    from documents import conf

    settings.DOCUMENTS_ANSWER_STRATEGY = conf.DOCUMENTS_ANSWER_STRATEGY
    model = Model({"answer": {"respuesta": "Hay dos [1].", "fuentes": [
        {"apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    assert any(e["type"] == "sources" and e["sources"] for e in ask(client)) and model.asked


def test_the_checks_before_the_answer_are_on_unless_turned_off(world, collection, settings):
    assert "Before the final answer" in agent.system_prompt(collection, "", [])
    assert "exceptions" in agent.system_prompt(collection, "", []) and "[3, art-9] is wrong" in agent.TASK
    settings.DOCUMENTS_AGENT_CHECKS = False
    assert "Before the final answer" not in agent.system_prompt(collection, "", [])


def test_a_citation_has_the_page_of_its_sentence(client, world, collection, norms, gateway, agent_on, monkeypatch):
    """The slides of one title are one section (textproc.repeated_headings): its citations go to the page of the
    sentence, not to the first slide."""
    publish_markdown(world.lead, collection, "Diapositivas", "<!-- page 1 -->\n\n## Formularios\n\n"
                     "Un formulario envía datos al servidor.\n\n<!-- page 2 -->\n\n## Formularios\n\n"
                     "El atributo enctype indica cómo se codifican los ficheros.\n")
    from documents.models import Document
    doc = Document.objects.get(title="Diapositivas")
    model = Model({"answer": {"respuesta": "Con enctype [1].", "fuentes": [
        {"documento": doc.pk, "apartado": "formularios", "inicio": "El atributo enctype indica cómo"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    sources = next(e for e in ask(client) if e["type"] == "sources")["sources"]
    assert [(s["section"], s["page"]) for s in sources] == [("Formularios", 2)]


def test_reading_a_section_of_several_slides_shows_their_pages(world, collection, norms, gateway):
    """The model wrote «page 11» for a sentence of the next slide: it only saw the page where the section begins."""
    from documents.access import Identity
    from documents.service import Scope

    publish_markdown(world.lead, collection, "Diapositivas", "<!-- page 11 -->\n\n## Mostrar la imagen\n\n"
                     "La ruta lee el fichero.\n\n<!-- page 12 -->\n\n## Mostrar la imagen\n\n"
                     "Se comprueba que la ruta no sale de la carpeta.\n")
    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    doc = next(d for d in library.documents if d.title == "Diapositivas")
    text, _ = agent.Tools(who, Scope(collection), library).call("read", {"id": "mostrar-la-imagen",
                                                                         "document": f"d{doc.pk}"})
    assert text.index("(page 12)") < text.index("Se comprueba")


FEES = ("## Coste de los títulos\n\nLos precios se publican en la web una vez aprobados.\n\n"
        "## [Decreto de Tasas](http://example.org/tasas.pdf)\n\n| Título | Ordinaria |\n|---|---|\n"
        "| Grado | 154,32 € |\n\n## Otros\n\n| Concepto | Precio |\n|---|---|\n| Certificación académica | 27,54 € |\n")


def _read(world, collection, title, text, section):
    from documents.access import Identity
    from documents.service import Scope

    publish_markdown(world.lead, collection, title, text)
    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    doc = next(d for d in library.documents if d.title == title)
    anchor = next(s.anchor for s in library.sections[doc.pk] if s.title.startswith(section))
    return agent.Tools(who, Scope(collection), library).call("read", {"id": anchor, "document": f"d{doc.pk}"})[0]


def test_reading_a_small_section_shows_the_sections_around_it(world, collection, norms, gateway):
    """A link in bold became a heading («Decreto de Tasas») and split a short fee sheet in three: the model read the
    first part, which only says that the fees are published on the web, and answered that the fee was not there."""
    text = _read(world, collection, "Tasas", FEES, "Coste")
    assert "154,32" in text and "27,54" in text
    assert text.index("Los precios") < text.index("154,32") < text.index("27,54")


def test_reading_a_long_section_shows_only_that_section(world, collection, norms, gateway):
    long = "## Primero\n\n" + "Una frase del primer apartado. " * 200 + "\n\n## Segundo\n\nOtra cosa.\n"
    text = _read(world, collection, "Largo", long, "Primero")
    assert "Otra cosa" not in text


def test_a_search_below_the_threshold_still_shows_what_it_found(world, collection, norms, gateway, settings):
    """The table of fees came first, but with a score of the reranker under the threshold: the agent was told that
    there was nothing relevant, and answered that the fee was not in the documents."""
    from documents.access import Identity
    from documents.service import Scope

    settings.DOCUMENTS_AGENT_RERANK_THRESHOLD = 1000
    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    text, step = agent.Tools(who, Scope(collection), library).call("search", {"query": "convocatorias por curso"})
    assert "Hay dos convocatorias por curso" in text
    assert "low" in text.split("\n")[0].lower() and step.summary.startswith("Poco relevante")


def test_the_agent_has_its_own_threshold(world, collection, norms, gateway, settings):
    """The threshold of the agent (−2, for the raw logits of bge) was also that of the RAG, which then answered a
    question without an answer in the documents instead of saying that it is not there."""
    from documents.access import Identity
    from documents.service import Scope

    settings.DOCUMENTS_RERANK_THRESHOLD, settings.DOCUMENTS_AGENT_RERANK_THRESHOLD = 1000, -1000
    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    text, step = agent.Tools(who, Scope(collection), library).call("search", {"query": "convocatorias por curso"})
    assert "Hay dos convocatorias por curso" in text and not step.summary.startswith("Poco relevante")


def test_a_source_keeps_the_number_the_model_gave_it(client, world, collection, norms, gateway, agent_on,
                                                     monkeypatch):
    """The model wrote [2] for the first source of its list: with its "n", the citation goes to the right one."""
    model = Model({"answer": {"respuesta": "En julio [2]; dos por curso [1].", "fuentes": [
        {"n": 2, "apartado": "art-2", "inicio": "La convocatoria extraordinaria"},
        {"n": 1, "apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    sources = next(e for e in ask(client) if e["type"] == "sources")["sources"]
    assert {s["n"]: s["quote"][:12] for s in sources} == {2: "La convocato", 1: "Hay dos conv"}


def test_an_answer_with_unescaped_quotes_is_not_cut(client, world, collection, norms, gateway, agent_on, monkeypatch):
    """The model wrote «un "esquema"» without escaping the quotes: the answer was cut there and lost its sources."""
    raw = ('{"respuesta": "No hay que definir un "esquema" antes de insertar [1].", "fuentes": '
           '[{"n": 1, "apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}]}')
    monkeypatch.setattr("documents.llm.turn", Model({"answer": raw}))
    login(client, world.student)
    got = ask(client)
    assert "".join(e["text"] for e in got if e["type"] == "delta") == \
        'No hay que definir un "esquema" antes de insertar [1].'
    assert len(next(e for e in got if e["type"] == "sources")["sources"]) == 1


def test_a_source_with_unescaped_quotes_does_not_lose_the_others(client, world, collection, norms, gateway, agent_on,
                                                                   monkeypatch):
    """A quote of code with quotes without escaping (import "./file.js") made the whole list of sources invalid: the
    answer cited [1] and [2] and went without any."""
    raw = ('{"respuesta": "Dos por curso [1]; se importa con \\"import\\" [2].", "fuentes": ['
           '{"n": 1, "apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}, '
           '{"n": 2, "apartado": "art-2", "inicio": "import "./file.js" sin nada"}]}')
    monkeypatch.setattr("documents.llm.turn", Model({"answer": raw}))
    login(client, world.student)
    got = ask(client)
    assert 1 in [s["n"] for s in next(e for e in got if e["type"] == "sources")["sources"]]


def test_an_answer_cut_in_its_sources_keeps_those_that_arrived(client, world, collection, norms, gateway, agent_on,
                                                               monkeypatch):
    """The turn ran out of tokens in the middle of the list of sources: the answer went without any."""
    raw = ('{"respuesta": "Dos por curso [1]; en julio [2].", "fuentes": ['
           '{"n": 1, "apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}, '
           '{"n": 2, "apartado": "art-2", "inicio": "La convocatoria extra')
    monkeypatch.setattr("documents.llm.turn", Model({"answer": raw}))
    login(client, world.student)
    got = ask(client)
    assert "".join(e["text"] for e in got if e["type"] == "delta") == "Dos por curso [1]; en julio [2]."
    assert [s["n"] for s in next(e for e in got if e["type"] == "sources")["sources"]] == [1]


def test_an_answer_in_plain_text_is_asked_again_as_json(client, world, collection, norms, gateway, agent_on,
                                                        monkeypatch):
    """The model wrote its answer in plain text, with its [n], instead of the JSON: it went without sources."""
    model = Model({"answer": "Hay dos convocatorias por curso [1]."},
                  {"answer": {"respuesta": "Hay dos convocatorias por curso [1].", "fuentes": [
                      {"n": 1, "apartado": "art-2", "inicio": "Hay dos convocatorias por curso"}]}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    got = ask(client)
    assert "".join(e["text"] for e in got if e["type"] == "delta") == "Hay dos convocatorias por curso [1]."
    assert len(next(e for e in got if e["type"] == "sources")["sources"]) == 1
    assert "JSON" in model.asked[1]["messages"][-1]["content"]


def test_a_turn_that_only_reasons_is_asked_again_for_the_answer(client, world, collection, norms, gateway,
                                                                  agent_on, monkeypatch):
    """The model spent all the tokens of a turn reasoning and the answer was empty, without a notice."""
    model = Model({"reasoning": "Pienso…", "answer": ""}, {"answer": {"respuesta": "Veinte días.", "fuentes": []}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    got = ask(client)
    assert "".join(e["text"] for e in got if e["type"] == "delta") == "Veinte días."
    assert model.asked[1]["tools"] is None and model.asked[1]["messages"][-1]["content"] == agent.EMPTY


def test_without_an_answer_after_asking_again_it_says_so(client, world, collection, norms, gateway, agent_on,
                                                        monkeypatch):
    monkeypatch.setattr("documents.llm.turn", Model({"answer": ""}, {"answer": ""}))
    login(client, world.student)
    assert agent.NO_ANSWER in [e["message"] for e in ask(client) if e["type"] == "notice"]


def test_the_documents_are_named_so_that_they_are_not_taken_for_citations(world, collection, norms, gateway):
    """With «1: Reglamento…» the model wrote [2] for the second document instead of the second source."""
    from documents.access import Identity
    from documents.service import Scope

    other = publish_markdown(world.lead, collection, "Otro", "# Otro\n\n## Artículo 1. Uno\n\nTexto del otro.\n")
    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    prompt = agent.system_prompt(collection, "", library.documents)
    assert f"- d{other.pk}: Otro" in prompt and f"- {other.pk}:" not in prompt
    assert library.document(f"d{other.pk}") == other and library.document(str(other.pk)) == other
    text, _ = agent.Tools(who, Scope(collection), library).call("search", {"query": "Texto del otro", "mode": "literal"})
    assert f"document d{other.pk} ·" in text


def test_without_the_json_asked_for_its_text_goes_without_sources(client, world, norms, gateway, agent_on,
                                                                  monkeypatch):
    """Not the JSON even after asking again for it: its text, without sources."""
    monkeypatch.setattr("documents.llm.turn", Model({"answer": "Hay dos convocatorias."},
                                                    {"answer": "Hay dos convocatorias."}))
    login(client, world.student)
    found = ask(client)
    assert "".join(e["text"] for e in found if e["type"] == "delta") == "Hay dos convocatorias."
    assert next(e for e in found if e["type"] == "sources")["sources"] == []
    assert found[-1]["type"] == "done" and found[-1]["found"]


def test_at_the_limit_of_steps_it_must_answer_without_tools(client, world, norms, gateway, agent_on, settings,
                                                            monkeypatch):
    settings.DOCUMENTS_AGENT_MAX_STEPS = 2
    settings.DOCUMENTS_AGENT_PRESEARCH = False
    model = Model({"calls": [("outline", {})]}, {"calls": [("search", {"query": "julio", "mode": "literal"})]},
                  {"answer": {"respuesta": "En julio.", "fuentes": []}})
    monkeypatch.setattr("documents.llm.turn", model)
    login(client, world.student)
    found = ask(client)
    assert [m["role"] for m in model.asked[0]["messages"]] == ["system", "user"]
    assert model.asked[-1]["tools"] is None and model.asked[-1]["messages"][-1]["content"] == agent.CLOSING
    assert [e["label"] for e in found if e["type"] == "step" and e["status"] == "done"][:2] == [
        "Mirando el índice", "Buscando el texto «julio»"]
    assert "".join(e["text"] for e in found if e["type"] == "delta") == "En julio."


def test_the_tools_over_the_documents(world, collection, norms, gateway):
    from documents.access import Identity
    from documents.service import Scope

    who = Identity(user=world.student, channel="page")
    tools = agent.Tools(who, Scope(collection), agent.Library.of(who, Scope(collection)))
    text, step = tools.call("outline", "{}")
    assert "- art-2: Artículo 2. Convocatorias" in text and step.summary == "4 secciones"
    text, step = tools.call("search", {"query": "CONVOCATORIA", "mode": "literal"})
    assert text.startswith("3 occurrence(s)") and step.summary == "3 apariciones: Artículo 2. Convocatorias"
    text, _ = tools.call("read", {"id": "art. 3"})
    assert "cinco días hábiles" in text
    text, step = tools.call("read", {"id": "art-9"})
    assert text.startswith("ERROR: nothing matches") and step.error
    assert tools.call("read", {"id": "art-1", "page": 2})[0].startswith("ERROR: unknown argument")


def test_a_literal_search_reads_each_document_once(world, collection, norms, gateway, monkeypatch):
    """The text of every section comes from one reading of its document, not one per section: with the slides of a
    subject (a thousand headings) a literal search took half a minute."""
    from documents import textproc
    from documents.access import Identity
    from documents.service import Scope

    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    tools = agent.Tools(who, Scope(collection), library)
    readings = []
    real = textproc.headings
    monkeypatch.setattr(textproc, "headings", lambda md: readings.append(1) or real(md))
    for word in ("convocatoria", "revisión", "julio"):
        assert not tools.call("search", {"query": word, "mode": "literal"})[1].error
    assert len(readings) <= len(library.documents)
    assert "cinco días hábiles" in tools.call("read", {"id": "art. 3"})[0]


def test_a_start_with_one_word_changed_is_completed_only_in_its_section(world, collection, norms, gateway):
    from documents.access import Identity
    from documents.service import Scope

    who = Identity(user=world.student, channel="page")
    library = agent.Library.of(who, Scope(collection))
    near = {"apartado": "art-3", "inicio": "El estudiante podrá solicitar la revisión de su calificación"}
    found = agent.cite(library, near)
    assert found.approximate and found.quote.startswith("El estudiante podrá pedir la revisión")
    assert agent.cite(library, dict(near, apartado="art-1")) is None
    moved = agent.cite(library, {"apartado": "art-1", "inicio": "La convocatoria extraordinaria se celebra"})
    assert moved.moved and moved.section.anchor == "art-2"


def test_the_text_of_the_answer_is_decoded_as_it_comes():
    shown = agent.AnswerText()
    pieces = ['{"respu', 'esta": "Dos \\', '"convocatorias\\', '" y \\u00e1', 'mbito\\nfin", "fuentes": []}']
    assert "".join(shown.feed(p) for p in pieces) == 'Dos "convocatorias" y ámbito\nfin'
    assert shown.streamed and agent.parse_answer("".join(pieces)) == ('Dos "convocatorias" y ámbito\nfin', [])
    other = agent.AnswerText()
    assert other.feed("No es JSON") == "" and not other.streamed
