"""The executor of the conversion (executor/convert.py) against fakes of docling-serve, the OCR service and Gotenberg
(httpx.MockTransport): what it asks of each and what it makes of their answers. The answers of the fakes follow the
contract of api.yaml (test_contract.py checks them, and the real images with scripts/gpu-service-dev.sh contract)."""

import json

import httpx
import pytest
from queve_common.executors import base as handlers

from executor import convert as documents

def context(tmp_path, transport, params=None):
    source = tmp_path / "input"
    source.write_bytes(b"%PDF-1.4 fake")
    client = httpx.Client(transport=transport)
    return handlers.Context(part={"id": 1, "params": params or {"filename": "document.pdf"}}, input=source,
                            slot={"url": "http://docling:5001", "server": "docling"}, work=tmp_path, models=client)


def test_convert_sends_the_file_and_returns_the_markdown(tmp_path):
    seen = {}

    def answer(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["body"] = request.content
        return httpx.Response(200, json={"document": {"md_content": "# T\n\ntexto <!-- page-break --> más"},
                                         "status": "success", "errors": [], "processing_time": 1.5})

    out, usage = handlers.HANDLERS["document.convert"](context(tmp_path, httpx.MockTransport(answer)))
    data = json.loads(out.read_text())
    assert seen["url"] == "http://docling:5001/v1/convert/file"
    assert b"md_page_break_placeholder" in seen["body"] and b"document.pdf" in seen["body"]
    assert b"picture_description_api" not in seen["body"]
    assert data["markdown"].startswith("# T") and data["status"] == "success"
    assert usage["characters"] > 0


def test_a_link_or_a_label_taken_for_a_heading_is_left_as_text(tmp_path):
    """docling took for headings a link in bold («Decreto de Tasas») and a label («Otros:»): a short fee sheet was
    split in three sections, and the table of fees went under a heading that says nothing."""
    md = ("## Coste de los títulos\n\nSe publican en la web.\n\n## [Decreto de Tasas](http://x.org/t.pdf)\n\n"
          "| Grado | 154,32 € |\n|---|---|\n\n## Otros:\n\n| Certificación | 27,54 € |\n|---|---|\n\n"
          "## Recogida del título\n\nCon cita previa.\n")
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"document": {"md_content": md},
                                                                        "status": "success", "errors": []}))
    out, _ = handlers.HANDLERS["document.convert"](context(tmp_path, transport))
    got = json.loads(out.read_text())["markdown"]
    assert [line for line in got.split("\n") if line.startswith("#")] == ["## Coste de los títulos",
                                                                          "## Recogida del título"]
    assert "[Decreto de Tasas](http://x.org/t.pdf)" in got and "Otros:" in got


def test_a_rejected_or_empty_conversion_is_permanent(tmp_path):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"document": {"md_content": ""},
                                                                        "status": "failure", "errors": ["bad"]}))
    with pytest.raises(handlers.Permanent):
        handlers.HANDLERS["document.convert"](context(tmp_path, transport))
    transport = httpx.MockTransport(lambda r: httpx.Response(422, text="no"))
    with pytest.raises(handlers.Permanent):
        handlers.HANDLERS["document.convert"](context(tmp_path, transport))


LOGO, FIGURE, TINY, PAGE2 = ("data:image/png;base64,TE9HTw==", "data:image/png;base64,RklHVVJF",
                              "data:image/png;base64,VElOWQ==", "data:image/png;base64,UEFHRTI=")


def _box(l, t, r, b):
    return {"l": l, "t": t, "r": r, "b": b, "coord_origin": "BOTTOMLEFT"}


