"""An expert that answers only with its instructions, if who manages it turns it on (Collection.without_documents)."""

import pytest

from documents.forms import CollectionForm

from .test_notebooks import all_on, call, login  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def alone(collection):
    collection.documents.all().delete()
    collection.instructions = "Ayuda a pedir una noticia: pregunta qué, quién, cuándo y dónde, y redacta el borrador."
    collection.save()
    return collection


def ask(client, collection, question="Quiero anunciar una charla"):
    return call(client, "POST", f"experts/{collection.slug}/ask", {"question": question})


def test_it_only_answers_if_it_is_turned_on(client, world, alone, gateway):
    """One that is being prepared does not answer to everybody before it has its documents."""
    login(client, world.student)
    assert ask(client, alone).status_code == 404
    alone.without_documents = True
    alone.save()
    gateway.answer = "¿Quién la da, y qué día?"
    answer = ask(client, alone)
    assert answer.status_code == 200, answer.content
    said = answer.json()
    assert said["answer"] and not said.get("sources")
    system = str(gateway.calls[-1])
    assert "No tienes ningún documento" in system and "pregunta qué, quién, cuándo" in system


def test_without_instructions_or_with_rules_it_does_not(alone):
    alone.without_documents = True
    assert alone.answers
    alone.instructions = "  "
    assert not alone.answers
    alone.instructions, alone.template = "Algo", "norms"
    assert not alone.answers


def test_the_settings_say_what_is_missing(world, alone):
    form = CollectionForm({"name": "Noticias", "scope": "project", "without_documents": True, "template": "study", "instructions": ""}, instance=alone)
    assert "without_documents" in form.errors
