"""The agent of the experts (docs/design/documents.md, 5.4): instead of one search and one answer, the model searches,
reads and cites with three tools over the documents of the scope, and the service checks every citation.

What was measured in the study «Agentes para consultar documentos» (10/12/2026, an expert on a regulation, 80
questions): 94 % of right answers with Qwen4, against 44 % of the search of one step (5.1); and, with the two changes
that cut the time (the service searches the question before the first turn, and the model cites by reference, with
the first words of the sentence, and the service completes the sentence), 97–98 %, in half the time. That is what this
module does:

- the tools: `search` (semantic, the search of 5.1, with its threshold; or literal, every match of a text or of a
  regular expression), `outline` (the headings of a document, with their ids) and `read` (the whole text of a
  section, by its id);
- the search before the first turn, given to the model as a call to `search` it had made;
- the final answer, a JSON object {"respuesta", "fuentes"}, whose text goes to the page as it comes, and whose
  sources ({"apartado", "inicio"}: the section and the first words of the sentence) the service completes and checks
  against the text of the document (`cite`): a sentence that is not there is not shown;
- the events of each step (what the model thinks, what it searches and what it reads), so that the page shows the
  work while it lasts.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import unicodedata
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field

from django.conf import settings

from . import llm, textproc
from .models import Chunk, Collection, Document, QuestionLog
from .search import Hit, scope_versions, search
from .texts import constants, later, t

log = logging.getLogger("documents.agent")

LITERAL_LIMIT = 30          # matches of a literal search shown to the model
READ_LIMIT = 20000          # characters of a section that `read` gives at most
READ_SMALL = 2000           # a section shorter than this is read with the sections around it…
READ_AROUND = 4000          # …the previous and the next ones, until the whole reaches this
SENTENCE_MAX = 400          # characters of a completed citation at most
SIMILAR = 0.85              # a start of a sentence with one word changed is still that sentence (cite)
PAGE_LINE = re.compile(r"^@@PAGE (\d+)@@$")
SENTENCE_END = re.compile(r"[.;:](?=\s|$)")
WORD = re.compile(r"\w+")


# The prompt (the measured one, «juntas-neutro» with citations by reference; in English, with the answer in Spanish)

TASK = """You answer questions about the documents of an expert, written in Spanish.

Rules:
- Answer ONLY from the text of the documents. If they do not say it, say so clearly and explain briefly what they do say, if anything relevant.
- If the question assumes something the documents contradict, say so.
- Do not remark on what the documents do not contain or do not show unless the question needs it: such a remark is often wrong (the passage you did not read has it).
- When you name a document, use its title exactly as the list of documents gives it; do not guess its number or part.
- Answer in the language of the question (usually Spanish), even though these instructions are in English.
- Support every statement with sources. Each source gives the id of the section (as the tools show it, for example "art-23") and the FIRST 6 TO 10 WORDS of the sentence that supports it, copied character by character from the text you were given. Do not copy the whole sentence: the system completes it from the document. In the answer, cite each source by its number, in square brackets: [1], [2], and give that same number as "n" in the source. Only those numbers: never a section or a document inside the brackets ([3, art-9] is wrong; write [3]).

You have tools to consult the documents. Use them as many times as you need, then give the final JSON answer. Do not answer from memory.

