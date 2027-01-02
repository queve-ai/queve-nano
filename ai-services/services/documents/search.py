"""Hybrid search with reranker (docs/design/documents.md), in the database of the portal.

1. The documents the identity can read, in the scope asked for (documents, collections), are
   chosen first (access.py): the search never sees anything else.
2. Semantic candidates (pgvector, cosine distance, HNSW index) and keyword candidates (full text
   with the configuration "spanish", any of the words) are joined with Reciprocal Rank Fusion.
3. The reranker orders the candidates; if the best one does not reach the threshold, the
   answer is "no consta". Without reranker (sim), the order of the fusion is kept.
4. In norms, the articles a fragment refers to come with it.

Without PostgreSQL (unit tests on SQLite) the same steps run in Python over the vectors kept in
JSON and a simple word match.
"""

from __future__ import annotations

import logging
import math
import re
import unicodedata
from dataclasses import dataclass, field

from django.conf import settings
from django.db import connections, transaction
from django.db.models import Exists, OuterRef, Q
from queve_service import QueveError

from . import llm
from .access import Identity, readable_documents
from .models import Chunk, DocumentVersion
from .texts import t

log = logging.getLogger("documents.search")
RRF_K = 60


@dataclass
class Hit:
    chunk: Chunk
    score: float
    related: bool = False      # brought by a reference of another fragment (norms)


@dataclass
class Result:
    hits: list[Hit] = field(default_factory=list)
    reranked: bool = False
    confident: bool = False
    best: float = 0.0
    whole: bool = False        # every fragment of the scope, not those found (whole)

    @property
    def unranked(self) -> bool:
        """It went without the reranker, that should have answered: whoever asks is told. Where there is none for them, it is not said in
        each answer, but to who manages the expert (lacking)."""
        return bool(self.hits and not self.reranked and not self.whole and llm.reranker())

    @property
    def main(self) -> list[Hit]:
        return [h for h in self.hits if not h.related]


def _connection():
    """That of the database of the documents (db.py), where the fragments and their vectors are."""
    from . import db

    return connections[db.alias()]


def is_postgres() -> bool:
    return _connection().vendor == "postgresql"


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"


def embedding_input(document_title: str, heading_path: str, text: str) -> str:
    """What is embedded for a fragment: its place in the document, then its text."""
    place = " > ".join(p for p in [document_title, heading_path] if p)
    return f"{place}\n\n{text}" if place else text


def dimensions() -> int:
    """The length of the vectors that the column takes, with which it was made; 0 without it."""
    if not is_postgres():
        return 0
    with _connection().cursor() as cursor:
        cursor.execute("SELECT atttypmod FROM pg_attribute WHERE attrelid = to_regclass('documents_chunk') AND attname = 'embedding'")
        found = cursor.fetchone()
    return found[0] if found else 0


def fit_dimensions(*, empty: bool = False) -> int:
    """The column, for the vectors of DOCUMENTS_EMBEDDING_DIMENSIONS, if it was made for others: how many fragments lose theirs, which
    no longer compare with any question. With fragments that have one, nothing is done unless `empty`: their number, negative."""
    size = int(settings.DOCUMENTS_EMBEDDING_DIMENSIONS)
    if dimensions() in (0, size):
        return 0
    count = Chunk.objects.filter(embedded=True).count()
    if count and not empty:
        return -count
    with transaction.atomic(using=_connection().alias), _connection().cursor() as cursor:
        cursor.execute("DROP INDEX documents_chunk_embedding_hnsw")
        cursor.execute("UPDATE documents_chunk SET embedded = false WHERE embedded")
        cursor.execute(f"ALTER TABLE documents_chunk ALTER COLUMN embedding TYPE vector({size}) USING NULL")
        cursor.execute("CREATE INDEX documents_chunk_embedding_hnsw ON documents_chunk USING hnsw (embedding vector_cosine_ops)")
    return count


def store_vectors(pairs: list[tuple[int, list[float]]]) -> None:
    if not pairs:
        return
    if is_postgres():
        if (size := len(pairs[0][1])) != (ready := dimensions()):
            raise QueveError(409, t("The model of the search, «{0}», gives vectors of {1} numbers, and this site is set up "
                                    "for {2}: whoever administers it puts it right (DOCUMENTS_EMBEDDING_DIMENSIONS).",
                                    settings.DOCUMENTS_EMBEDDING_MODEL, size, ready), "wrong_dimensions")
        with _connection().cursor() as cursor:
            cursor.executemany("UPDATE documents_chunk SET embedding = %s::vector, embedded = true WHERE id = %s",
                               [(vector_literal(v), pk) for pk, v in pairs])
    else:
        for pk, v in pairs:
            Chunk.objects.filter(pk=pk).update(vector=v, embedded=True)


def comparable(versions: list[int]) -> list[int]:
    """Those whose vectors are of the model that the questions are asked to."""
    if not settings.DOCUMENTS_EMBEDDING_MODEL:
        return []
    return list(DocumentVersion.objects.filter(pk__in=versions, embedding_model__in=("", settings.DOCUMENTS_EMBEDDING_MODEL))
                .values_list("pk", flat=True))


