"""The norms that another one of the same expert repeals (repeals.py), and what a person says of each one."""

import pytest

from documents import repeals
from documents.models import Document, DocumentVersion

from .test_notebooks import call, login
from .test_notebooks import all_on  # noqa: F401

pytestmark = pytest.mark.django_db
OLD = "## NORMATIVA REGULADORA DE LOS ESTUDIOS DE DOCTORADO DE LA UNIVERSIDAD\n\n## Artículo 1\n\nLos estudios duran tres años."
NEW = ("## NORMATIVA REGULADORA DE LOS ESTUDIOS DE DOCTORADO DE LA UNIVERSIDAD\n\n(Aprobada el 19 de julio de 2024)\n\n## Artículo 1\n\nDuran cuatro años.\n\n"
       "## Disposición derogatoria\n\nCon la entrada en vigor de la presente normativa queda derogada expresamente la anterior Normativa de Estudios de Doctorado "
       "de la Universidad aprobada por el Consejo de Gobierno el 7 de junio de 2019. Se publicará en el boletín.")
OTHER = "## REGLAMENTO DE LA BIBLIOTECA DE LA UNIVERSIDAD\n\nAprobado el 3 de mayo de 2020. Los préstamos duran quince días."


@pytest.fixture
def norms(collection):
    collection.template = "norms"
    collection.save()

    def add(title: str, text: str) -> Document:
        document = Document.objects.create(collection=collection, title=title, slug=title.replace(" ", "-"))
        document.current_version = DocumentVersion.objects.create(document=document, number=1, original_name="a.md", markdown=text, status="published")
        document.save()
        return document
    return add


def seem(collection) -> list[tuple[str, str]]:
    return [(one.document.title, one.by.title) for one in repeals.of(collection)]


def test_a_norm_that_has_the_name_that_another_one_repeals(norms, collection):
    """The titles are often those of the files: each one is known by how it calls itself."""
    norms("doc 2019", OLD), norms("doc 2024", NEW), norms("biblioteca", OTHER)
    assert seem(collection) == [("doc 2019", "doc 2024")]
    assert repeals.of(collection)[0].quote.startswith("Con la entrada en vigor de la presente normativa queda derogada")


@pytest.mark.parametrize("clause", [
    "Quedan derogadas cuantas normas de igual o inferior rango se opongan a lo dispuesto en este Reglamento.",
    "Queda derogado el artículo 5 del Reglamento de la Biblioteca.",
    "Queda derogado el Reglamento de la Biblioteca aprobado el 1 de enero de 1999.",       # another one: the one here is of 2020
    "Queda derogado el Reglamento del Comedor.",
    "Se aplica el decreto por el que se deroga el Reglamento de la Biblioteca."])
def test_what_is_not_said(norms, collection, clause):
    norms("biblioteca", OTHER), norms("nuevo", f"## REGLAMENTO DE DEPORTES\n\n{clause}")
    assert seem(collection) == []


def test_a_person_decides_each_one(client, world, norms, collection):
    old, new = norms("doc 2019", OLD), norms("doc 2024", NEW)
    path = f"experts/{collection.slug}/repeals"
    login(client, world.student)
    assert call(client, "GET", path).status_code in (403, 404)
    login(client, world.lead)
    (one,) = call(client, "GET", path).json()["data"]
    assert (one["document"]["id"], one["by"]["title"]) == (old.pk, "doc 2024")
    assert call(client, "POST", path, {"document": new.pk, "by": old.pk, "repealed": True}).status_code == 400
    # It is in force: nobody asks it again.
    assert call(client, "POST", path, {"document": old.pk, "by": new.pk, "repealed": False}).json()["data"] == []
    old.refresh_from_db()
    assert old.in_force and seem(collection) == []
    Document.objects.filter(pk=old.pk).update(kept_in_force=[])
    assert call(client, "POST", path, {"document": old.pk, "by": new.pk, "repealed": True}).json()["data"] == []
    old.refresh_from_db()
    assert not old.in_force


def test_only_in_an_expert_of_norms(norms, collection):
    norms("doc 2019", OLD), norms("doc 2024", NEW)
    collection.template = "study"
    assert repeals.of(collection) == []


def test_what_is_repealed_is_not_searched(client, world, norms, collection):
    """Also if it is the only thing that is asked: the page says so."""
    from documents import search
    from documents.access import Identity

    old = norms("doc 2019", OLD)
    who = Identity(user=world.lead)
    assert search.scope_versions(who, collections=[collection], documents=[old.pk]) == [old.current_version_id]
    Document.objects.filter(pk=old.pk).update(in_force=False)
    assert search.scope_versions(who, collections=[collection], documents=[old.pk]) == []


STAFF = "## REAL DECRETO POR EL QUE SE APRUEBA EL ESTATUTO DEL PERSONAL INVESTIGADOR EN FORMACIÓN\n\n"


def test_two_with_almost_the_same_name(norms, collection):
    """One repeals a third one, which is not here and was called the same; and the other one is later."""
    norms("Estatuto (RD 1251-2024, que modifica el RD 103-2019)", STAFF + "Se modifica el artículo 2.")
    norms("Estatuto (RD 103-2019)", STAFF + "Queda derogado el Real Decreto 63/2006, de 27 de enero, por el que se aprueba el Estatuto del personal investigador en formación.")
    assert seem(collection) == []
    norms("Estatuto (RD 63-2006)", STAFF + "Este real decreto regula las ayudas.")
    assert seem(collection) == [("Estatuto (RD 63-2006)", "Estatuto (RD 103-2019)")]


def test_none_is_repealed_by_one_from_before(norms, collection):
    norms("doc 2030", OLD), norms("doc 2024", NEW)
    assert seem(collection) == []