def _slides() -> dict:
    """The answer of docling for three slides: the logo of the course on all of them (the frame, also as the text
    «code»), a figure on the first and the third, a tiny adornment and, on the second, a diagram made of short texts
    in columns."""
    pages = {str(n): {"page_no": n, "size": {"width": 800, "height": 600}} for n in (1, 2, 3)}
    for n in (1, 2, 3):
        pages[str(n)]["image"] = {"uri": PAGE2 if n == 2 else f"data:image/png;base64,UEFHRS{n}="}
    pictures = ([{"image": {"uri": LOGO}, "prov": [{"page_no": n, "bbox": _box(700, 590, 790, 540)}]} for n in (1, 2, 3)]
                + [{"image": {"uri": FIGURE}, "prov": [{"page_no": n, "bbox": _box(100, 500, 500, 100)}]} for n in (1, 3)]
                + [{"image": {"uri": TINY}, "prov": [{"page_no": 1, "bbox": _box(10, 20, 20, 10)}]}])
    labels = ["Página web", "Aplicación web", "Servidor estático", "Servidor dinámico", "Estática", "Interactiva",
              "Con AJAX", "SPA", "Cliente estático"]
    texts = [{"text": t, "prov": [{"page_no": 2, "bbox": _box(100 if i % 2 else 420, 400 - 20 * i, 300, 390)}]}
             for i, t in enumerate(labels)]
    # The text that docling reads inside the figure of the third slide (a screenshot) is not the slide's own.
    texts += [{"text": w, "parent": {"$ref": "#/pictures/4"}, "prov": [{"page_no": 3, "bbox": _box(x, 300, x + 40, 290)}]}
              for w, x in zip(["Search", "Maps", "News", "Gmail", "Drive", "Más", "Play", "Docs", "Fotos"],
                              [10, 40, 70, 300, 330, 360, 600, 630, 660])]
    texts += [{"text": "code", "prov": [{"page_no": n, "bbox": _box(700, 540, 790, 530)}]} for n in (1, 2, 3)]
    md = ("## Uno\n\ncode\n\n![Image](%s)\n\n![Image](%s)\n\n![Image](%s)\n\nTexto del uno.<!-- page-break -->"
          "## Dos\n\ncode\n\n![Image](%s)\n\n%s<!-- page-break -->"
          "## Tres\n\ncode\n\n![Image](%s)\n\n![Image](%s)\n\nTexto del tres." %
          (LOGO, FIGURE, TINY, LOGO, "\n\n".join(labels), LOGO, FIGURE))
    return {"document": {"md_content": md, "json_content": {"pages": pages, "pictures": pictures, "texts": texts}},
            "status": "success"}


def _figures_context(tmp_path, monkeypatch, seen, queue=None):
    monkeypatch.setenv("LLM_CHAT_URL", "http://example:8001/v1")
    monkeypatch.setenv("MODEL_SERVERS_KEY", "model-key")

    def answer(request: httpx.Request):
        if request.url.path.endswith("/v1/convert/file"):
            seen["docling"] = dict(_form_fields(request.content))
            return httpx.Response(200, json=_slides())
        body = json.loads(request.content)
        seen.setdefault("asked", []).append((str(request.url), dict(request.headers), body))
        image = body["messages"][0]["content"][1]["image_url"]["url"]
        what = {FIGURE: "Un esquema con tres cajas.", PAGE2: "Dos columnas: la web estática y la dinámica.",
                LOGO: "Un logotipo.", TINY: "Un adorno."}.get(image, "Otra diapositiva.")
        return httpx.Response(200, json={"choices": [{"message": {"content": what}}]})

    ctx = context(tmp_path, httpx.MockTransport(answer),
                  {"filename": "a.pdf", "describe_figures": True, "figures_model": "llm-chat"})
    if queue:
        ctx.part["figures_queue"] = queue
    return ctx


def test_the_figures_are_described_by_this_service_with_the_model_of_the_part(tmp_path, monkeypatch):
    """docling described each figure by itself, with no way of leaving out the frame nor of describing a figure
    once: now it gives the images, the pages and where each text is, and this service describes them."""
    seen = {}
    out, usage = handlers.HANDLERS["document.convert"](_figures_context(tmp_path, monkeypatch, seen))
    assert "picture_description_api" not in seen["docling"] and seen["docling"]["include_page_images"] == "true"
    assert {url for url, _, _ in seen["asked"]} == {"http://example:8001/v1/chat/completions"}
    body = seen["asked"][0][2]
    assert body["model"] == "llm-chat" and body["max_tokens"] >= 600
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    md = json.loads(out.read_text())["markdown"]
    assert "data:image" not in md and "Descripción de la figura: Un esquema con tres cajas." in md
    assert usage["images"] == 2


