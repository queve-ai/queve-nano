"""The expert of the project of the probes (docs/design/error-monitoring.md, 4.8), a step of manage.py probes_setup
(projects/probes.py): with «API access» and a document with an invented keyword, published. The probe "expert"
asks for that word and checks that the answer cites the document (a broken RAG that answers «well» from memory does
not)."""

from __future__ import annotations

EXPERT = "Experto de las sondas"
KEYWORD = "ZORVALINDA-7Q"
TEXT = (f"Este documento existe para comprobar que los expertos funcionan. La palabra clave de las sondas es "
        f"{KEYWORD}. Si te preguntan por la palabra clave de las sondas, responde {KEYWORD} y cita este documento.")


def setup(project, person) -> dict:
    """The expert, made once and kept: its identifier and the keyword, for the probe (its call back hooks/probe: the
    project and the person that queve gives)."""
    from . import governance, ingest
    from .models import Collection, DocumentVersion

    user = governance.person(person.username)

    collection, _ = Collection.objects.get_or_create(project_id=project.id, name=EXPERT, defaults={
        "scope": "project", "created_by": user.username, "api_access": True, "contact": "la administración del servicio"})
    if not collection.api_access:
        collection.api_access = True
        collection.save(update_fields=["api_access"])
    document = collection.documents.first()
    if document is None:
        document = ingest.create_text(user, collection, TEXT, "Palabra clave de las sondas")
    version = document.versions.order_by("-number").first()
    if version is not None and version.status == DocumentVersion.Status.REVIEW:
        ingest.publish(user, version, quiet=True)
    return {"expert": collection.slug, "keyword": KEYWORD}
