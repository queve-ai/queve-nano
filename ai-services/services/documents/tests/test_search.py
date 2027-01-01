"""Hybrid search: scope, permissions before searching, fusion, reranker, threshold, references."""

import pytest

from documents.access import Identity
from documents.models import Document
from documents.search import fuse, search

from .conftest import publish_markdown

pytestmark = pytest.mark.django_db

TCP = "# Transporte\n\n## TCP\n\nEl protocolo TCP ofrece entrega fiable y control de congestión.\n\n## UDP\n\nUDP no garantiza la entrega.\n"
TFG = ("# Normativa\n\nArtículo 1. Objeto\n\nRegula el TFG.\n\nArtículo 2. Convocatorias\n\n"
       "Hay dos convocatorias de defensa del TFG por curso, salvo lo previsto en el artículo 7.\n\n"
       "Artículo 7. Convocatoria extraordinaria\n\nSe concede por causas justificadas.\n")


def test_reciprocal_rank_fusion():
    assert fuse([1, 2, 3], [3, 4])[0][0] == 3      # in both lists
    assert [pk for pk, _ in fuse([1, 2], [])] == [1, 2]


@pytest.fixture
def docs(world, collection, gateway):
    return publish_markdown(world.lead, collection, "Tema 3", TCP), publish_markdown(world.lead, collection, "Otro", "# X\n\nNada que ver con redes de transporte.\n")


def test_finds_the_right_section_and_respects_the_scope(world, collection, docs):
    tcp, other = docs
    r = search(Identity(world.student), "control de congestión TCP", collections=[collection])
    assert r.confident and r.reranked and r.main[0].chunk.anchor == "tcp"
    only_other = search(Identity(world.student), "control de congestión TCP", documents=[other.pk])
    assert all(h.chunk.document_id == other.pk for h in only_other.hits)


def test_nothing_from_documents_the_identity_cannot_read(world, collection, docs):
    tcp, _ = docs
    assert search(Identity(None), "TCP congestión").hits == []
    assert search(Identity(world.other_student), "TCP congestión", documents=[tcp.pk]).hits == []
    collection.public_approved = True
    collection.save()
    Document.objects.filter(pk=tcp.pk).update(visibility="public")
    assert {h.chunk.document_id for h in search(Identity(None), "TCP congestión").hits} == {tcp.pk}


def test_below_the_threshold_it_is_not_confident(world, collection, docs):
    r = search(Identity(world.student), "horario de la cafetería")
    assert not r.confident


def test_the_reranker_reads_at_most_twenty_fragments(world, collection, gateway, monkeypatch):
    """DOCUMENTS_CANDIDATES by default: with 20 it does twice the searches of 40 (docs/design/rag.md, 5)."""
    text = "# Redes\n" + "".join(f"\n## Tema {i}\n\n{f'La red número {i} usa TCP. ' * 20}\n" for i in range(30))
    publish_markdown(world.lead, collection, "Redes", text)
    read = []
    monkeypatch.setattr("documents.llm.rerank", lambda query, documents: read.append(documents) or
                        gateway.rerank(query, documents))
    assert search(Identity(world.student), "red TCP").hits and [len(d) for d in read] == [20]


def test_without_reranker_the_fusion_order_is_kept(world, collection, docs, gateway):
    gateway.reranker = False
    r = search(Identity(world.student), "TCP fiable")
    assert not r.reranked and r.confident and r.hits[0].chunk.anchor == "tcp"


def test_a_reranker_that_fails_is_an_error_and_is_not_waited_for_on_every_search(monkeypatch, settings, caplog):
    """Each search waited for its timeout (30 s) with the reranker down, and only a warning was left: nobody saw it."""
    from queve_service import Unavailable

    from documents import llm

    asked, now = [], [1000.0]

    class Down:
        def rerank(self, query, documents, model=""):
            asked.append(query)
            raise Unavailable("down")

    monkeypatch.setattr(llm, "service", lambda: Down())
    monkeypatch.setattr(llm, "_rerank_down_until", 0.0)
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    settings.DOCUMENTS_RERANK_RETRY_AFTER = 60
    assert llm.rerank("a", ["x"]) is None and llm.rerank("b", ["x"]) is None
    assert asked == ["a"] and [r.levelname for r in caplog.records if r.name == "documents.llm"] == ["ERROR"]
    now[0] += 61
    assert llm.rerank("c", ["x"]) is None and asked == ["a", "c"]


def test_norms_bring_the_articles_they_refer_to_and_skip_repealed(world, collection, gateway):
    collection.template = "norms"
    collection.save()
    doc = publish_markdown(world.lead, collection, "Normativa de TFG", TFG)
    r = search(Identity(world.student), "cuántas convocatorias de defensa del TFG hay", top_k=1)
    assert r.main[0].chunk.anchor == "art-2"
    assert any(h.related and h.chunk.anchor == "art-7" for h in r.hits)
    Document.objects.filter(pk=doc.pk).update(in_force=False)
    assert search(Identity(world.student), "convocatorias TFG").hits == []
    assert search(Identity(world.student), "convocatorias TFG", include_repealed=True).hits


def test_a_question_that_is_not_rewritten_is_asked_as_it_is(monkeypatch, caplog):
    """Of a refusal of the models, the person knows; of a mistake of ours, the log."""
    from documents import llm, service

    history = [{"role": "user", "content": "¿Cuántas convocatorias hay?"}]

    def failing(error):
        def complete(*args, **more):
            raise error
        monkeypatch.setattr(llm, "complete", complete)
    failing(RuntimeError("a mistake of ours"))
    assert service.rewrite(llm.Payer(), "llm-chat", history, "¿y en el tema 5?") == "¿y en el tema 5?"
    assert [(r.getMessage(), bool(r.exc_info)) for r in caplog.records] == [("a question was not rewritten: asked as it is", True)]
    failing(llm.GatewayError("Has agotado tu cuota.", 422))
    with pytest.raises(llm.GatewayError):
        service.rewrite(llm.Payer(), "llm-chat", history, "¿y en el tema 5?")