def test_the_frame_is_left_out_and_each_figure_is_described_once(tmp_path, monkeypatch):
    """The logo of every slide was described on each of them, and its text («code») was on every page: it is the
    frame, not content. A figure that is repeated was described each time."""
    seen = {}
    out, _ = handlers.HANDLERS["document.convert"](_figures_context(tmp_path, monkeypatch, seen))
    images = [b["messages"][0]["content"][1]["image_url"]["url"] for _, _, b in seen["asked"]]
    assert sorted(images) == sorted([FIGURE, PAGE2])          # neither the logo nor the tiny one; the figure once
    md = json.loads(out.read_text())["markdown"]
    assert md.count("Un esquema con tres cajas.") == 2 and "logotipo" not in md
    assert "\ncode\n" not in md and "Un adorno." not in md and md.count("<!-- image -->") == 3


def test_a_slide_that_is_a_diagram_is_described_as_a_whole(tmp_path, monkeypatch):
    """The columns of a slide made of text boxes (which types of web go with which server) were lost in the text,
    and it is not a figure: the page is described as an image, at the end of its text. Not the other slides."""
    seen = {}
    out, _ = handlers.HANDLERS["document.convert"](_figures_context(tmp_path, monkeypatch, seen))
    pages = json.loads(out.read_text())["markdown"].split("<!-- page-break -->")
    assert pages[1].rstrip().endswith("Descripción de la diapositiva: Dos columnas: la web estática y la dinámica.")
    assert "diapositiva" not in pages[0] + pages[2]
    slide = next(b for _, _, b in seen["asked"] if b["messages"][0]["content"][1]["image_url"]["url"] == PAGE2)
    assert "columna" in slide["messages"][0]["content"][0]["text"]


def test_with_the_admission_queue_the_figures_go_through_it_as_deferred(tmp_path, monkeypatch):
    """The description of the figures used the model of the chat straight on its server: past the admission queue, so
    that it could slow down the interactive requests. With a queue in front of that model (the part says so in
    figures_queue), they go there, with the ticket of the part (deferred) and the key of the model servers."""
    seen = {}
    handlers.HANDLERS["document.convert"](_figures_context(tmp_path, monkeypatch, seen, QUEUE))
    url, headers, _ = seen["asked"][0]
    assert url == "http://door:8000/llm-chat/v1/chat/completions"
    assert headers["authorization"] == "Bearer model-key" and headers["x-queve-ticket"] == "signed-ticket"


QUEUE = {"url": "http://door:8000/llm-chat/v1", "headers": {"X-Queve-Ticket": "signed-ticket"},
         "model": "llm-chat"}


def _form_fields(body: bytes):
    """The fields of a multipart form, as (name, value)."""
    import re
    for name, value in re.findall(rb'name="([^"]+)"\r\n\r\n(.*?)\r\n--', body, re.S):
        yield name.decode(), value.decode()


