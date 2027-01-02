"""The pages that docling does not read well (executor/pages.py): the scanned ones, and those of letters without a name."""

import json

import httpx
import pytest
from documents import pdf
from queve_common.executors import base as handlers

from executor import convert, pages  # noqa: F401 - registers the steps

PAGE = "data:image/png;base64,UEFHRQ{}="
WORDS = ("alumna bosque camino diente espejo fuente guitarra hierba invierno jardín kilómetro lámpara montaña nieve océano puente "
         "queso relato semilla tejado universo ventana zapato "
         "abeja barco cuaderno dedal").split()


def scanned(chunks: list[str], full: list[int], every: int) -> dict:
    return {"status": "success", "document": {"md_content": "<!-- page-break -->".join(chunks), "json_content": {
        "pages": {str(n): {"page_no": n, "size": {"width": 600, "height": 800}, "image": {"uri": PAGE.format(n)}} for n in range(1, every + 1)},
        "texts": [{"text": f"leido {n}", "label": "text", "prov": [{"page_no": n, "bbox": {"l": 10, "t": 700, "r": 90, "b": 690}}]} for n in full],
        "body": {"children": [{"$ref": f"#/texts/{i}"} for i in range(len(full))]}}}}


def convert_with(tmp_path, document: dict, said, **params):
    """The result of a conversion, and what has been asked of the model. `said`: what it answers of each page."""
    asked = []

    def answer(request: httpx.Request):
        if request.url.path.endswith("/convert/file"):
            return httpx.Response(200, json=document)
        body = json.loads(request.content)
        n = int(body["messages"][0]["content"][0]["image_url"]["url"][-2])
        asked.append((n, body))
        text, reason = said[n] if isinstance(said[n], tuple) else (said[n], "stop")
        return httpx.Response(200 if text is not None else 500, json={"choices": [{"message": {"content": text}, "finish_reason": reason}]})

    source = tmp_path / "input"
    source.write_bytes(b"%PDF-1.4 fake")
    part = {"id": 1, "units": 3, "params": {"filename": "a.pdf", "pages_model": "seeing", "elements": True, "layout": True, **params}}
    ctx = handlers.Context(part=part, input=source, slot={"url": "http://docling", "server": "docling"}, work=tmp_path,
                           models=httpx.Client(transport=httpx.MockTransport(answer)),
                           slots={"seeing": {"resource": "seeing", "url": "http://model/v1"}})
    out, _ = handlers.HANDLERS["documents.pages"](ctx)
    return json.loads(out.read_text()), asked


def test_only_the_scanned_pages_are_read_by_the_model(tmp_path):
    document = scanned(["# Uno", "l3tra m@la", "Tres"], [1, 2, 3], 3)
    said, asked = convert_with(tmp_path, document, {2: "```markdown\nDe mi puño y letra: $x^2$\n```"}, scanned_pages=[2])
    assert [part.strip() for part in said["markdown"].split("<!-- page-break -->")] == ["# Uno", "De mi puño y letra: $x^2$", "Tres"]
    assert [n for n, _ in asked] == [2] and asked[0][1]["model"] == "seeing" and not said["errors"]
    # Where each text is: that page, as a whole.
    assert [(item["text"], item.get("page")) for item in said["elements"]["items"]] == [("leido 1", 1), ("De mi puño y letra: $x^2$", 2), ("leido 3", 3)]
    assert len({item["ref"] for item in said["elements"]["items"]}) == 3
    assert ["De mi puño y letra: $x^2$", 2, 0, 0, 600, 800] in said["layout"]["items"]


@pytest.mark.parametrize("failed", [None, ("una y otra vez una y otra vez", "length"), ""])
def test_a_page_that_it_cannot_read_stays_as_it_was_and_it_is_said(tmp_path, failed):
    said, _ = convert_with(tmp_path, scanned(["Uno", "dos", "tres"], [1, 2, 3], 3), {2: failed, 3: "[en blanco]"}, scanned_pages=[2, 3])
    assert [part.strip() for part in said["markdown"].split("<!-- page-break -->")] == ["Uno", "dos", ""]
    assert len(said["errors"]) == 1 and "2" in said["errors"][0]


def test_docling_finds_nothing_in_some_pages(tmp_path):
    """It leaves no mark for them: all are of the model, or none is changed."""
    document = scanned(["algo"], [1, 2], 3)
    said, _ = convert_with(tmp_path, document, {1: "A", 2: "B", 3: "C"}, scanned_pages=[1, 2, 3])
    assert "".join(said["markdown"].split()).split("<!--page-break-->") == ["A", "B", "C"]
    said, _ = convert_with(tmp_path, document, {1: "A"}, scanned_pages=[1])
    assert said["markdown"] == "algo" and said["errors"]


def test_the_slow_stage_of_the_formulas_is_not_for_a_document_that_the_model_reads_whole(tmp_path):
    part = {"id": 1, "units": 3, "params": {"reading": "full", "pages_model": "seeing", "scanned_pages": [1, 2, 3]}}
    ctx = handlers.Context(part=part, input=tmp_path, slot={}, work=tmp_path, models=None)
    assert "do_formula_enrichment" not in convert.options(ctx) and convert.options(ctx)["include_page_images"] == "true"
    part["params"]["scanned_pages"] = [1]
    assert convert.options(ctx)["do_formula_enrichment"] == "true"


@pytest.mark.parametrize(("other", "expected"), [(" ".join(WORDS), "alumna bosque"), ("✶ ❞❡❢", "✶ ❜✐❣")])
def test_letters_without_a_name_are_read_in_another_way(tmp_path, other, expected):
    """As those of TeX in images (Type 3). If that one does not read them either, it stays as it was."""
    asked = []

    def answer(request: httpx.Request):
        asked.append(b"pypdfium2" in request.content)
        return httpx.Response(200, json={"status": "success", "document": {"md_content": other if asked[-1] else "✶ ❜✐❣", "json_content": {}}})

    source = tmp_path / "input"
    source.write_bytes(pdf("\n".join(w for w in WORDS if w.isascii())))
    ctx = handlers.Context(part={"id": 1, "params": {"filename": "a.pdf"}}, input=source, slot={"url": "http://docling", "server": "docling"},
                           work=tmp_path, models=httpx.Client(transport=httpx.MockTransport(answer)))
    out, _ = handlers.HANDLERS["document.convert"](ctx)
    assert expected in json.loads(out.read_text())["markdown"] and asked == [False, True]