When you are done, reply with ONLY this JSON object, without code fences:
{"respuesta": "... [1] ...", "fuentes": [{"n": 1, "apartado": "art-23", "inicio": "first words of the sentence"}]}
With several documents, add "documento" with the id of the document (d12) to each source. Use "fuentes": [] if there is nothing to cite."""

# The checks before the final answer (DOCUMENTS_AGENT_CHECKS): fewer omissions of exceptions and remissions and fewer
# «no consta» of what is in the documents, at the cost of more steps (measured: estudios, «Agentes para consultar
# documentos», 6.8, and the experts of the example documents).
CHECKS = """Before the final answer, check it against the passages you read:
- Give the whole rule that answers the question: its conditions, its exceptions ("salvo", "excepto", "en su defecto") and what happens when the first option fails (for example, who decides if there is no agreement). If a paragraph refers to another article or document, give what that one says for this case.
- Separate what the document says expressly from what you deduce from it. Do not say the document regulates something it only mentions in passing.
- If the question asks for a number or a calculation, apply the rule to the case and check what each part of the rule refers to.
- Before saying that the documents do not say something, look for it in another way: a literal search of its key word, and the outline of the document where it would be."""

LOW_CONFIDENCE = ("Low confidence for {query!r}: the best passages found, which may not answer it. Check that they "
                  "do before using them, and search in other words if they do not.")
CLOSING = "You have reached the limit of tool calls. Give the final JSON answer now with what you have read."
EMPTY = ("Your last turn ended without an answer (you used all its tokens thinking). Give the final JSON answer now, "
         "briefly, with what you have read.")
NOT_JSON = ("Your answer is not the JSON that the instructions ask for. Give it again as the JSON "
            '{"respuesta": ..., "fuentes": [...]}, with the same text and a source for each [n] that it cites.')
__getattr__ = constants(t, {
    "NO_ANSWER": "The model did not write an answer. Try asking in another way, or something more specific.",
})
# The last thing that the model reads: without the [n] here, a model of today wrote almost no answer with them.
REMINDER = ('Answer only with the JSON {"respuesta": "... [1] ... [2]", "fuentes": [{"n": 1, ...}, {"n": 2, ...}]} described in '
            'the instructions. Inside "respuesta", write after each statement the [n] of its source.')

TOOLS = [
    {"type": "function", "function": {
        "name": "search",
        "description": ("Search the documents. mode=semantic (default): finds the k passages most related in meaning "
                        "to the query (hybrid semantic and keyword search with reranking); use it when you do not know "
                        "the exact wording. mode=literal: returns EVERY occurrence of an exact text or a regular "
                        "expression, in reading order, ignoring case and accents; use it to find all mentions of a "
                        "term or to list all cases. Write the query in Spanish, with the words the document would "
                        "use."),
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string",
                      "description": "What to look for, in Spanish. In literal mode, an exact text or a Python "
                                     "regular expression."},
            "mode": {"type": "string", "enum": ["semantic", "literal"],
                     "description": "semantic (by meaning, top k) or literal (every exact match)."},
            "k": {"type": "integer", "description": "Number of passages in semantic mode (default 6, max 20)."},
            "document": {"type": "string", "description": "Id of the document (d12). Omit it to search all of them."}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "outline",
        "description": ("Show the structure of a document: its headings (titles, chapters, articles, provisions), "
                        "each with its id and page. Without document and with several documents, the list of "
                        "documents. With node, only that branch."),
        "parameters": {"type": "object", "properties": {
            "document": {"type": "string", "description": "Id of the document (d12). Omit it if there is only one."},
            "node": {"type": "string", "description": "Optional id of a heading (for example 'art-23') to expand."}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "read",
        "description": ("Read the full text of a section of a document, with its subsections. id is the id of the "
                        "section, as search and outline show it ('art-23', 'tema-5'); an article can also be given "
                        "as 'art. 23' or 'artículo 23'. Read the whole section before citing it."),
        "parameters": {"type": "object", "properties": {
            "id": {"type": "string", "description": "What to read: 'art-23', 'art. 23', 'tema-5'…"},
            "document": {"type": "string", "description": "Id of the document (d12). Omit it if there is only one."}},
            "required": ["id"]}}},
]


def system_prompt(collection: Collection, rules: str, several: list[Document]) -> str:
    """The task (measured), the rules of the expert (those of its template and its own instructions, in Spanish) and,
    with several documents, which ones."""
    task = TASK + ("\n\n" + CHECKS if settings.DOCUMENTS_AGENT_CHECKS else "")
    parts = [task, "Rules of this expert (in Spanish):\n" + rules]
    if len(several) > 1:
        parts.append("Documents:\n" + "\n".join(f"- {doc_id(d)}: {d.title}" for d in several))
    return "\n\n".join(parts)


def doc_id(document: Document) -> str:
    """How the model names a document: «d12», not «12», which it mixed up with the numbers of its citations ([2] for
    the second document instead of the second source)."""
    return f"d{document.pk}"


# The text of the documents, as the tools see it

def fold(text: str) -> str:
    """Lower case and without accents, character by character (the same length), to find without them."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in text.lower())


def flat(text: str) -> str:
    """The text of a section as it is quoted: without Markdown marks of emphasis and with its spaces joined."""
    return re.sub(r"\s+", " ", textproc.plain(text).replace("**", "").replace("__", "")).strip()


@dataclass
class Section:
    document: Document
    anchor: str
    title: str
    level: int
    page: int | None = None

    @property
    def label(self) -> str:
        return self.title if len(self.title) <= 60 else self.title[:57] + "…"