def test_a_pdf_also_brings_where_each_text_is(tmp_path):
    seen = {}
    document = {
        "pages": {"1": {"page_no": 1, "size": {"width": 600, "height": 800}}},
        "texts": [{"text": "Artículo 1", "prov": [{"page_no": 1, "bbox": {"l": 50, "t": 750, "r": 200, "b": 730,
                                                                             "coord_origin": "BOTTOMLEFT"}}]},
                  {"text": "", "prov": [{"page_no": 1, "bbox": {"l": 0, "t": 0, "r": 1, "b": 1}}]}],
        "tables": [{"prov": [{"page_no": 1}], "data": {"table_cells": [
            {"text": "Plazo", "bbox": {"l": 60, "t": 100, "r": 120, "b": 120, "coord_origin": "TOPLEFT"}}]}}],
    }

    def answer(request: httpx.Request):
        seen["body"] = request.content
        return httpx.Response(200, json={"document": {"md_content": "# Artículo 1", "json_content": document},
                                         "status": "success", "errors": []})

    out, _ = handlers.HANDLERS["document.convert"](context(tmp_path, httpx.MockTransport(answer),
                                                            {"filename": "document.pdf", "layout": True}))
    assert b'name="to_formats"\r\n\r\njson' in seen["body"]
    data = json.loads(out.read_text())
    assert data["layout"] == {"pages": {"1": [600.0, 800.0]},
                              "items": [["Artículo 1", 1, 50.0, 50.0, 200.0, 70.0], ["Plazo", 1, 60.0, 100.0, 120.0, 120.0]]}


def test_the_elements_of_the_conversion_in_the_order_of_reading(tmp_path):
    seen = {}
    bottom = {"coord_origin": "BOTTOMLEFT"}
    document = {
        "pages": {"1": {"page_no": 1, "size": {"width": 600, "height": 800}}},
        "body": {"children": [{"$ref": "#/texts/0"}, {"$ref": "#/groups/0"}, {"$ref": "#/tables/0"},
                              {"$ref": "#/pictures/0"}]},
        "groups": [{"children": [{"$ref": "#/texts/2"}, {"$ref": "#/texts/1"}]}],
        "texts": [{"label": "section_header", "text": "Artículo 1",
                   "prov": [{"page_no": 1, "bbox": {"l": 50, "t": 750, "r": 200, "b": 730, **bottom}}]},
                  {"label": "list_item", "text": "Segundo", "prov": []},
                  {"label": "list_item", "text": "Primero", "prov": []},
                  {"label": "page_footer", "text": "Página 1", "content_layer": "furniture", "prov": []}],
        "tables": [{"label": "table", "prov": [{"page_no": 1, "bbox": {"l": 60, "t": 400, "r": 500, "b": 300, **bottom}}],
                    "data": {"table_cells": [{"text": "Plazo"}, {"text": "Junio"}]}}],
        "pictures": [{"label": "picture", "prov": [{"page_no": 1, "bbox": {"l": 0, "t": 100, "r": 50, "b": 0, **bottom}}]},
                     {"label": "picture", "prov": []}],
    }

    def answer(request: httpx.Request):
        seen["body"] = request.content
        return httpx.Response(200, json={"document": {"md_content": "# Artículo 1", "json_content": document},
                                         "status": "success", "errors": []})

    out, _ = handlers.HANDLERS["document.convert"](context(tmp_path, httpx.MockTransport(answer),
                                                            {"filename": "document.docx", "elements": True}))
    assert b'name="to_formats"\r\n\r\njson' in seen["body"]
    data = json.loads(out.read_text())
    assert "layout" not in data
    assert data["elements"] == {"pages": {"1": [600.0, 800.0]}, "items": [
        {"ref": "texts-0", "label": "section_header", "text": "Artículo 1", "page": 1, "box": [50.0, 50.0, 200.0, 70.0]},
        {"ref": "texts-2", "label": "list_item", "text": "Primero"},
        {"ref": "texts-1", "label": "list_item", "text": "Segundo"},
        {"ref": "tables-0", "label": "table", "text": "Plazo Junio", "page": 1, "box": [60.0, 400.0, 500.0, 500.0]},
        {"ref": "pictures-0", "label": "picture", "text": "", "page": 1, "box": [0.0, 700.0, 50.0, 800.0]}]}


