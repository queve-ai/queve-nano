"""The search where a model is missing or has changed: what is found, and who is told (documents.search.lacking)."""

import pytest
from django.core.management import call_command
from django.db import connections

from documents import conf, db, ingest, llm, search
from documents.access import Identity
from documents.models import Chunk, DocumentVersion
from queve_service import QueveError

from .conftest import publish_markdown

pytestmark = pytest.mark.django_db

TCP = "# Transporte\n\n## TCP\n\nEl protocolo TCP ofrece entrega fiable.\n\n## UDP\n\nUDP no garantiza la entrega.\n"


@pytest.fixture
def doc(world, collection, gateway):
    return publish_markdown(world.lead, collection, "Tema 3", TCP)


def test_with_every_model_nothing_is_lacking(collection, doc):
    assert search.lacking(collection) == []


def test_without_a_reranker_nobody_is_asked_and_only_who_manages_is_told(world, collection, doc, settings, monkeypatch):
    settings.DOCUMENTS_RERANK_MODEL = ""
    monkeypatch.undo()                  # the rerank of the service, not that of the fake
    settings.DOCUMENTS_RERANK_MODEL = ""
    assert llm.rerank("una pregunta", ["un texto"]) is None
    monkeypatch.setattr("documents.llm.embed", lambda texts: [[1.0, 0.0] for _ in texts])
    found = search.Result(hits=[search.Hit(chunk=doc.chunks.first(), score=1)])
    assert not found.unranked
    [note] = search.lacking(collection)
    assert "reordene" in note


def test_a_project_that_does_not_allow_the_reranker_searches_without_it(world, collection, doc, monkeypatch):
    """Where whoever asks pays the search, their context says the models that their project allows."""
    from types import SimpleNamespace

    from documents import governance

    monkeypatch.undo()
    monkeypatch.setattr(llm._service.connection, "platform_key", "")
    there = governance.current.set(SimpleNamespace(defaults={"chat": "one", "embedding": "two"}, project=None, person=None))
    try:
        assert llm.rerank("una pregunta", ["un texto"]) is None
        assert not search.Result(hits=[search.Hit(chunk=doc.chunks.first(), score=1)]).unranked
        [note] = search.lacking(collection)
        assert note.startswith("Este proyecto no permite usar el modelo que reordena")
    finally:
        governance.current.reset(there)


def test_without_a_model_of_embeddings_who_manages_is_told(collection, doc, settings):
    settings.DOCUMENTS_EMBEDDING_MODEL = ""
    [note] = search.lacking(collection)
    assert "solo por palabras" in note


def test_the_vectors_of_another_model_are_not_compared(world, collection, doc, gateway, settings, monkeypatch):
    """The question with the new model and the fragments with the old one: their likeness said nothing, and it was used."""
    settings.DOCUMENTS_EMBEDDING_MODEL = "another"
    asked = []
    monkeypatch.setattr("documents.llm.embed", lambda texts: asked.append(texts) or gateway.embed(texts))
    found = search.search(Identity(world.student), "TCP fiable", collections=[collection])
    assert found.hits[0].chunk.anchor == "tcp" and not asked        # by its words
    assert "1 documento se busca" in search.lacking(collection)[0]


def test_publishing_again_makes_the_vectors_of_the_new_model(world, collection, doc, settings):
    """And none is copied from the version of before, though the text is the same."""
    settings.DOCUMENTS_EMBEDDING_MODEL = "another"
    from .conftest import run_queue, upload

    version = ingest.add_version(world.lead, doc, upload("t.md", TCP))
    ingest.start_conversion(world.lead, version.pk)
    version.refresh_from_db()
    ingest.publish(world.lead, version)
    assert not Chunk.objects.filter(version=version, embedded=True).exists()
    run_queue()
    assert DocumentVersion.objects.get(pk=version.pk).embedding_model == "another"
    assert not Chunk.objects.filter(version=version, embedded=False).exists() and search.lacking(collection) == []


def test_what_the_page_says_is_done_from_it_publishing_all_again(world, collection, doc, settings):
    """«Vuelve a publicarlos», with the documents of the list picked: it said that none had a version to review."""
    from documents import changes

    from .conftest import run_queue

    assert not changes.batch(world.lead, collection, "publish", [doc.pk])[0]["ok"]       # nothing to do in it
    settings.DOCUMENTS_EMBEDDING_MODEL = "another"
    assert search.lacking(collection)
    assert changes.batch(world.lead, collection, "publish", [doc.pk]) == [{"id": doc.pk, "ok": True}]
    run_queue()
    doc.refresh_from_db()
    assert doc.current_version.status == DocumentVersion.Status.PUBLISHED and doc.current_version.embedding_model == "another"
    assert search.lacking(collection) == []


def test_the_error_of_the_converter_is_not_shown_as_it_is():
    said = "no se ha podido leer"
    for raw in ("Permanent: docling answered 422", "HTTPStatusError: Client error '404' for url 'http://docling:5001/v1'", "", None,
                "Traceback (most recent call last)", "the executor answered 500"):
        assert ingest.reason_of(raw, said) == said
    assert ingest.reason_of("Has gastado tu límite.", said) == "Has gastado tu límite."


def test_a_model_that_refuses_the_documents_says_why():
    from types import SimpleNamespace

    part = SimpleNamespace(resource="embedding", ref_kind="", ref_id="", params={"chunks": [[1]]})
    with pytest.raises(QueveError) as e:
        ingest.store_index_output(part, b'{"custom_id": "line-0", "error": {"message": "Texto demasiado largo."}}')
    assert "Texto demasiado largo." in e.value.message and e.value.code == "embedding_failed"


def test_what_it_shares_with_a_platform_has_a_value_without_one():
    """A name of the settings that only queve gives is an error 500 anywhere else (POST /batches/estimate)."""
    for name in ("FILE_MAX_BYTES", "JOBS_DOCUMENTS_MAX_FILES", "JOBS_DOCUMENTS_MAX_DOC_PAGES", "CHAT_PROCESSOR_NOW_MINUTES"):
        assert getattr(conf, name) > 0


@pytest.mark.skipif("not __import__('documents.search').search.is_postgres()")
def test_the_column_fits_the_vectors_of_the_model(collection, doc, settings, capsys):
    before = search.dimensions()
    settings.DOCUMENTS_EMBEDDING_DIMENSIONS = before * 2
    pk = doc.chunks.values_list("pk", flat=True).first()
    with pytest.raises(QueveError) as e:
        search.store_vectors([(pk, [0.1] * (before * 2))])
    assert e.value.code == "wrong_dimensions" and str(before) in e.value.message
    call_command("documents_vectors")
    assert "--empty" in capsys.readouterr().out and search.dimensions() == before
    if connections[db.alias()].in_atomic_block:         # the vectors written in this test still have their checks waiting
        with connections[db.alias()].cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    call_command("documents_vectors", "--empty")
    assert search.dimensions() == before * 2 and not Chunk.objects.filter(embedded=True).exists()
    search.store_vectors([(pk, [0.1] * (before * 2))])
    assert Chunk.objects.get(pk=pk).embedded


def test_a_model_that_chats_and_works_as_an_agent_is_offered_once():
    used = {"chat": "one", "agent": "one", "embedding": "", "rerank": ""}
    assert conf.models(used)["DOCUMENTS_MODELS"] == ["one"]
    assert conf.models({**used, "agent": "other"})["DOCUMENTS_MODELS"] == ["other", "one"]