@dataclass
class Library:
    """The documents of the scope that the person can read, with their sections (the headings of their text)."""

    documents: list[Document]
    sections: dict[int, list[Section]] = field(default_factory=dict)
    texts: dict[int, dict[str, tuple[str, str]]] = field(default_factory=dict, repr=False)   # read once, when needed
    lines: dict[int, tuple[list[str], dict[str, int]]] = field(default_factory=dict, repr=False)  # for page_of
    paged: dict[int, dict[str, tuple[str, str]]] = field(default_factory=dict, repr=False)  # for read

    @classmethod
    def of(cls, identity, scope) -> "Library":
        versions = scope_versions(identity, collections=scope.experts, documents=scope.documents)
        docs = list(Document.objects.filter(current_version_id__in=versions).select_related("current_version",
                                                                                            "collection")
                    .order_by("position", "title", "pk"))
        found = cls(docs)
        for d in docs:
            pages: dict[str, int] = {}
            for anchor, page in (Chunk.objects.filter(version_id=d.current_version_id).order_by("seq")
                                 .values_list("anchor", "page")):
                if anchor and page and anchor not in pages:
                    pages[anchor] = page
            found.sections[d.pk] = [Section(d, h.anchor, h.title, h.level, pages.get(h.anchor))
                                    for h in textproc.headings(d.current_version.text)]
        return found

    def document(self, ref) -> Document:
        if ref in (None, "") and len(self.documents) == 1:
            return self.documents[0]
        if ref in (None, ""):
            raise ToolError("there are several documents: give the number of one (outline lists them).")
        for d in self.documents:
            if str(ref).strip().lower().lstrip("d") == str(d.pk) or fold(d.title) == fold(str(ref).strip()):
                return d
        raise ToolError(f"unknown document {ref!r}. Documents: {', '.join(doc_id(d) for d in self.documents)}")

    def section(self, document: Document, ref: str) -> Section | None:
        """A section by its id, by «art. 23» or «artículo 23» (and «23.4», its article), or by the start of its
        title."""
        ref = str(ref or "").strip()
        sections = self.sections.get(document.pk, [])
        by_anchor = {s.anchor: s for s in sections}
        if ref in by_anchor:
            return by_anchor[ref]
        m = re.fullmatch(r"(?:art(?:[íi]culo|\.)?\s*)?(\d+)(?:\.\d+|\s*(bis|ter|quater))?", ref, re.I)
        if m:
            anchor = f"art-{m.group(1)}" + (f"-{m.group(2).lower()}" if m.group(2) else "")
            if anchor in by_anchor:
                return by_anchor[anchor]
        wanted = fold(ref)
        return next((s for s in sections if wanted and fold(s.title).startswith(wanted)), None)

    def text(self, section: Section) -> str:
        d = section.document
        if d.pk not in self.texts:
            self.texts[d.pk] = textproc.section_texts(d.current_version.text)
        found = self.texts[d.pk].get(section.anchor)
        return found[1] if found else ""

    def page_of(self, section: Section, quote: str) -> int | None:
        """The page where a sentence of a section is: a section can span several (the slides of one title)."""
        d = section.document
        if d.pk not in self.lines:
            md = d.current_version.text
            self.lines[d.pk] = (textproc.prepare(md).split("\n"), {h.anchor: h.line for h in textproc.headings(md)})
        lines, starts = self.lines[d.pk]
        start = starts.get(section.anchor)
        words = fold(flat(quote)).split()
        key = " ".join(words[:6])
        if start is None or not key:
            return None
        page = None
        for line in lines[:start + 1]:
            if m := PAGE_LINE.match(line):
                page = int(m.group(1))
        for line in lines[start:]:
            if m := PAGE_LINE.match(line):
                page = int(m.group(1))
            elif key in fold(flat(line)):
                return page
        return None

    def paged_text(self, section: Section) -> str:
        """The text of a section with the pages where it goes on, for `read`."""
        d = section.document
        if d.pk not in self.paged:
            self.paged[d.pk] = textproc.section_texts(d.current_version.text, pages=True)
        found = self.paged[d.pk].get(section.anchor)
        return found[1] if found else ""

    def own_text(self, section: Section) -> str:
        """The text of a section without that of its subsections (where a sentence is, the innermost section)."""
        full = self.text(section)
        sections = self.sections.get(section.document.pk, [])
        i = sections.index(section)
        for nxt in sections[i + 1:]:
            if nxt.level <= section.level:
                break
            title = re.search(rf"^#+\s*{re.escape(nxt.title)}\s*$", full, re.M)
            if title:
                return full[:title.start()]
        return full

    def own_paged(self, section: Section) -> str:
        """own_text with the pages, for `read`."""
        full = self.paged_text(section)
        sections = self.sections.get(section.document.pk, [])
        i = sections.index(section)
        if i + 1 < len(sections) and sections[i + 1].level > section.level:
            title = re.search(rf"^#+\s*{re.escape(sections[i + 1].title)}\s*$", full, re.M)
            if title:
                return full[:title.start()].strip()
        return full

    def header(self, section: Section) -> str:
        doc = f"document {doc_id(section.document)} · " if len(self.documents) > 1 else ""
        page = f" · page {section.page}" if section.page else ""
        return f"[{doc}id {section.anchor} · {section.title}{page}]"


class ToolError(Exception):
    pass


# The tools

@dataclass
class Step:
    """What the page shows of a call to a tool: what it does, and what it found."""

    tool: str
    label: str
    summary: str = ""
    error: bool = False