def test_a_document_of_a_batch_with_its_reading_figures_and_stretch(tmp_path):
    seen = {}

    def answer(request: httpx.Request):
        seen["body"] = request.content
        return httpx.Response(200, json={"document": {"md_content": "# T <!-- page-break --> dos",
                                                      "json_content": {"pages": {"30": {}, "31": {}}}},
                                         "status": "success", "errors": []})

    out, usage = handlers.HANDLERS["documents.pages"](context(tmp_path, httpx.MockTransport(answer), {
        "filename": "a.pdf", "reading": "full", "figures": "extract", "page_range": [30, 31], "elements": True}))
    body = seen["body"]
    assert b'name="do_formula_enrichment"\r\n\r\ntrue' in body and b'name="include_images"\r\n\r\ntrue' in body
    assert b'name="image_export_mode"\r\n\r\nembedded' in body
    assert body.count(b'name="page_range"') == 2 and b'\r\n\r\n30\r\n' in body and b'\r\n\r\n31\r\n' in body
    assert usage["pages"] == 2 and json.loads(out.read_text())["markdown"].startswith("# T")
    out, usage = handlers.HANDLERS["documents.pages"](context(tmp_path, httpx.MockTransport(answer),
                                                              {"filename": "a.pdf", "reading": "fast"}))
    assert b"do_formula_enrichment" not in seen["body"] and b'name="include_images"\r\n\r\nfalse' in seen["body"]


def test_without_the_model_of_the_formulas_the_full_reading_falls_back_to_the_fast_one(tmp_path):
    asked = []

    def answer(request: httpx.Request):
        full = b"do_formula_enrichment" in request.content
        asked.append(full)
        if full:
            return httpx.Response(404, json={"detail": "Task result not found."})
        return httpx.Response(200, json={"document": {"md_content": "# T"}, "status": "success", "errors": []})

    out, usage = handlers.HANDLERS["documents.pages"](context(tmp_path, httpx.MockTransport(answer),
                                                              {"filename": "a.pdf", "reading": "full"}))
    assert asked == [True, False] and usage["reading"] == "fast"
    assert json.loads(out.read_text())["fallback"].startswith("La lectura completa no ha estado disponible")


def test_a_full_reading_that_takes_too_long_is_the_fast_one_and_not_tried_again(tmp_path):
    asked = []

    def answer(request: httpx.Request):
        asked.append(b"do_formula_enrichment" in request.content)
        if asked[-1]:
            raise httpx.ReadTimeout("the formulas take too long")
        return httpx.Response(200, json={"document": {"md_content": "# T"}, "status": "success", "errors": []})

    out, usage = handlers.HANDLERS["documents.pages"](context(tmp_path, httpx.MockTransport(answer), {"filename": "a.pdf", "reading": "full"}))
    assert asked == [True, False] and usage["reading"] == "fast" and "fallback" in json.loads(out.read_text())


def render_context(tmp_path, transport, params, content=b"<html>x</html>"):
    source = tmp_path / "input"
    source.write_bytes(content)
    return handlers.Context(part={"id": 2, "params": params}, input=source,
                            slot={"url": "http://pdf-render:3000", "server": "gotenberg"}, work=tmp_path,
                            models=httpx.Client(transport=transport))


def test_render_an_office_document_or_a_page_to_pdf(tmp_path):
    seen = []

    def answer(request: httpx.Request):
        seen.append((str(request.url), request.content))
        return httpx.Response(200, content=b"%PDF-1.7 fake")

    out, usage = handlers.HANDLERS["document.render"](render_context(tmp_path, httpx.MockTransport(answer), {
        "engine": "libreoffice", "filename": "document.docx"}))
    assert out.read_bytes().startswith(b"%PDF") and usage["bytes"] == 13
    assert seen[0][0] == "http://pdf-render:3000/forms/libreoffice/convert" and b"document.docx" in seen[0][1]
    handlers.HANDLERS["document.render"](render_context(tmp_path, httpx.MockTransport(answer), {"engine": "chromium"}))
    assert seen[1][0] == "http://pdf-render:3000/forms/chromium/convert/html"
    assert b'filename="index.html"' in seen[1][1] and b"preferCssPageSize" in seen[1][1]


