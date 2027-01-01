"""The window of the chat (documents/views_chat.py; docs/design/chat-processor.md): its configuration, the analysis
of a PDF before choosing, its full reading as a batch of one document (now or when there is room, only the pages that
fit) and its text for the conversation, cut where it fits."""

import io
import zipfile

import pytest

from documents import access, views_chat
from documents.models import DocumentVersion
from jobs.models import Job

from .test_batch import PDFS, pdf, run
from .conftest import feature_off, features_on

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def all_on(settings):
    features_on(settings)


def upload(name: str, data: bytes):
    f = io.BytesIO(data)
    f.name = name
    return f


def base(world) -> str:
    return f"/p/{world.project.slug}/documents/chat/"


def test_the_configuration_of_the_window(client, world, settings):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    found = client.get(base(world) + "config").json()
    assert found["enabled"] and "csrf" not in found and found["contexts"]["llm-chat"] > 0 and "llm-chat" in found["vision"]
    assert found["priced"] and found["notices"] and found["references"]
    settings.JOBS_DOCUMENTS_REFERENCES = False
    assert client.get(base(world) + "config").json()["references"] is False
    # Off, it still says which models see images (the script warns instead of attaching an image they do not see).
    feature_off(settings, "chat_processor")
    off = client.get(base(world) + "config").json()
    assert off == {"enabled": False, "models": found["models"], "vision": found["vision"]}
    assert "llm-reasoning" in off["models"] and "llm-reasoning" not in off["vision"]
    client.logout()
    assert client.get(base(world) + "config").status_code == 404


def test_the_analysis_says_what_it_has_what_it_costs_and_whether_it_was_read(client, world, gateway):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    columns = (PDFS / "columns.pdf").read_bytes()
    found = client.post(base(world) + "analyze", {"file": [upload("a.pdf", columns), upload("b.pdf", pdf(3))]}).json()
    a, b = found["documents"]
    assert a["recommended"] == "fast" and a["pages"] == 1 and a["tokens"][0] > 50 and a["known"] is None
    assert b["recommended"] == "full" and b["tokens"] == [700, 700, 700]
    assert found["per_page"]["now"] > found["per_page"]["queue"] > 0 and found["quota"]["fits"]
    # Read once, it is offered as it is.
    process = client.post(base(world) + "process", {"file": upload("a.pdf", columns)})
    assert process.status_code == 201, process.content
    run()
    again = client.post(base(world) + "analyze", {"file": upload("a.pdf", columns)}).json()["documents"][0]
    assert again["known"]["title"] and again["known"]["review"].endswith("/review") and not again["known"]["reviewed"]


def test_the_full_reading_now_of_the_pages_that_fit(client, world, gateway):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    made = client.post(base(world) + "process", {"file": upload("largo.pdf", pdf(5)), "pages": "1-3", "now": "true"})
    assert made.status_code == 201, made.content
    job = Job.objects.get(pk=made.json()["id"])
    assert job.now and job.title.endswith("(desde el chat)") and job.params["options"]["figures"] == "describe"
    assert [p.params["page_range"] for p in job.parts.filter(kind="documents.pages")] == [[1, 3]]
    run()
    state = client.get(base(world) + f"batches/{job.id}").json()
    assert state["status"] == "completed" and state["document"] and state["review"].endswith("/v/1/review")
    version = access.my_documents(world.student, world.project).documents.get(pk=state["document"]).current_version
    assert version.page_range == {"first": 1, "last": 3, "total": 5}
    text = client.get(base(world) + f"docs/{state['document']}").json()
    assert "parcial: páginas 1 a 3 de 5" in text["markdown"] and text["name"].endswith(".md")
    queued = client.post(base(world) + "process", {"file": upload("otro.pdf", pdf(2)), "now": "false"})
    assert not Job.objects.get(pk=queued.json()["id"]).now


def test_the_text_for_the_conversation_with_its_figures_and_cut_where_it_fits(client, world, gateway):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    made = client.post(base(world) + "process", {"file": upload("a.pdf", (PDFS / "columns.pdf").read_bytes())})
    run()
    document = access.my_documents(world.student, world.project).documents.get()
    long = "\n\n".join(f"<!-- page {p} -->\n\n## Sección {p}\n\n" + ("Texto de la página. " * 80) for p in range(1, 7))
    DocumentVersion.objects.filter(pk=document.current_version_id).update(
        corrected_markdown="# Documento 1\n\n![Figura 1](figuras/figura-1.png)\n\nDescripción de la figura: barras.\n\n"
                           + long, pages=6)
    whole = client.get(base(world) + f"docs/{document.pk}", {"images": "1"}).json()
    assert whole["cut"] is None and "/assets?" in whole["figures"][0]["url"] and whole["figures"][0]["url"].endswith("name=figuras/figura-1.png")
    assert "[Figura 1: la imagen va adjunta, figura-1.png]" in whole["markdown"] and "parcial" not in whole["markdown"]
    cut = client.get(base(world) + f"docs/{document.pk}", {"budget": "700"}).json()
    assert cut["cut"]["total"] == 6 and cut["cut"]["until"] < 6 and cut["figures"] == []
    assert f"Faltan las páginas {cut['cut']['until'] + 1} a 6." in cut["markdown"]
    assert f"parcial: páginas 1 a {cut['cut']['until']} de 6" in cut["markdown"]
    assert made.status_code == 201