class Tools:
    def __init__(self, identity, scope, library: Library):
        self.identity, self.scope, self.library = identity, scope, library
        self.read: set[tuple[int, str]] = set()        # the sections that the model has seen
        self.unranked = False                           # a search went without the reranker, which did not answer

    def call(self, name: str, arguments: str | dict) -> tuple[str, Step]:
        """The text that the model gets, and the step that the page shows."""
        try:
            args = json.loads(arguments or "{}") if isinstance(arguments, str) else dict(arguments or {})
            if not isinstance(args, dict):
                raise ToolError("arguments must be a JSON object")
            if name == "search":
                return self.search(**_only(args, "query", "mode", "k", "document"))
            if name == "outline":
                return self.outline(**_only(args, "document", "node"))
            if name == "read":
                return self.read_section(**_only(args, "id", "document"))
            raise ToolError(f"unknown tool: {name}")
        except (ToolError, ValueError, TypeError) as e:
            return f"ERROR: {e}", Step(name, t(LABELS.get(name, name)), t("It could not be done"), error=True)

    def search(self, query: str, mode: str = "semantic", k=None, document=None) -> tuple[str, Step]:
        query = str(query or "").strip()
        if not query:
            raise ToolError("empty query")
        docs = [self.library.document(document).pk] if document not in (None, "") else (self.scope.documents or None)
        if str(mode or "semantic").lower() == "literal":
            return self._literal(query, docs)
        k = max(1, min(int(k or settings.DOCUMENTS_TOP_K), 20))
        result = search(self.identity, query, collections=self.scope.experts, documents=docs, top_k=k,
                        threshold=settings.DOCUMENTS_AGENT_RERANK_THRESHOLD)
        self.unranked = self.unranked or result.unranked
        step = Step("search", t("Searching for «{0}»", query))
        if not result.hits:
            step.summary = t("Nothing relevant")
            return f"No relevant passages for {query!r}.", step
        # Under the threshold of the reranker, the passages still go, with a warning: the threshold is for the
        # answer in one step, and here the model reads them and decides (a table of fees, without the words of the
        # question, came first under it, and the agent answered that the fee was not in the documents).
        blocks, seen = ([] if result.confident else [LOW_CONFIDENCE.format(query=query)]), []
        for hit in result.hits:
            section = self._section_of(hit)
            head = self.library.header(section) if section else f"[{hit.chunk.heading_path}]"
            if section:
                self.read.add((section.document.pk, section.anchor))
                if section.label not in seen:
                    seen.append(section.label)
            note = " (referenced by another passage)" if hit.related else ""
            blocks.append(f"{head}{note}\n{textproc.plain(hit.chunk.text)}")
        step.summary = ("" if result.confident else t("Hardly relevant: ")) + _found(len(result.hits), t("passage"), seen, t("passages"))
        return "\n\n---\n\n".join(blocks), step

    def _literal(self, query: str, docs) -> tuple[str, Step]:
        try:
            pattern = re.compile(fold(query))
            regex = True
        except re.error:
            pattern, regex = re.compile(re.escape(fold(query))), False
        lines, total, seen = [], 0, []
        for d in self.library.documents:
            if docs and d.pk not in docs:
                continue
            for section in self.library.sections.get(d.pk, []):
                text = flat(self.library.own_text(section))
                for m in pattern.finditer(fold(text)):
                    total += 1
                    if section.label not in seen:
                        seen.append(section.label)
                    if total <= LITERAL_LIMIT:
                        self.read.add((d.pk, section.anchor))
                        a, b = max(0, m.start() - 120), min(len(text), m.end() + 120)
                        lines.append(f"{self.library.header(section)}\n…{text[a:b]}…")
        step = Step("search", t("Searching for the text «{0}»", query), _found(total, t("occurrence"), seen, t("occurrences")))
        if not total:
            return f"No occurrences of {query!r}.", step
        head = (f"{total} occurrence(s) of {query!r}" + ("" if regex else " (taken as plain text: invalid regex)")
                + (f"; showing the first {LITERAL_LIMIT}. Narrow the pattern." if total > LITERAL_LIMIT else "."))
        return "\n\n".join([head, *lines]), step

    def _section_of(self, hit: Hit) -> Section | None:
        sections = self.library.sections.get(hit.chunk.document_id, [])
        return next((s for s in sections if s.anchor == hit.chunk.anchor), None)

    def outline(self, document=None, node=None) -> tuple[str, Step]:
        if document in (None, "") and len(self.library.documents) > 1 and not node:
            text = "Documents:\n" + "\n".join(f"- {doc_id(d)}: {d.title}" for d in self.library.documents)
            return text, Step("outline", t("Looking at the list of documents"), t("{0} documents", len(self.library.documents)))
        doc = self.library.document(document)
        sections = self.library.sections.get(doc.pk, [])
        label = t("Looking at the contents")
        if node:
            start = self.library.section(doc, node)
            if start is None:
                raise ToolError(f"nothing matches node {node!r}. Use outline without node to see the ids.")
            i = sections.index(start)
            end = next((j for j in range(i + 1, len(sections)) if sections[j].level <= start.level), len(sections))
            sections, label = sections[i:end], t("Looking at the contents of {0}", start.label)
        if not sections:
            return "This document has no headings: use search, or read it by pages.", Step("outline", label,
                                                                                          t("Without headings"))
        base = min(s.level for s in sections)
        lines = [f"{'  ' * (s.level - base)}- {s.anchor}: {s.title}" + (f" (page {s.page})" if s.page else "")
                 for s in sections]
        return "\n".join(lines), Step("outline", label, t("{0} sections", len(sections)))

    def read_section(self, id: str, document=None) -> tuple[str, Step]:  # noqa: A002 - the name the model sees
        doc = self.library.document(document)
        section = self.library.section(doc, id)
        if section is None:
            raise ToolError(f"nothing matches id {id!r}. Use outline to see the ids.")
        text = textproc.plain(self.library.paged_text(section))
        if len(text) > READ_LIMIT:
            raise ToolError(f"{id!r} is too long ({len(text)} characters). Read one of its subsections "
                            "(outline with node shows them).")
        self.read.add((doc.pk, section.anchor))
        text = f"{self.library.header(section)}\n{text}"
        if len(text) < READ_SMALL:
            text = self._around(section, text)
        return text, Step("read", t("Reading {0}", section.label), _pages(section))

    def _around(self, section: Section, text: str) -> str:
        """A short section with the sections before and after it: a heading can split what goes together (a link
        in bold taken for a title leaves a table under a heading that says nothing), and a short section alone
        made the model answer that the document did not say what was in the next one."""
        sections = self.library.sections.get(section.document.pk, [])
        i = sections.index(section)
        end = next((j for j in range(i + 1, len(sections)) if sections[j].level <= section.level), len(sections))
        before, after, size, prev, nxt = [], [], len(text), i - 1, end
        while size < READ_AROUND and (prev >= 0 or nxt < len(sections)):
            for side in ("before", "after"):
                k = prev if side == "before" else nxt
                if size >= READ_AROUND or not 0 <= k < len(sections):
                    continue
                piece = f"{self.library.header(sections[k])}\n{textproc.plain(self.library.own_paged(sections[k]))}"
                if size + len(piece) > READ_LIMIT:
                    prev, nxt = (-1, nxt) if side == "before" else (prev, len(sections))
                    continue
                (before.insert(0, piece) if side == "before" else after.append(piece))
                self.read.add((section.document.pk, sections[k].anchor))
                size += len(piece)
                prev, nxt = (prev - 1, nxt) if side == "before" else (prev, nxt + 1)
        if not before and not after:
            return text
        return "\n\n".join(["(The section is short: the sections around it go with it.)", *before, text, *after])