def test_a_rejected_render_is_permanent(tmp_path):
    transport = httpx.MockTransport(lambda r: httpx.Response(400, text="bad document"))
    with pytest.raises(handlers.Permanent):
        handlers.HANDLERS["document.render"](render_context(tmp_path, transport, {"engine": "libreoffice"}))
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=b"<html>not a pdf"))
    with pytest.raises(handlers.Permanent):
        handlers.HANDLERS["document.render"](render_context(tmp_path, transport, {"engine": "chromium"}))
    with pytest.raises(handlers.Permanent):
        handlers.HANDLERS["document.render"](render_context(tmp_path, transport, {"engine": "other"}))


# -- The full reading with the OCR service ---------------------------------------------------------------------

OCR_ANSWER = {"engine": "paddleocr-vl", "model": "PaddleOCR-VL (v1.8)", "seconds": 2.5,
              "pages": {"3": [595.0, 842.0], "4": [595.0, 842.0]},
              "markdown": "# Título\n\nSea $x$.\n\n$$\nE=mc^2\n$$<!-- page-break -->| a | b |\n|---|---|\n| 1 | 2 |",
              "blocks": [{"page": 3, "kind": "title", "content": "Título", "box": [56, 50, 539, 80]},
                         {"page": 3, "kind": "text", "content": "Sea $x$.", "box": [56, 90, 539, 120]},
                         {"page": 3, "kind": "formula", "content": "E=mc^2", "box": [150, 200, 450, 230]},
                         {"page": 4, "kind": "table", "content": "<table><tr><td>1</td></tr></table>", "box": [56, 60, 539, 300]},
                         {"page": 4, "kind": "picture", "content": "", "box": [56, 320, 539, 600]}]}


def _ocr_context(tmp_path, transport, params):
    source = tmp_path / "input"
    source.write_bytes(b"%PDF-1.4 fake")
    return handlers.Context(part={"id": 9, "params": params}, input=source,
                            slot={"name": "ocr", "server": "ocr", "url": "http://ocr:8000"}, work=tmp_path,
                            models=httpx.Client(transport=transport))


def test_the_full_reading_with_the_ocr_service(tmp_path):
    seen = {}

    def answer(request: httpx.Request):
        seen["url"], seen["type"], seen["body"] = str(request.url), request.headers["content-type"], request.content
        return httpx.Response(200, json=OCR_ANSWER)

    ctx = _ocr_context(tmp_path, httpx.MockTransport(answer), {"filename": "document.pdf", "reading": "full",
                       "page_range": [3, 4], "figures": "extract", "elements": True, "layout": True})
    out, usage = handlers.HANDLERS["documents.pages"](ctx)
    data = json.loads(out.read_text())
    assert seen["url"] == "http://ocr:8000/v1/read?pages=3-4&figures=1" and seen["type"] == "application/pdf"
    assert data["converter"] == "paddleocr-vl" and "$$\nE=mc^2\n$$" in data["markdown"]
    assert usage == {"characters": len(OCR_ANSWER["markdown"]), "pages": 2, "engine": "paddleocr-vl"}
    refs = [(i["ref"], i["label"], i["page"]) for i in data["elements"]["items"]]
    assert refs == [("texts-0", "title", 3), ("texts-1", "text", 3), ("texts-2", "formula", 3), ("tables-0", "table", 4),
                    ("pictures-0", "picture", 4)]
    assert data["elements"]["pages"]["4"] == [595.0, 842.0]
    assert ["Sea x .", 3, 56, 90, 539, 120] in data["layout"]["items"] and len(data["layout"]["items"]) == 4