def office(figure: bool) -> bytes:
    """A Word file of two pages, with a picture or without."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("docProps/app.xml", "<Properties><Pages>2</Pages></Properties>")
        z.writestr("word/document.xml", "<w:document><w:t>" + "Texto del reglamento. " * 200 + "</w:t></w:document>")
        if figure:
            z.writestr("word/media/image1.png", b"\x89PNG")
    return buffer.getvalue()


def test_a_word_document_too_with_its_figures(client, world, gateway):
    """Not only PDF: the window reads what «Documentos» reads (the full reading describes its figures)."""
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    found = client.post(base(world) + "analyze", {"file": [upload("figura.docx", office(True)),
                                                           upload("texto.docx", office(False))]}).json()
    figure, text = found["documents"]
    assert figure["kind"] == "docx" and figure["images"] == 1 and figure["recommended"] == "full"
    assert text["images"] == 0 and text["recommended"] == "fast" and len(text["tokens"]) == 2 and text["tokens"][0] > 100
    # A stretch of pages is only of a PDF: the rest is read whole.
    made = client.post(base(world) + "process", {"file": upload("figura.docx", office(True)), "pages": "1-1"})
    assert made.status_code == 201, made.content
    assert all(not p.params.get("page_range") for p in Job.objects.get(pk=made.json()["id"]).parts.all())


def test_a_text_without_pages_is_cut_with_its_notice(client, world, gateway):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    client.post(base(world) + "process", {"file": upload("a.pdf", (PDFS / "columns.pdf").read_bytes())})
    run()
    document = access.my_documents(world.student, world.project).documents.get()
    DocumentVersion.objects.filter(pk=document.current_version_id).update(
        corrected_markdown="\n\n".join(f"## Sección {n}\n\n" + "Texto sin páginas. " * 80 for n in range(1, 6)), pages=3)
    cut = client.get(base(world) + f"docs/{document.pk}", {"budget": "500"}).json()
    assert cut["cut"]["until"] is None and "Falta el resto del documento." in cut["markdown"]
    assert "parcial: falta el final" in cut["markdown"]


def test_a_citation_of_a_text_of_queve_opens_its_viewer(client, world, gateway):
    """A citation of the file search of a text that the window gave (<documento>.md): the viewer of «Mis documentos»
    at the element where the cited fragment starts (docs/design/chat-processor.md, 6.2)."""
    import json

    from documents import locate, storage

    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    client.post(base(world) + "process", {"file": upload("a.pdf", (PDFS / "columns.pdf").read_bytes())})
    run()
    document = access.my_documents(world.student, world.project).documents.get()
    name = f"{document.slug}.md"
    assert name in client.get(base(world) + "config").json()["documents"]
    paragraph = "Las redes de ordenadores conectan equipos para compartir recursos y servicios."
    storage.write(f"{storage.version_dir(document.current_version)}/{locate.LOCATED}", json.dumps({
        "texts-0": {"ref": "texts-0", "label": "section_header", "text": "Introducción", "anchor": "", "boxes": [], "page": 1},
        "texts-1": {"ref": "texts-1", "label": "text", "text": paragraph, "anchor": "", "boxes": [], "page": 1}}))
    viewer = f"/p/{world.project.slug}/documents/docs/{document.slug}"
    cited = client.post(base(world) + "cite", {"name": name, "text": f"## Introducción\n\n{paragraph}"}).json()
    assert cited == {"url": f"{viewer}?el=texts-0", "element": "texts-0", "title": document.title}
    assert client.post(base(world) + "cite", {"name": name, "text": paragraph[10:]}).json()["url"] == f"{viewer}?el=texts-1"
    assert client.post(base(world) + "cite", {"name": name, "text": "Nada de esto está en él."}).json()["url"] == viewer
    assert client.post(base(world) + "cite", {"name": "otro.md", "text": paragraph}).status_code == 404


def test_a_clean_cut_never_inside_a_formula():
    md = "Uno.\n\n$$\na\n\nb\n$$\n\nDos." + " más" * 50
    position = views_chat._clean_cut(md, md.index("b"))
    assert md[:position] == "Uno."
    assert views_chat._clean_cut("corto", 100) == 5


def test_the_window_is_off_without_the_service(client, world, settings):
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    world.project.services_offered = [s for s in world.project.services_offered if s != "documents"]
    world.project.save()
    assert client.get(base(world) + "config").json()["enabled"] is False
    assert client.post(base(world) + "analyze", {"file": upload("a.pdf", pdf(1))}).status_code == 404