LABELS = {"search": later("Searching"), "outline": later("Looking at the contents"), "read": later("Reading")}


def _only(args: dict, *names) -> dict:
    extra = set(args) - set(names)
    if extra:
        raise ToolError(f"unknown argument(s): {', '.join(sorted(extra))}")
    return args


def _found(n: int, one: str, where: list[str], plural: str) -> str:
    if not n:
        return t("Nothing")
    what = f"{n} {one if n == 1 else plural}"
    return what + (": " + ", ".join(where[:3]) + ("…" if len(where) > 3 else "") if where else "")


def _pages(section: Section) -> str:
    return t("page {0}", section.page) if section.page else ""


# The citations: the service completes the sentence that the model starts, and checks it

@dataclass
class Citation:
    section: Section
    quote: str
    chunk: Chunk | None
    moved: bool = False        # the sentence is in another section than the one the model said
    approximate: bool = False  # its start had a word changed


def cite(library: Library, source: dict) -> Citation | None:
    """A source of the model ({"apartado", "inicio"} and, with several documents, "documento") as a sentence of the
    document: first in the section it says, then with one word changed in that section (only there, so that an
    invented quote does not become one of another place), then in any section. None if it is nowhere."""
    if not isinstance(source, dict):
        return None
    start = str(source.get("inicio") or source.get("cita") or "").strip()
    if not start:
        return None
    try:
        docs = ([library.document(source.get("documento"))] if source.get("documento") not in (None, "")
                else library.documents)
    except ToolError:
        docs = library.documents
    said = next((s for d in docs if (s := library.section(d, str(source.get("apartado") or ""))) is not None), None)
    if said is not None:
        quote = _sentence(flat(library.text(said)), start)
        if quote:
            return Citation(said, quote, _chunk(said, quote))
        real = _similar(flat(library.text(said)), start)
        if real and (quote := _sentence(flat(library.text(said)), real)):
            return Citation(said, quote, _chunk(said, quote), approximate=True)
    for d in docs:
        for section in library.sections.get(d.pk, []):
            if section is said:
                continue
            quote = _sentence(flat(library.own_text(section)), start)
            if quote:
                return Citation(section, quote, _chunk(section, quote), moved=said is not None)
    return None


def _sentence(text: str, start: str) -> str | None:
    """The sentence of `text` that begins with `start` (without case or accents), up to its end."""
    key = fold(re.sub(r"\s+", " ", start.replace("**", "")).strip())
    i = fold(text).find(key) if key else -1
    if i < 0:
        return None
    m = SENTENCE_END.search(text, i + len(key))
    end = m.end() if m else len(text)
    if end - i > SENTENCE_MAX:
        comma = text.rfind(",", i + len(key), i + SENTENCE_MAX)
        end = comma if comma > 0 else i + SENTENCE_MAX
    return text[i:end].strip()