def test_the_ocr_service_failing_falls_back_to_the_fast_reading(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCLING_URL", "http://docling:5001")
    asked = []

    def answer(request: httpx.Request):
        asked.append(request.url.host)
        if request.url.host == "ocr":
            return httpx.Response(502, json={"error": {"message": "the engine could not read the document"}})
        return httpx.Response(200, json={"document": {"md_content": "# T\n\ntexto"}, "status": "success", "errors": []})

    ctx = _ocr_context(tmp_path, httpx.MockTransport(answer), {"filename": "document.pdf", "reading": "full"})
    out, usage = handlers.HANDLERS["documents.pages"](ctx)
    data = json.loads(out.read_text())
    assert asked == ["ocr", "docling"] and usage["reading"] == "fast"
    assert "servicio de OCR" in data["fallback"] and data["fallback"] in data["errors"]

    def down(request: httpx.Request):
        if request.url.host == "ocr":
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json={"document": {"md_content": "# T\n\ntexto"}, "status": "success", "errors": []})

    ctx = _ocr_context(tmp_path, httpx.MockTransport(down), {"filename": "document.pdf", "reading": "full"})
    out, usage = handlers.HANDLERS["document.convert"](ctx)
    assert usage["reading"] == "fast" and json.loads(out.read_text())["fallback"]


def test_the_figures_that_the_ocr_service_cuts_are_described(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_CHAT_URL", "http://llm-chat:8000/v1")
    figure = "data:image/png;base64,iVBORw0KGgo="
    answer_ocr = {**OCR_ANSWER, "markdown": f"# T\n\n![Figura]({figure})\n\nTexto.\n\n![Figura]({figure})"}
    asked = []

    def answer(request: httpx.Request):
        if request.url.host == "ocr":
            return httpx.Response(200, json=answer_ocr)
        body = json.loads(request.content)
        asked.append(body)
        if len(asked) == 2:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json={"choices": [{"message": {"content": "Un gráfico de barras\ncon dos series."}}]})

    ctx = _ocr_context(tmp_path, httpx.MockTransport(answer), {"filename": "document.pdf", "reading": "full",
                       "figures": "describe", "describe_figures": True, "figures_model": "llm-chat"})
    out, usage = handlers.HANDLERS["documents.pages"](ctx)
    data = json.loads(out.read_text())
    assert asked[0]["model"] == "llm-chat" and asked[0]["messages"][0]["content"][1]["image_url"]["url"] == figure
    assert f"![Figura]({figure})\n\nDescripción de la figura: Un gráfico de barras con dos series." in data["markdown"]
    assert data["markdown"].count("Descripción de la figura") == 1 and usage["images"] == 1
    assert data["errors"] == ["No se ha podido describir la figura 2."]
    # With the admission queue in front of that model, through it and in deferred mode.
    seen = []
    queued = httpx.MockTransport(lambda r: (seen.append(r), httpx.Response(200, json=answer_ocr)
                                            if r.url.host == "ocr" else
                                            httpx.Response(200, json={"choices": [{"message": {"content": "Un mapa."}}]}))[1])
    ctx_queue = _ocr_context(tmp_path, queued, {"filename": "document.pdf", "reading": "full", "figures": "describe",
                                                "describe_figures": True, "figures_model": "llm-chat"})
    ctx_queue.part["figures_queue"] = QUEUE
    handlers.HANDLERS["documents.pages"](ctx_queue)
    to_model = [r for r in seen if r.url.host != "ocr"]
    assert len(to_model) == 2 and all(str(r.url) == "http://door:8000/llm-chat/v1/chat/completions"
                                      and r.headers["x-queve-ticket"] == "signed-ticket" for r in to_model)
    # Without its server, or without asking for it, nothing is described.
    monkeypatch.delenv("LLM_CHAT_URL")
    out, usage = handlers.HANDLERS["documents.pages"](ctx)
    assert "Descripción" not in json.loads(out.read_text())["markdown"] and usage["images"] == 0


# -- What is charged (executor/convert.py, priced) -------------------------------------------------------------------

BATCH = {"fast": "documents-fast", "full": "documents-full"}           # «Documentos» and the public conversion
EXPERTS = {"ocr": "documents-full", "figures": "documents-fast"}       # the experts: docling's reading is free