def by_words_only(documents):
    """Those published whose vectors are of another model, or that have none: until they are published again."""
    return documents.filter(current_version__isnull=False).filter(
        ~Q(current_version__embedding_model__in=("", settings.DOCUMENTS_EMBEDDING_MODEL))
        | Exists(Chunk.objects.filter(version=OuterRef("current_version"), embedded=False)))


def lacking(collection) -> list[str]:
    """What the search of a collection does without here, for who manages it."""
    said = []
    if not settings.DOCUMENTS_EMBEDDING_MODEL:
        said.append(t("This site has no model that searches by meaning: the search goes only by words, and does not find "
                      "what the documents say with other words than those of the question."))
    elif old := by_words_only(collection.documents).count():
        said.append(t("{0} document is now searched only by words, because this site has changed its model of search since it was published. "
                      "To search by meaning too, publish it again: select it in the list and press «Publish».", old) if old == 1 else
                    t("{0} documents are now searched only by words, because this site has changed its model of search since they were "
                      "published. To search by meaning too, publish them again: select them in the list and press «Publish».", old))
    if not llm.reranker():
        said.append(t("This project does not allow the use of the model that reorders what the search finds: the passages come in a less precise "
                      "order, and nothing warns when none of them is like the question. Also try questions whose answer is not in the documents.")
                    if settings.DOCUMENTS_RERANK_MODEL else
                    t("This site has no model that reorders what the search finds: the passages come in a less precise order, and nothing "
                      "warns when none of them is like the question. Also try questions whose answer is not in the documents."))
    return said


def words_only(notebook) -> str:
    """What a notebook says of its search, if it goes only by words. A source is not published again: it is added again."""
    if not settings.DOCUMENTS_EMBEDDING_MODEL:
        return t("This site has no model that searches by meaning: your sources are searched only by words, and what they "
                 "say with other words than those of your question is not found.")
    if not (old := by_words_only(notebook.documents).count()):
        return ""
    return (t("{0} source is now searched only by words, because this site has changed its model of search since it was added. To search by "
              "meaning too, remove it and add it again.", old) if old == 1 else
            t("{0} sources are now searched only by words, because this site has changed its model of search since they were added. To "
              "search by meaning too, remove them and add them again.", old))


def copy_vectors(new_version_id: int, old_version_id: int) -> int:
    """Fragments that did not change keep the vector of the previous version (section 8.1)."""
    if is_postgres():
        with _connection().cursor() as cursor:
            cursor.execute("UPDATE documents_chunk n SET embedding = o.embedding, embedded = true "
                           "FROM documents_chunk o WHERE n.version_id = %s AND o.version_id = %s "
                           "AND n.text_hash = o.text_hash AND o.embedded AND NOT n.embedded",
                           [new_version_id, old_version_id])
            return cursor.rowcount
    old = {c.text_hash: c.vector for c in Chunk.objects.filter(version_id=old_version_id, embedded=True)}
    n = 0
    for c in Chunk.objects.filter(version_id=new_version_id, embedded=False):
        if c.text_hash in old:
            Chunk.objects.filter(pk=c.pk).update(vector=old[c.text_hash], embedded=True)
            n += 1
    return n


# Candidates

def _semantic_pg(versions: list[int], vector: list[float], limit: int) -> list[int]:
    with transaction.atomic(using=_connection().alias), _connection().cursor() as cursor:
        # pgvector 0.8: keep scanning the HNSW index until enough rows pass the filter.
        cursor.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        cursor.execute("SELECT id FROM documents_chunk WHERE version_id = ANY(%s) AND embedded "
                       "ORDER BY embedding <=> %s::vector LIMIT %s", [versions, vector_literal(vector), limit])
        return [r[0] for r in cursor.fetchall()]


def _keyword_pg(versions: list[int], query: str, limit: int) -> list[int]:
    with _connection().cursor() as cursor:
        # Any of the words (plainto_tsquery joins them with AND): siglas, codes and article
        # numbers must count even when the rest of the question uses other words.
        cursor.execute(
            "SELECT c.id FROM documents_chunk c, "
            "CAST(NULLIF(replace(CAST(plainto_tsquery('spanish', %s) AS text), '&', '|'), '') AS tsquery) q "
            "WHERE c.version_id = ANY(%s) AND c.tsv @@ q ORDER BY ts_rank_cd(c.tsv, q) DESC LIMIT %s",
            [query, versions, limit])
        return [r[0] for r in cursor.fetchall()]


def _words(text: str) -> set[str]:
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]+", text) if len(w) > 2 or w.isdigit()}


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _semantic_py(versions: list[int], vector: list[float], limit: int) -> list[int]:
    chunks = Chunk.objects.filter(version_id__in=versions, embedded=True).only("id", "vector")
    scored = sorted(((_cosine(vector, c.vector or []), c.id) for c in chunks), reverse=True)
    return [pk for _, pk in scored[:limit]]