def _similar(text: str, start: str) -> str | None:
    """Where `text` has a start almost equal to `start` (5 words or more): that real start, or None."""
    key = fold(start)
    n = len(WORD.findall(key))
    if n < 5:
        return None
    folded = fold(text)
    words = list(WORD.finditer(folded))
    best, where = 0.0, None
    for i in range(len(words) - n + 1):
        piece = folded[words[i].start():words[i + n - 1].end()]
        ratio = difflib.SequenceMatcher(None, key, piece).ratio()
        if ratio > best:
            best, where = ratio, (words[i].start(), words[i + n - 1].end())
    return text[where[0]:where[1]] if where and best >= SIMILAR else None


def _chunk(section: Section, quote: str) -> Chunk | None:
    """The fragment of the section that has the sentence (its link and its place in the PDF), or its first one."""
    chunks = list(Chunk.objects.filter(version_id=section.document.current_version_id, anchor=section.anchor)
                  .select_related("document", "document__collection").order_by("seq"))
    key = fold(quote[:60])
    return next((c for c in chunks if key in fold(flat(c.text))), chunks[0] if chunks else None)


def citation_source(n: int, citation: Citation) -> dict:
    """A citation as a source of the page (service.source), with the sentence as its text."""
    from .service import source

    if citation.chunk is not None:
        found = source(n, Hit(citation.chunk, 1.0))
    else:
        d = citation.section.document
        found = {"n": n, "document": d.title, "section": citation.section.title, "path": citation.section.title,
                 "page": citation.section.page, "url": d.get_absolute_url() + f"#{citation.section.anchor}",
                 "chunk": None, "document_id": d.pk, "score": 1.0, "related": False,
                 "collection": d.collection.slug, "boxes": []}
    found.update({"text": citation.quote, "quote": citation.quote, "section": citation.section.title})
    return found


# The final answer: a JSON object whose text goes to the page as it comes

class AnswerText:
    """The value of "respuesta" of the JSON that the model writes, as it comes (each piece decoded)."""

    KEY = re.compile(r'"respuesta"\s*:\s*"')

    def __init__(self):
        self.raw, self.at, self.done, self.sent = "", -1, False, ""

    @property
    def streamed(self) -> bool:
        """Whether the text of the answer has been going to the page."""
        return self.at >= 0

    def feed(self, piece: str) -> str:
        self.raw += piece
        if self.done:
            return ""
        if self.at < 0:
            if not self.raw.lstrip().startswith(("{", "`")):
                self.done = True          # not the JSON of the answer: it is read at the end
                return ""
            m = self.KEY.search(self.raw)
            if not m:
                return ""
            self.at = m.end()
        out, i = [], self.at
        while i < len(self.raw):
            c = self.raw[i]
            if c == '"':
                self.done = True
                i += 1
                break
            if c == "\\":
                if i + 1 >= len(self.raw):
                    break
                e = self.raw[i + 1]
                if e == "u":
                    if i + 6 > len(self.raw):
                        break
                    try:
                        out.append(chr(int(self.raw[i + 2:i + 6], 16)))
                    except ValueError:
                        pass
                    i += 6
                    continue
                out.append({"n": "\n", "t": "\t", "r": "", "b": "", "f": ""}.get(e, e))
                i += 2
                continue
            out.append(c)
            i += 1
        self.at = i
        self.sent += "".join(out)
        return "".join(out)


def numbered(sources: list) -> list[tuple[int, dict]]:
    """Each source with the number that the answer cites it by: its "n" if every source has a different one (the
    model numbered the text and the list apart and mismatched them, [3] for the fourth of the list), otherwise its
    place in the list."""
    given = [s.get("n") if isinstance(s, dict) else None for s in sources]
    try:
        numbers = [int(n) for n in given]
    except (TypeError, ValueError):
        numbers = []
    if numbers and len(set(numbers)) == len(numbers) and all(n > 0 for n in numbers):
        return list(zip(numbers, sources))
    return list(enumerate(sources, 1))


LENIENT = re.compile(r'^\{\s*"respuesta"\s*:\s*"(?P<text>.*)"\s*,\s*"fuentes"\s*:\s*(?P<sources>\[.*\])\s*\}$', re.S)


def _lenient(text: str) -> dict | None:
    """The answer when its JSON is not valid because the text has quotes without escaping (un "esquema")."""
    m = LENIENT.match(text)
    if not m:
        return None
    try:
        answer = json.loads('"' + re.sub(r'(?<!\\)"', r'\\"', m["text"]) + '"')
    except ValueError:
        return None
    return {"respuesta": answer, "fuentes": _sources(m["sources"])}


INNER_QUOTE = re.compile(r'(?<![{\[,:\s])(\s*)"(?!\s*[:,}\]])')


