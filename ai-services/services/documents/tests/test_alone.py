"""The documents alone, in the standalone mode of the SDK (scripts/service-dev.sh test, its first run): their migrations
depend on nothing of queve and make their database, where a collection keeps its documents and their fragments with
the project and the person by their identifiers; the Markdown of a conversion is split into fragments and the search
fuses its two lists without queve. Their pages and their API run alone too, on the double (alone.py): installed, only
the files and the tests that look at what queve puts around the service (conftest.py, IN_QUEVE and the mark in_queve;
docs/service-development-guide.md, 8)."""

import pytest
from django.conf import settings
from django.db.migrations.loader import MigrationLoader

from documents import textproc
from documents.models import Chunk, Collection, Document, DocumentVersion
from documents.search import fuse

TCP = "# Transporte\n\n## TCP\n\nEl protocolo TCP ofrece entrega fiable y control de congestión.\n\n## UDP\n\nUDP no garantiza la entrega.\n"


def test_its_migrations_depend_on_nothing_of_queve():
    graph = MigrationLoader(None, ignore_no_migrations=True).graph
    mine = [key for key in graph.nodes if key[0] == "documents"]
    assert mine
    for key in mine:
        assert {parent[0] for parent in graph.node_map[key].parents} <= {"documents"}, key


@pytest.mark.django_db
def test_a_collection_keeps_its_documents_and_fragments_in_its_own_database():
    project_id = settings.STANDALONE_PROJECT          # the project of the service alone
    collection = Collection.objects.create(project_id=project_id, name="Redes", created_by="standalone")
    document = Document.objects.create(collection=collection, title="Tema 3", slug="tema-3")
    version = DocumentVersion.objects.create(document=document, original_name="tema-3.md", original_path="x",
                                             markdown=TCP, created_by="standalone")
    pieces = textproc.chunk(TCP)
    for seq, piece in enumerate(pieces):
        Chunk.objects.create(collection=collection, document=document, version=version, seq=seq, text=piece.text,
                             heading_path=piece.heading_path, anchor=piece.anchor, text_hash=str(seq))
    assert collection.slug and collection.project_id == project_id
    assert [c.anchor for c in version.chunks.all()] == [p.anchor for p in pieces]
    assert {"tcp", "udp"} <= {p.anchor for p in pieces}


def test_the_search_fuses_its_two_lists():
    assert fuse([1, 2, 3], [3, 4])[0][0] == 3
    assert [pk for pk, _ in fuse([1, 2], [])] == [1, 2]


@pytest.mark.django_db
def test_the_identifiers_of_the_experts_have_the_form_of_those_of_queve():
    """Opaque, ten characters that start with a digit, as those of the projects (portal/tests/test_addresses.py)."""
    import re

    first, second = (Collection.objects.create(project_id=settings.STANDALONE_PROJECT, name=n) for n in ("A", "B"))
    for value in (first.slug, second.slug):
        assert re.fullmatch(r"[0-9][0-9a-hjkmnp-tv-z]{9}", value), value
    assert first.slug != second.slug



@pytest.fixture
def asks(queve, monkeypatch):
    """Whoever pays the searches, by turns: the key of the platform, or the person who asks where there is none."""
    from documents import governance, llm
    from queve_service import web

    monkeypatch.setattr(llm, "_rerank_down_until", 0.0)
    connection = web.connection("documents")
    ctx = connection.context(method="GET", path="/", headers={"authorization": f"Bearer {queve.token}"}, project=queve.project, delegate=True)
    before = governance.current.set(ctx)
    yield connection, ctx
    governance.current.reset(before)


def test_without_a_key_of_the_platform_who_asks_pays_the_search(asks, queve, monkeypatch):
    from documents import llm

    connection, ctx = asks
    llm.embed(["una pregunta"])
    assert queve.model_auth[-1] == queve.platform_key
    monkeypatch.setattr(connection, "platform_key", "")
    llm.embed(["una pregunta"])
    llm.rerank("una pregunta", ["un texto"])
    assert queve.model_auth[-2:] == [ctx.token, ctx.token]


def test_the_limit_of_who_asks_is_not_a_failure_of_the_reranker(asks, monkeypatch):
    """The others go on with it: only the search of that person goes without it."""
    from documents import llm
    from queve_service import Refused, models

    connection, _ = asks

    def refuses(self, *args, **kwargs):
        raise Refused(422, "Has gastado tu límite.", "budget_exceeded")

    monkeypatch.setattr(models.Models, "rerank", refuses)
    monkeypatch.setattr(connection, "platform_key", "")
    assert llm.rerank("una pregunta", ["un texto"]) is None and llm._rerank_down_until == 0.0
    monkeypatch.setattr(connection, "platform_key", "sk-platform")
    assert llm.rerank("una pregunta", ["un texto"]) is None and llm._rerank_down_until > 0


def test_without_prices_there_is_no_cost_to_say(queve):
    from documents import governance

    model = "bge-m3"
    queve.model_prices[model]["input"] = 2
    assert governance.cost((model, "input", 1_000_000)) > 0
    queve.lack("prices@1")
    queve.connection.close()
    queve.connection._models = None
    assert governance.cost((model, "input", 1_000_000)) == 0