def _keyword_py(versions: list[int], query: str, limit: int) -> list[int]:
    words = _words(query)
    scored = []
    for c in Chunk.objects.filter(version_id__in=versions).only("id", "text", "heading_path"):
        n = len(words & _words(c.heading_path + " " + c.text))
        if n:
            scored.append((n, -c.id, c.id))
    return [pk for *_, pk in sorted(scored, reverse=True)[:limit]]


def fuse(*rankings: list[int], k: int = RRF_K) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion: each list adds 1 / (k + rank) to the score of its items."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, pk in enumerate(ranking, start=1):
            scores[pk] = scores.get(pk, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


# The search

def scope_versions(identity: Identity, *, collections=None, documents=None, include_repealed: bool = False):
    docs = readable_documents(identity, collections)
    if documents:
        docs = docs.filter(pk__in=list(documents))
    if not include_repealed:
        docs = docs.filter(in_force=True)
    return list(docs.values_list("current_version_id", flat=True))


def whole(identity: Identity, *, collections=None, documents=None, limit: int = 0) -> Result | None:
    """Every fragment of the documents of the scope, in their order, if all their text fits in `limit` characters:
    the sources of a notebook that go whole to the model (docs/design/notebooks.md, 6), cited as the fragments of a
    search. None if they do not fit (then it is searched)."""
    versions = scope_versions(identity, collections=collections, documents=documents)
    if not versions:
        return Result()
    chunks = list(Chunk.objects.filter(version_id__in=versions).select_related("document", "document__collection",
                                                                               "version")
                  .order_by("document__position", "document__title", "document_id", "seq"))
    if sum(len(c.text) for c in chunks) > limit:
        return None
    return Result([Hit(c, 1.0) for c in chunks], reranked=False, confident=True, best=1.0, whole=True)


def _by_meaning(versions, query: str, candidates: int) -> list[int]:
    """The nearest fragments, among those whose vectors are of the model of now."""
    try:
        if embedded := comparable(versions):
            vector = llm.embed([query])[0]
            return (_semantic_pg if is_postgres() else _semantic_py)(embedded, vector, candidates)
    except (llm.GatewayError, Exception) as e:  # noqa: BLE001 - keywords alone still find things
        log.warning("semantic search not available: %s", e)
    return []


def search(identity: Identity, query: str, *, collections=None, documents=None, include_repealed: bool = False,
           top_k: int | None = None, candidates: int | None = None, threshold: float | None = None) -> Result:
    """The best passages for the query, reranked. Under `threshold` (by default that of the RAG) the result is not
    confident."""
    query = (query or "").strip()[: settings.DOCUMENTS_MAX_QUESTION]
    top_k = top_k or settings.DOCUMENTS_TOP_K
    candidates = candidates or settings.DOCUMENTS_CANDIDATES
    versions = scope_versions(identity, collections=collections, documents=documents,
                              include_repealed=include_repealed)
    if not query or not versions:
        return Result()
    semantic = _by_meaning(versions, query, candidates)
    keyword = (_keyword_pg if is_postgres() else _keyword_py)(versions, query, candidates)
    fused = fuse(semantic, keyword)[:candidates]
    if not fused:
        return Result()
    chunks = Chunk.objects.select_related("document", "document__collection").in_bulk([pk for pk, _ in fused])
    ordered = [(chunks[pk], score) for pk, score in fused if pk in chunks]
    scores = llm.rerank(query, [embedding_input(c.document.title, c.heading_path, c.text)[:4000]
                                for c, _ in ordered])
    if scores is not None:
        ranked = sorted(zip((c for c, _ in ordered), scores), key=lambda item: -item[1])
        best = ranked[0][1] if ranked else 0.0
        result = Result([Hit(c, s) for c, s in ranked[:top_k]], reranked=True,
                        confident=best >= (settings.DOCUMENTS_RERANK_THRESHOLD if threshold is None else threshold),
                        best=best)
    else:
        result = Result([Hit(c, s) for c, s in ordered[:top_k]], reranked=False, confident=True,
                        best=ordered[0][1])
    add_references(result)
    return result


def add_references(result: Result) -> None:
    """Norms: the articles that the fragments found refer to, from the same version."""
    seen = {(h.chunk.version_id, h.chunk.anchor) for h in result.hits}
    wanted = []
    for h in result.main:
        for anchor in h.chunk.refs or []:
            if (h.chunk.version_id, anchor) not in seen:
                seen.add((h.chunk.version_id, anchor))
                wanted.append((h.chunk.version_id, anchor))
    for version_id, anchor in wanted[:4]:
        chunk = (Chunk.objects.select_related("document", "document__collection")
                 .filter(version_id=version_id, anchor=anchor).order_by("seq").first())
        if chunk is not None:
            result.hits.append(Hit(chunk, 0.0, related=True))