def _sources(text: str) -> list:
    """The list of sources, also when one of them is not valid JSON (a quote of code with quotes without escaping,
    import "./file.js"): that one with its quotes escaped, or left out, but not the others."""
    try:
        sources = json.loads(text)
        return sources if isinstance(sources, list) else []
    except ValueError:
        pass
    found, decoder, rest = [], json.JSONDecoder(), text.strip().removeprefix("[")
    while (start := rest.find("{")) >= 0:
        rest = rest[start:]
        try:
            source, end = decoder.raw_decode(rest)
        except ValueError:
            close = re.search(r'"\s*\}\s*(?:,\s*\{|\]\s*$)', rest)
            if not close:
                break
            end = close.start() + rest[close.start():].index("}") + 1
            try:
                source = json.loads(INNER_QUOTE.sub(r'\1\\"', rest[:end]))
            except ValueError:
                source = None
        if isinstance(source, dict):
            found.append(source)
        rest = rest[end:]
    return found


CUT_SOURCES = re.compile(r'"\s*,\s*"fuentes"\s*:\s*\[')


def _cut(text: str) -> dict | None:
    """The answer when the turn ran out of tokens in the middle of the list of sources: its text and the sources
    that arrived whole."""
    head = re.match(r'\{\s*"respuesta"\s*:\s*"', text)
    tail = list(CUT_SOURCES.finditer(text))
    if not head or not tail:
        return None
    data = _lenient(text[:tail[-1].start()] + '", "fuentes": []}')
    if data is None:
        return None
    rest, decoder = text[tail[-1].end():], json.JSONDecoder()
    while (rest := rest.lstrip(" \n\t,")).startswith("{"):
        try:
            source, end = decoder.raw_decode(rest)
        except ValueError:
            break
        data["fuentes"].append(source)
        rest = rest[end:]
    return data