@pytest.mark.parametrize("prices, reading, by_ocr, usage, price, billed", [
    (BATCH, "fast", False, {"pages": 3, "images": 2}, "documents-fast", 3),
    (BATCH, "full", False, {"pages": 3}, "documents-full", 3),                 # docling with its formulas
    (BATCH, "full", True, {"pages": 3, "images": 1}, "documents-full", 3),     # the OCR service
    (BATCH, "full", False, {"pages": 3, "reading": "fast"}, "documents-fast", 3),   # fell back to the fast one
    (EXPERTS, "full", True, {"pages": 3}, "documents-full", 3),
    (EXPERTS, "full", False, {"pages": 3, "reading": "fast"}, None, 0),        # the OCR fell back: docling, free
    (EXPERTS, "fast", False, {"pages": 3, "images": 2}, "documents-fast", 0),  # only its figures
    (EXPERTS, "fast", False, {"pages": 3}, None, 0),
    ({}, "full", True, {"pages": 3}, None, 0),                                 # no prices: nothing charged
])
def test_what_a_part_is_charged_is_measured_here(prices, reading, by_ocr, usage, price, billed):
    found = documents.priced({"reading": reading, "prices": prices}, usage, by_ocr=by_ocr)
    assert found.get("price") == price and found.get("billed_pages", 0) == billed
    assert {k: v for k, v in found.items() if k not in ("price", "billed_pages")} == usage


def test_the_handlers_write_the_price_of_what_they_read(tmp_path):
    def answer(request: httpx.Request):
        return httpx.Response(200, json={"document": {"md_content": "# T <!-- page-break --> dos"},
                                         "status": "success", "errors": []})

    _, usage = handlers.HANDLERS["documents.pages"](context(tmp_path, httpx.MockTransport(answer), {
        "filename": "a.pdf", "reading": "fast", "prices": BATCH}))
    assert usage["price"] == "documents-fast" and usage["billed_pages"] == 2
    _, usage = handlers.HANDLERS["document.convert"](context(tmp_path, httpx.MockTransport(answer), {
        "filename": "a.pdf", "reading": "fast", "prices": EXPERTS}))
    assert "price" not in usage

    def ocr(request: httpx.Request):
        return httpx.Response(200, json=OCR_ANSWER)

    _, usage = handlers.HANDLERS["document.convert"](_ocr_context(tmp_path, httpx.MockTransport(ocr), {
        "filename": "document.pdf", "reading": "full", "prices": EXPERTS}))
    assert usage["price"] == "documents-full" and usage["billed_pages"] == 2


def titled(top: int, label: str = "section_header") -> tuple[str, dict]:
    def item(label, text, above):
        return {"label": label, "text": text, "prov": [{"page_no": 1, "bbox": {"l": 50, "r": 500, "t": above, "b": above - 12}}]}
    return "## 2.1 Medidas\n\nTexto.\n\n## Tema 2\n\n## 2.2 Entrega\n\nFin.\n", {
        "pages": {"1": {"page_no": 1, "size": {"width": 600, "height": 800}}},
        "texts": [item("section_header", "2.1 Medidas", 700), item("text", "Texto.", 680), item(label, "Tema 2", top),
                  item("section_header", "2.2 Entrega", 300)],
        "body": {"children": [{"$ref": f"#/texts/{n}"} for n in range(4)]}}


def test_the_title_that_is_above_everything_goes_first():
    md, document = titled(760)
    assert documents.first_title(md, document) == "## Tema 2\n\n## 2.1 Medidas\n\nTexto.\n\n## 2.2 Entrega\n\nFin.\n"
    assert [i["text"] for i in documents.elements(document)["items"]] == ["Tema 2", "2.1 Medidas", "Texto.", "2.2 Entrega"]


@pytest.mark.parametrize("top, label", [(500, "section_header"), (705, "section_header"), (760, "text")])
def test_any_other_order_is_that_of_docling(top, label):
    """In its place, at the height of another thing (two columns), or a line that is not a title."""
    md, document = titled(top, label)
    assert documents.first_title(md, document) == md
