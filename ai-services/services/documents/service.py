"""The documents service (docs/design/documents.md): search, outline, summary and ask, always with
the scope (one document, several, the collection or several) and the identity of whoever asks.

- search: hybrid search with reranker and threshold (search.py), as fragments with their links;
- outline: the index of the documents in the scope;
- summary: a whole document or section that fits in the context (section 7.2);
- ask: the chat of the page of an assistant, streamed. With documents, the complete RAG, with
  numbered sources that link to the exact point of the document; without them, the assistant is
  its instructions. It can search in several experts of the project at once (Scope.collections),
  led by the one where it is asked. The answer is paid by the project of the assistant: inside the limits of who
  asks, if they use it as a member; from its part for the public use, if not.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass

from django.conf import settings

from . import governance, llm, textproc
from .access import Identity, is_member, readable_documents
from .models import Collection, Document, QuestionLog
from .search import Hit, Result, search, whole
from .texts import constants, t

log = logging.getLogger("documents.service")

NOT_FOUND = "No consta en los documentos."
NOT_FOUND_NORMS = "No consta en la normativa consultada."
OFFICIAL_NOTE = "Esta respuesta es orientativa; prevalece el texto oficial de la norma."
SUMMARY_REQUEST = re.compile(r"^\s*(res[uú]m(e|eme|ir|en)|haz(me)? un resumen|dame un resumen)\b", re.I)


# Links

def chunk_url(chunk, absolute: bool = False) -> str:
    doc = chunk.document
    query = f"?hl={chunk.pk}" + (f"&p={chunk.page}" if chunk.page and not chunk.anchor else "")
    url = f"{doc.get_absolute_url()}{query}" + (f"#{chunk.anchor}" if chunk.anchor else "")
    return getattr(settings, "PUBLIC_URL", "") + url if absolute else url


def source(n: int, hit: Hit, absolute: bool = False) -> dict:
    c = hit.chunk
    section = c.heading_path.split(" > ")[-1] if c.heading_path else ""
    return {"n": n, "document": c.document.title, "section": section, "path": c.heading_path, "page": c.page,
            "url": chunk_url(c, absolute), "chunk": c.pk, "document_id": c.document_id, "text": c.text,
            "score": round(hit.score, 4),
            "related": hit.related, "collection": c.document.collection.slug, "boxes": c.boxes}


def sources(result: Result, absolute: bool = False) -> list[dict]:
    return [source(i, h, absolute) for i, h in enumerate(result.hits, start=1)]


__getattr__ = constants(t, {
    "NO_DOCUMENTS": "This expert has no published documents yet, so it cannot answer. When you publish one, it will answer with them.",
    "NO_SOURCES": "This notebook has no sources yet. Add one to be able to ask.",
    "CUT": "The answer was cut because of its length. Ask about the part that is missing to have it completed.",
    "UNRANKED": "The reranker of the search is not available now: the fragments come in a less precise order and the answer may be worse.",
})
NOT_FOUND_SOURCES = "No consta en tus fuentes."


def is_notebook(collection: Collection) -> bool:
    return collection.kind == Collection.Kind.NOTEBOOK


# Instructions (section 7.3)

def contact(collection: Collection) -> str:
    """Whom to ask, as the model is told (said_contact, as a person is)."""
    return collection.contact or "quien mantiene este experto"


def said_contact(collection: Collection) -> str:
    return collection.contact or t("whoever maintains this expert")


def own_instructions(collection: Collection) -> str:
    """What the author of the assistant asks of it, after the rules of its template. In a notebook, only with the
    custom goal (docs/design/notebooks.md, 4)."""
    text = collection.instructions.strip()
    if is_notebook(collection):
        return (f"\n\nInstrucciones de la persona de este cuaderno:\n{text}"
                if text and collection.chat_goal == Collection.ChatGoal.CUSTOM else "")
    return f"\n\nInstrucciones de quien ha creado este experto:\n{text}" if text else ""


def instructions(collection: Collection) -> str:
    """The template of the assistant and, after it, its own instructions. The service has already
    searched: the model gets the passages, numbered."""
    return _template(collection) + own_instructions(collection)


GOALS = {
    Collection.ChatGoal.LEARNING: "- Actúa como una guía de aprendizaje: no des solo la respuesta, ayuda a entenderla "
                                  "paso a paso con lo que dicen las fuentes y sus ejemplos, y termina con una pregunta "
                                  "breve que compruebe si se ha entendido.",
}
LENGTHS = {
    Collection.AnswerLength.LONGER: "- Da respuestas completas y detalladas, con todo lo que digan las fuentes sobre "
                                    "lo que se pregunta.",
    Collection.AnswerLength.SHORTER: "- Da respuestas breves: unas pocas frases, con lo esencial.",
}


def notebook_template(collection: Collection) -> str:
    """The rules of the chat of a notebook (docs/design/notebooks.md, 4): its sources, cited; its goal and the length
    of its answers, as «Set up the chat» of Gemini Notebook."""
    lines = [f"Eres el asistente del cuaderno «{collection.name}»: respondes usando solo las fuentes que ha añadido "
             "la persona del cuaderno, de las que recibes los fragmentos numerados.",
             "",
             "- Responde solo con lo que digan las fuentes y cita cada afirmación con el número del fragmento entre "
             "corchetes, como [1] o [2, 3]."]
    if collection.allow_general_knowledge:
        lines.append("- Si las fuentes no bastan, puedes completar con conocimiento general, pero sepáralo "
                     "claramente con «Fuera de tus fuentes:» y sin citas.")
    else:
        lines.append(f"- Si las fuentes no contienen la respuesta, dilo claramente («{NOT_FOUND_SOURCES[:-1]}»). "
                     "No completes con conocimiento general.")
    if not collection.allow_exercises:
        lines.append("- No resuelvas ejercicios evaluables ni prácticas entregables: explica los conceptos "
                     "necesarios y remite a las fuentes.")
    for extra in (GOALS.get(collection.chat_goal), LENGTHS.get(collection.answer_length)):
        if extra:
            lines.append(extra)
    lines.append("- Usa Markdown cuando ayude: listas, tablas, negritas. Responde en el idioma de la pregunta.")
    return "\n".join(lines)


def _template(collection: Collection) -> str:
    if is_notebook(collection):
        return notebook_template(collection)
    name, who = collection.name, contact(collection)
    if collection.template == Collection.Template.NORMS:
        return "\n".join([
            f"Eres «{name}», un experto que responde preguntas usando solo las normas vigentes de la colección, "
            "de las que recibes los fragmentos relevantes numerados.",
            "",
            "- Responde solo con lo que digan las normas. Cita la norma y el artículo de cada afirmación con el "
            "número del fragmento entre corchetes, como [1] y, cuando sea breve, reproduce literalmente el texto "
            "del artículo.",
            "- Si la respuesta depende de circunstancias que no conoces, dilo e indica qué artículos aplican en "
            "cada caso. No decidas por la persona.",
            f"- Si las normas no contienen la respuesta, dilo claramente («{NOT_FOUND_NORMS}») y remite a {who}. "
            "No completes con conocimiento general ni con normativa de otras instituciones.",
            f"- Termina siempre con: «{OFFICIAL_NOTE}»",
            "- Responde en el idioma de la pregunta."])
    lines = [f"Eres «{name}», un experto que responde usando solo los documentos de la colección, de los que "
             "recibes los fragmentos relevantes numerados.",
             "",
             "- Responde solo con lo que digan los documentos y cita el documento y la sección de cada "
             "afirmación con el número del fragmento entre corchetes, como [1]."]
    if collection.allow_general_knowledge:
        lines.append("- Si los documentos no bastan, puedes completar con conocimiento general, pero sepáralo "
                     "claramente con «Fuera de los documentos:» y sin citas.")
    else:
        lines.append(f"- Si los documentos no contienen la respuesta, dilo claramente («{NOT_FOUND[:-1]}») y "
                     f"sugiere preguntar a {who}. No completes con conocimiento general.")
    if not collection.allow_exercises:
        lines.append("- No resuelvas ejercicios evaluables ni prácticas entregables: explica los conceptos "
                     "necesarios y remite a los documentos.")
    lines.append("- Responde en el idioma de la pregunta.")
    return "\n".join(lines)


def agent_rules(collection: Collection) -> str:
    """The rules of an expert for its agent (agent.py; docs/design/documents.md, 5.4): those of its template that do
    not depend on receiving the fragments, and its own instructions."""
    who = contact(collection)
    lines = [f"- Eres «{collection.name}», un experto que responde usando solo "
             + ("las normas vigentes de la colección." if collection.template == Collection.Template.NORMS
                else "los documentos de la colección.")]
    if collection.template == Collection.Template.NORMS:
        lines += ["- Si la respuesta depende de circunstancias que no conoces, dilo e indica qué artículos aplican en "
                  "cada caso. No decidas por la persona.",
                  f"- Si las normas no contienen la respuesta, dilo claramente («{NOT_FOUND_NORMS}») y remite a {who}. "
                  "No completes con conocimiento general ni con normativa de otras instituciones.",
                  f"- Termina siempre la respuesta con: «{OFFICIAL_NOTE}»"]
    elif collection.allow_general_knowledge:
        lines.append("- Si los documentos no bastan, puedes completar con conocimiento general, pero sepáralo "
                     "claramente con «Fuera de los documentos:» y sin citas.")
    else:
        lines.append(f"- Si los documentos no contienen la respuesta, dilo claramente («{NOT_FOUND[:-1]}») y "
                     f"sugiere preguntar a {who}. No completes con conocimiento general.")
    if not collection.allow_exercises:
        lines.append("- No resuelvas ejercicios evaluables ni prácticas entregables: explica los conceptos "
                     "necesarios y remite a los documentos.")
    return "\n".join(lines) + own_instructions(collection)


def alone(collection: Collection) -> str:
    """The rules of an expert without documents: its instructions are all that it has."""
    return "\n".join([
        f"Eres «{collection.name}», un experto que ayuda siguiendo las instrucciones de quien lo ha creado.",
        "",
        "- No tienes ningún documento que consultar: no cites fuentes ni digas que algo consta en un documento.",
        "- Haz solo lo que piden tus instrucciones. Si te preguntan otra cosa, di qué puedes hacer.",
        f"- No inventes datos. Si te falta alguno, pídelo; y si no es cosa tuya, sugiere preguntar a {contact(collection)}.",
        "- Responde en el idioma de la pregunta."]) + own_instructions(collection)


# Who pays

def payer(identity: Identity, collection: Collection) -> llm.Payer:
    """The project of the assistant pays. Who uses it as a member, from their part of its quota:
    the gateway takes the question as theirs in that project. Anyone else, with or without an
    account, from the part of the quota that the project has for the public use
    (projects/quota.py)."""
    from .governance import current

    ctx = getattr(identity.user, "ctx", None) or current.get()
    if is_member(identity, collection):
        return llm.payer_of(ctx, collection.project_id, governance.subject(identity.user))
    # Who pays the public use: the project, from the part of its quota for it (the context of a visitor).
    return llm.payer_of(ctx, collection.project_id, public=True)


def log_question(collection, identity: Identity, operation: str, outcome: str, model: str = "",
                 usage: dict | None = None, citations: int | None = None) -> None:
    usage = usage or {}
    QuestionLog.objects.create(collection=collection, collection_slug=collection.slug if collection else "",
                               channel=identity.channel, anonymous=identity.anonymous and not identity.integration,
                               operation=operation,
                               outcome=outcome, model=model, input_tokens=int(usage.get("prompt_tokens", 0) or 0),
                               output_tokens=int(usage.get("completion_tokens", 0) or 0), citations=citations)


_CITED = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def cited_count(text: str) -> int:
    """How many fragments an answer cites: [1], [2, 3] (the same rule as the app, chat/useChat.ts)."""
    return len({n for match in _CITED.finditer(text) for n in re.split(r"\s*,\s*", match.group(1))})


# The question, before asking (the pages and the API)

def question_error(question: str, history: list) -> str:
    """What is wrong with a question, for the person, or ""."""
    if not question:
        return t("Write a question.")
    if len(question) > settings.DOCUMENTS_MAX_QUESTION:
        return t("The question is too long ({0} characters at most).", settings.DOCUMENTS_MAX_QUESTION)
    if len([m for m in history if isinstance(m, dict) and m.get("role") == "user"]) >= settings.DOCUMENTS_MAX_TURNS:
        return t("The conversation is already very long: start a new one or continue it in the chat.")
    return ""


def clean_history(history) -> list[dict]:
    """The turns sent by the client (the conversation is not kept in the server), each one cut."""
    if not isinstance(history, list):
        return []
    return [{"role": m.get("role"), "content": str(m.get("content", ""))[:4000]} for m in history if isinstance(m, dict)]


# Summary (section 7.2)

class TooLong(Exception):
    def __init__(self, document: Document, sections: list[dict]):
        super().__init__("too long")
        self.document, self.sections = document, sections

    @property
    def message(self) -> str:
        names = "; ".join(s["title"] for s in self.sections[:20])
        return t("«{0}» is too long to summarise whole at once. I can summarise its sections separately: {1}.",
                 self.document.title, names)


def unit_text(identity: Identity, document_id: int, anchor: str = "") -> tuple[Document, str, str]:
    """Text of a document or of one of its sections, if the identity can read it."""
    doc = readable_documents(identity).select_related("current_version", "collection").filter(pk=document_id).first()
    if doc is None:
        raise Document.DoesNotExist
    md = doc.current_version.text
    title = doc.title
    if anchor:
        found = textproc.section_text(md, anchor)
        if found is None:
            raise Document.DoesNotExist
        title, md = f"{doc.title} > {found[0]}", found[1]
    text = textproc.plain(md)
    if len(text) > settings.DOCUMENTS_SUMMARY_MAX_CHARACTERS:
        raise TooLong(doc, textproc.outline(doc.current_version.text, 3))
    return doc, title, text


def summary_messages(doc: Document, title: str, text: str) -> list[dict]:
    note = f"\n- Termina con: «{OFFICIAL_NOTE}»" if doc.is_norm else ""
    return [{"role": "system", "content":
             f"Resume el texto de «{title}» para quien lo estudia o lo consulta: las ideas principales, en el "
             "orden del texto, con los títulos de sus secciones. No añadas nada que no esté en el texto. "
             f"Responde en español salvo que te pidan otro idioma.{note}"},
            {"role": "user", "content": text}]


# Ask (the chat of the pages)

@dataclass
class Scope:
    collection: Collection
    documents: list[int] | None = None       # None: the whole collection (or all of `collections`)
    # The questions to several experts of the project at once: those where it searches. `collection`
    # leads: its instructions, its model and who pays (the project, the same for all of them).
    collections: list[Collection] | None = None

    @property
    def experts(self) -> list[Collection]:
        return self.collections or [self.collection]

    def label(self) -> str:
        return t("the collection") if not self.documents else (
            t("this document") if len(self.documents) == 1 else t("{0} documents", len(self.documents)))


def rewrite(payer_: llm.Payer, model: str, history: list[dict], question: str) -> str:
    """With history, the question becomes a search query that stands alone ("¿y en el tema 5?")."""
    if not history:
        return question
    previous = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in history[-4:])
    try:
        text, _ = llm.complete(payer_, model, [
            {"role": "system", "content": "Reescribe la última pregunta como una consulta de búsqueda breve y "
             "autónoma, en el idioma de la pregunta, usando la conversación para completar lo que falte. "
             "Responde solo con la consulta."},
            {"role": "user", "content": f"Conversación:\n{previous}\n\nÚltima pregunta: {question}"}], max_tokens=60)
        text = text.strip().strip('"').split("\n")[0]
        return text if 3 <= len(text) <= 300 else question
    except llm.GatewayError:
        raise
    except Exception:  # noqa: BLE001 - the original question still works
        log.exception("a question was not rewritten: asked as it is")
        return question


def several_note(scope: Scope) -> str:
    """What the model is told when the question goes to several experts of the project at once."""
    if len(scope.experts) < 2:
        return ""
    names = ", ".join(f"«{c.name}»" for c in scope.experts)
    return (f"\n\nEsta pregunta se hace a la vez a varios expertos del proyecto: {names}. Cada fragmento lleva el "
            "nombre de su experto. Responde con los fragmentos de todos ellos y cítalos igual.")


def fragments_message(result: Result, collection: Collection) -> str:
    blocks = []
    # Fragments of several experts (the questions to all of them): each one says whose it is.
    several = len({h.chunk.document.collection_id for h in result.hits}) > 1
    for s in sources(result):
        hit = result.hits[s["n"] - 1]
        expert = f"«{hit.chunk.document.collection.name}»" if several else ""
        where = " · ".join(x for x in [expert, s["document"], s["path"].split(" > ", 1)[-1] if s["path"] else "",
                                       f"página {s['page']}" if s["page"] else ""] if x)
        text = s["text"]
        if not result.whole and len(text) < settings.DOCUMENTS_SMALL_CHUNK and hit.chunk.anchor:
            # Small-to-big: a short fragment comes with its whole section.
            section = textproc.section_text(hit.chunk.version.text, hit.chunk.anchor)
            if section:
                text = textproc.plain(section[1])[:3000]
        label = "relacionado (remisión)" if s["related"] else ""
        blocks.append(f"[{s['n']}] {where}{' · ' + label if label else ''}\n{text}")
    head = "Fragmentos de las fuentes" if is_notebook(collection) else "Fragmentos de los documentos"
    return f"{head}:\n\n" + "\n\n---\n\n".join(blocks)


def ask(identity: Identity, scope: Scope, question: str, history: list[dict] | None = None) -> Iterator[dict]:
    """Events of an answer: sources, delta (text), notice, error and done."""
    collection = scope.collection
    history = [m for m in (history or []) if m.get("role") in ("user", "assistant") and m.get("content")]
    history = history[-2 * settings.DOCUMENTS_MAX_TURNS:]
    model = collection.model if collection.model in settings.DOCUMENTS_MODELS else settings.DOCUMENTS_DEFAULT_MODEL
    who = payer(identity, collection)
    if not collection.chat_open():
        log_question(collection, identity, "ask", QuestionLog.Outcome.CLOSED)
        yield {"type": "error", "message": t("The chat of this expert is closed now. You can go on reading and searching "
                                             "the documents."), "status": 403, "code": "chat_closed"}
        return
    try:
        if scope.documents and len(scope.documents) == 1 and SUMMARY_REQUEST.match(question):
            yield from _summary_events(identity, scope.documents[0], who, model, collection)
            return
        if not collection.has_documents:
            if collection.answers:
                system = [{"role": "system", "content": alone(collection)}]
                yield from _answer_events(identity, collection, who, model, [*system, *history, {"role": "user", "content": question}])
                return
            # Without any, nothing (only who manages it gets here).
            yield {"type": "error", "message": __getattr__("NO_SOURCES" if is_notebook(collection) else "NO_DOCUMENTS"), "status": 409,
                   "code": "no_documents"}
            return
        # A notebook whose marked sources fit in the context: all of them, whole (docs/design/notebooks.md, 6).
        result = (whole(identity, collections=scope.experts, documents=scope.documents,
                        limit=settings.DOCUMENTS_NOTEBOOKS_CONTEXT_MAX_CHARACTERS) if is_notebook(collection) else None)
        query = question
        if result is None and settings.DOCUMENTS_ANSWER_STRATEGY == "agent":
            # The agent searches, reads and cites with tools (agent.py; docs/design/documents.md, 5.4).
            from . import agent

            query = rewrite(who, model, history, question)
            yield from agent.answer(identity, scope, question, history, who, model,
                                    agent_rules(collection) + several_note(scope), query)
            return
        if result is None:
            query = rewrite(who, model, history, question)
            result = search(identity, query, collections=scope.experts, documents=scope.documents)
        yield {"type": "sources", "sources": sources(result), "query": query, "reranked": result.reranked}
        if result.unranked:
            yield {"type": "notice", "message": __getattr__("UNRANKED")}
        if not result.main or not result.confident:
            text = (t("It is not in your sources.") if is_notebook(collection) else
                    t("It is not in the rules consulted.") if collection.template == Collection.Template.NORMS else
                    t("It is not in the documents."))
            advice = t("Try other words.") if is_notebook(collection) else t("Try other words or ask {0}.", said_contact(collection))
            yield {"type": "delta", "text": f"{text} {advice}"
                                            + (t(" Below are the most similar fragments that I have found.")
                                               if result.hits else "")}
            log_question(collection, identity, "ask", QuestionLog.Outcome.NOT_FOUND)
            yield {"type": "done", "found": False}
            return
        messages = [{"role": "system", "content": instructions(collection) + several_note(scope)},
                    {"role": "system", "content": fragments_message(result, collection)},
                    *history, {"role": "user", "content": question}]
        # The chat of a notebook with its sources whole, without reasoning only if the catalog of compute says so for its
        # model (docs/design/notebooks.md, 8.4). The experts always reason.
        params = llm.without_reasoning(llm.NOTEBOOK_CHAT, model) if result.whole and is_notebook(collection) else {}
        yield from _answer_events(identity, collection, who, model, messages, params)
    except llm.GatewayError as e:
        # A quota that ran out (422 budget_exceeded: the portal says which one and when it renews) is not the
        # same as too many requests at a time (429, the limit per minute of the door, or 503, a saturated model).
        exhausted = e.status == 422
        busy = e.status in (429, 503)
        log_question(collection, identity, "ask",
                     QuestionLog.Outcome.LIMIT if exhausted or busy else QuestionLog.Outcome.ERROR)
        # The code, for the API (docs/design/documents.md, 11.4).
        if e.code == "model_stopped":
            code, message = "model_stopped", t("No GPU has the model that answers now. Try again later; meanwhile, you can go on reading and "
                                               "searching the documents.")
        elif busy:
            code, message = "busy", t("There are many questions at once now. Try again in a minute; meanwhile, you can go "
                                      "on reading and searching the documents.")
        elif who.public and exhausted:
            code, message = "quota_exhausted", t("This expert has used up for this week the questions of those who are not "
                                                 "members of its project. You can go on reading and searching the "
                                                 "documents.")
        elif exhausted:
            code, message = "quota_exhausted", (e.message + t(" Meanwhile, you can go on reading and searching the "
                                                              "documents."))
        elif e.status in (400, 403) and e.message.startswith(("El proyecto «", "The project «")):
            code, message = "not_offered", e.message       # the project does not offer the service or the model
        else:
            code, message = "unavailable", t("The answer could not be generated now. Try again in a few minutes.")
            log.warning("answer failed: %s %s", e.status, e.message)
        yield {"type": "error", "message": message, "status": e.status, "code": code,
               **({"retry_after": e.retry_after} if exhausted and e.retry_after else {})}


def _answer_events(identity: Identity, collection: Collection, who: llm.Payer, model: str,
                   messages: list[dict], params: dict | None = None) -> Iterator[dict]:
    usage, text = {}, []
    for event in llm.stream(who, model, messages, settings.DOCUMENTS_ANSWER_MAX_TOKENS, **(params or {})):
        if "delta" in event:
            text.append(event["delta"])
            yield {"type": "delta", "text": event["delta"]}
        else:
            usage = event["usage"]
    if usage.get("completion_tokens", 0) >= settings.DOCUMENTS_ANSWER_MAX_TOKENS:
        log.warning("documents: an answer reached its limit of %s tokens", settings.DOCUMENTS_ANSWER_MAX_TOKENS)
        yield {"type": "notice", "message": __getattr__("CUT")}
    log_question(collection, identity, "ask", QuestionLog.Outcome.ANSWERED, model, usage, cited_count("".join(text)))
    yield {"type": "done", "found": True, "usage": {"input_tokens": usage.get("prompt_tokens", 0),
                                                    "output_tokens": usage.get("completion_tokens", 0)}}


def _summary_events(identity: Identity, document_id: int, who: llm.Payer, model: str,
                    collection: Collection) -> Iterator[dict]:
    try:
        doc, title, text = unit_text(identity, document_id)
    except TooLong as e:
        yield {"type": "delta", "text": e.message}
        yield {"type": "done", "found": True}
        return
    yield {"type": "sources", "sources": [{"n": 1, "document": doc.title, "section": "", "path": "", "page": None,
                                            "url": doc.get_absolute_url(), "chunk": None, "document_id": doc.pk,
                                            "text": "",
                                            "score": 0, "related": False, "collection": collection.slug,
                                            "boxes": []}],
           "query": "", "reranked": False}
    usage = {}
    for event in llm.stream(who, model, summary_messages(doc, title, text), settings.DOCUMENTS_ANSWER_MAX_TOKENS):
        if "delta" in event:
            yield {"type": "delta", "text": event["delta"]}
        else:
            usage = event["usage"]
    log_question(collection, identity, "summary", QuestionLog.Outcome.ANSWERED, model, usage)
    yield {"type": "done", "found": True}