def parse_answer(text: str) -> tuple[str, list[dict]] | None:
    """{"respuesta", "fuentes"} of the final answer (also inside a block of code, or with text around it)."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        data = _lenient(text[start:end + 1]) or _cut(text[start:])
        if data is None:
            return None
    if not isinstance(data, dict) or not isinstance(data.get("respuesta"), str):
        return None
    sources = data.get("fuentes") if isinstance(data.get("fuentes"), list) else []
    return data["respuesta"], sources


# The loop

def answer(identity, scope, question: str, history: list[dict], who: llm.Payer, model: str, rules: str,
           query: str) -> Iterator[dict]:
    """Events of an answer of the agent: step (a call to a tool, before and after), thinking (what the model
    reasons), delta (the text of the answer), notice, sources (the citations, checked) and done. `query`, the
    question as a search (service.rewrite, with history): that of the search before the first turn."""
    collection = scope.collection
    library = Library.of(identity, scope)
    tools = Tools(identity, scope, library)
    messages = [{"role": "system", "content": system_prompt(collection, rules, library.documents)},
                *history, {"role": "user", "content": f"{question}\n\n{REMINDER}"}]
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    steps = 0
    if settings.DOCUMENTS_AGENT_PRESEARCH:
        # The search of the question, before the first turn, as if the model had made it (it saves a turn).
        yield {"type": "step", "id": 0, "tool": "search", "label": t("Searching the documents"), "status": "running"}
        text, step = tools.call("search", {"query": query})
        call_id = "call_" + uuid.uuid4().hex[:12]
        messages += [{"role": "assistant", "content": None, "tool_calls": [{
                        "id": call_id, "type": "function",
                        "function": {"name": "search", "arguments": json.dumps({"query": query}, ensure_ascii=False)}}]},
                     {"role": "tool", "tool_call_id": call_id, "content": text}]
        yield {"type": "step", "id": 0, "tool": "search", "label": t("Searching the documents"), "status": "done",
               "summary": step.summary}
    final, retried, turn = "", False, 0
    while turn <= settings.DOCUMENTS_AGENT_MAX_STEPS:
        last = turn == settings.DOCUMENTS_AGENT_MAX_STEPS or retried
        if turn == settings.DOCUMENTS_AGENT_MAX_STEPS and not retried:
            messages.append({"role": "user", "content": CLOSING})
        turn += 1
        content, calls, shown, thinking = "", [], AnswerText(), False
        for event in llm.turn(who, model, messages, None if last else TOOLS, settings.DOCUMENTS_AGENT_MAX_TOKENS):
            if "reasoning" in event:
                if not thinking:
                    thinking = True
                    yield {"type": "thinking", "status": "running"}
                yield {"type": "thinking", "text": event["reasoning"]}
            elif "delta" in event:
                content += event["delta"]
                if piece := shown.feed(event["delta"]):
                    yield {"type": "delta", "text": piece}
            elif "tool_calls" in event:
                calls = event["tool_calls"]
            elif "usage" in event:
                for k in usage:
                    usage[k] += int(event["usage"].get(k, 0) or 0)
        if thinking:
            yield {"type": "thinking", "status": "done"}
        if not calls and not content.strip() and not retried:
            # All its tokens went on reasoning: once more, without tools, asking for the answer.
            log.warning("agent: a turn without answer nor tool calls; asking again for the answer")
            retried, turn = True, settings.DOCUMENTS_AGENT_MAX_STEPS
            messages.append({"role": "user", "content": EMPTY})
            continue
        if not calls and not retried and not shown.streamed and parse_answer(content) is None:
            # The answer in plain text, not the JSON (its [n] without sources): once more, asking for the JSON.
            log.warning("agent: an answer that is not the JSON; asking again for it")
            retried, turn = True, settings.DOCUMENTS_AGENT_MAX_STEPS
            messages += [{"role": "assistant", "content": content}, {"role": "user", "content": NOT_JSON}]
            continue
        if not calls:
            final = content
            break
        messages.append({"role": "assistant", "content": content or None, "tool_calls": [
            {"id": c["id"] or f"call_{i}", "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
            for i, c in enumerate(calls)]})
        for i, c in enumerate(calls):
            steps += 1
            label = _label(c["name"], c["arguments"])
            yield {"type": "step", "id": steps, "tool": c["name"], "label": label, "status": "running"}
            text, step = tools.call(c["name"], c["arguments"])
            yield {"type": "step", "id": steps, "tool": c["name"], "label": step.label, "status": "done",
                   "summary": step.summary, "error": step.error}
            messages.append({"role": "tool", "tool_call_id": c["id"] or f"call_{i}", "content": text})
    if not final.strip():
        log.warning("agent: no answer after asking again")
        yield {"type": "notice", "message": __getattr__("NO_ANSWER")}
    if tools.unranked:
        from .service import UNRANKED
        yield {"type": "notice", "message": UNRANKED}
    yield from _finish(library, collection, identity, final, shown, usage, model, steps)


def _label(name: str, arguments: str) -> str:
    """What the page says while a tool runs (before its result)."""
    try:
        args = json.loads(arguments or "{}")
    except ValueError:
        args = {}
    if not isinstance(args, dict):
        args = {}
    if name == "search" and args.get("query"):
        return (t("Searching for the text «{0}»", args['query']) if str(args.get("mode", "")).lower() == "literal"
                else t("Searching for «{0}»", args['query']))
    if name == "read" and args.get("id"):
        return t("Reading {0}", args['id'])
    return t(LABELS.get(name, name))


def _checked(library: Library, sources: list[dict]) -> tuple[list[dict], int]:
    """The sources whose quote is in the documents, with their numbers in the answer, and how many are not."""
    found, missing = [], 0
    for n, s in numbered(sources):
        citation = cite(library, s)
        if citation is None:
            missing += 1
            continue
        found.append(citation_source(n, citation))        # its number in the answer, already on the page
        found[-1]["page"] = library.page_of(citation.section, citation.quote) or found[-1]["page"]
    return found, missing


def _finish(library: Library, collection: Collection, identity, final: str, shown: AnswerText, usage: dict,
            model: str, steps: int) -> Iterator[dict]:
    from .service import cited_count, log_question

    parsed = parse_answer(final)
    if parsed is None:
        # Not the JSON that was asked for: its text, without sources (what was not shown yet).
        text = final.strip()
        if text and not shown.streamed:
            yield {"type": "delta", "text": text}
        yield {"type": "sources", "sources": [], "query": "", "reranked": False}
        log_question(collection, identity, "ask", QuestionLog.Outcome.ANSWERED, model, usage, 0)
        yield {"type": "done", "found": bool(text), "usage": _usage(usage), "steps": steps}
        return
    text, sources = parsed
    if not shown.streamed and text:
        yield {"type": "delta", "text": text}
    elif text.startswith(shown.sent) and len(text) > len(shown.sent):
        yield {"type": "delta", "text": text[len(shown.sent):]}     # cut by a quote without escaping
    yield {"type": "step", "id": steps + 1, "tool": "check", "label": t("Checking the citations"), "status": "running"}
    found, missing = _checked(library, sources)
    summary = t("{0} citation checked", len(found)) if len(found) == 1 else t("{0} citations checked", len(found))
    if missing:
        summary += t("; {0} is not in the documents", missing) if missing == 1 else t("; {0} are not in the documents", missing)
    yield {"type": "step", "id": steps + 1, "tool": "check", "label": t("Checking the citations"), "status": "done",
           "summary": summary, "error": bool(missing)}
    if missing:
        log.info("agent: %s citation(s) not found in the documents", missing)
        yield {"type": "notice", "message": (t("One citation of the answer is not in the documents and is not shown.")
                                             if missing == 1 else
                                             t("{0} citations of the answer are not in the documents and are not shown.",
                                               missing))}
    if found and not cited_count(text):
        # The model gave the sources and wrote none of their [n]: at the end, so that the answer still leads to them.
        yield {"type": "delta", "text": " " + "".join(f"[{s['n']}]" for s in found)}
    yield {"type": "sources", "sources": found, "query": "", "reranked": bool(llm.reranker())}
    log_question(collection, identity, "ask", QuestionLog.Outcome.ANSWERED, model, usage, cited_count(text) or len(found))
    yield {"type": "done", "found": True, "usage": _usage(usage), "steps": steps}


def _usage(usage: dict) -> dict:
    return {"input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0)}
