"""The conversion of the documents (docs/design/documents.md, 4; docs/design/conversion.md), the executor of the service
of low level «conversion» over queve_common.executors. In queve, the image of the executor of the documents
(exec-documents, worker/Dockerfile) brings it as executors.conversion; its tests, alone (gpu-services/conversion/tests).

- "document.convert" sends the file to docling-serve (the slot "docling" of the worker of the
  services VM) and returns the Markdown, with the pages separated by a placeholder that the
  library turns into page marks. For a PDF it also returns where each element of the text is
  (the provenance of docling: page and box), with which the library places the fragments of a
  scanned PDF, which has no text layer.
- "document.render" makes the PDF that the viewer shows (the slot "pdf-render", Gotenberg): an
  office document with LibreOffice, or the page that the portal composes from the converted
  text, with Chromium.
- "documents.pages" converts a document of a batch of the AI service «Documentos», or a stretch of its pages
  (docs/design/documents-service.md, 9.2): the fast reading, or the full one (with the OCR service when the part
  goes to its slot, docs/design/ocr.md; if not, docling with its stage of formulas), and the figures; with the
  elements of the conversion and the pages it read.

Both measure what is charged (`priced`): the model of the price of what they did and the pages and figures charged,
with the prices that the part brings.

The summary and the reading card (documents.ai) and the Word and the LaTeX (documents.formats) of «Documentos» are
steps of the service documents (services/documents/executor). A worker without the slots of these never gets their parts.
"""

from __future__ import annotations

import json
import os
import re

import httpx
from queve_common.documents import PAGE_BREAK

from queve_common.executors import Context, Permanent, handler
from queve_common.texts import texts_of

from . import pages
from .figures import FIGURE_PROMPT, FIGURES_AREA, FIGURES_TOKENS  # noqa: F401 - also for the OCR reading
from . import figures as figure_text, listings
from .boxes import page_sizes, top_left

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


# Where the description of figures goes: the model server, as every deferred part (not the gateway), or the
# admission queue of the door when the part says so (figures_queue, with its ticket and the name of the model there).
FIGURES_UNKNOWN = later("The figures have not been described: this worker does not know where the model «{model}» is.")
# The variables of the servers of the models of the chat and of the reasoning (compose.yaml), for a worker without a
# slot for them.
MODEL_URLS = {"llm-chat": "LLM_CHAT_URL", "llm-reasoning": "LLM_REASONING_URL"}


def model_server(ctx: Context, model: str) -> str:
    """The address of a server of a model: that of a slot of this worker for that resource (the worker of the services
    VM has one for each model of the catalog of compute, docs/design/software-architecture.md, 2.3), or the variable
    of its server."""
    found = next((s["url"] for s in ctx.slots.values() if s.get("resource") == model and s.get("url")), "")
    return found or (os.environ.get(MODEL_URLS[model], "") if model in MODEL_URLS else "")


def figures_endpoint(ctx: Context, model: str = "") -> tuple[str, dict] | None:
    """The address and the headers for describing the figures with the model of the part (figures_model): its
    admission queue in the door, with the ticket of the part, when the service has one (the part brings figures_queue, from
    the jobs service), or its server; None if this worker has neither (docs/design/ocr.md, 4)."""
    model = model or ctx.params.get("figures_model") or ""
    queue = ctx.part.get("figures_queue") or {}
    url = queue.get("url") or model_server(ctx, model)
    if not url:
        return None
    key = ctx.models_key or os.environ.get("MODEL_SERVERS_KEY", "")
    # A server without a key takes no header: an empty one is not valid.
    headers = {**({"Authorization": f"Bearer {key}"} if key else {}), **(queue.get("headers") or {})}
    return url.rstrip("/") + "/chat/completions", headers


def options(ctx: Context) -> dict:
    formats = ["md", "json"] if ctx.params.get("layout") or ctx.params.get("elements") else ["md"]
    data = {"to_formats": formats, "image_export_mode": "placeholder", "md_page_break_placeholder": PAGE_BREAK,
            "do_ocr": "true", "abort_on_error": "false", "include_images": "false"}
    if ctx.params.get("reading") == "full":
        data["do_formula_enrichment"] = "true"          # the formulas in LaTeX: slower
    if ctx.params.get("figures") in ("extract", "describe"):
        data["include_images"], data["image_export_mode"] = "true", "embedded"
    if ctx.params.get("page_range"):
        first, last = ctx.params["page_range"]
        data["page_range"] = [str(first), str(last)]
    if ctx.params.get("describe_figures") and figures_endpoint(ctx) is not None:
        # This service describes them (executor/figures.py): docling gives the images, the pages and where each
        # text is.
        data.update({"include_images": "true", "image_export_mode": "embedded", "include_page_images": "true",
                     "images_scale": "2", "to_formats": ["md", "json"]})
    if ctx.params.get("pages_model") and ctx.params.get("scanned_pages"):       # a model reads them: pages.py
        data.update({"include_page_images": "true", "images_scale": "2", "to_formats": ["md", "json"]})
        first, last = ctx.params.get("page_range") or (1, ctx.part.get("units") or 0)
        if set(range(first, last + 1)) <= set(ctx.params["scanned_pages"]):
            data.pop("do_formula_enrichment", None)     # slow, and for nothing: the model also reads the formulas
    return data


def priced(params: dict, usage: dict, *, by_ocr: bool) -> dict:
    """What a part is charged, measured here (docs/service-development-guide.md, 13.4): the model of its price in
    `usage.price` and the pages charged in `usage.billed_pages` (the figures described are `usage.images`), so that the
    rules of cost of whoever ordered it are only paths. Its prices come in the part (`params.prices`, from whoever
    orders it, who knows its price list): the model of the price of each reading, `fast`, `full` or `ocr` (the full
    reading done by the OCR service; without it, that of `full`), and `figures`, that of the figures described when
    the reading itself is not charged. Nothing charged: no `price`."""
    prices = params.get("prices") or {}
    reading = usage.get("reading") or params.get("reading") or "fast"
    keys = (["ocr"] if by_ocr and reading != "fast" else []) + [reading]
    key = next((k for k in keys if prices.get(k)), None)
    if key:
        return {**usage, "price": prices[key], "billed_pages": usage.get("pages", 0)}
    if usage.get("images") and prices.get("figures"):
        return {**usage, "price": prices["figures"], "billed_pages": 0}
    return usage


def _priced(ctx: Context, found):
    out, usage = found
    by_ocr = ctx.slot.get("server") == "ocr" and usage.get("reading") != "fast"
    return out, priced(ctx.params, usage, by_ocr=by_ocr)


@handler("document.convert")
def document_convert(ctx: Context):
    """The conversion of a document of an expert: with docling, or the full reading with the OCR service when the
    part goes to its slot (a PDF with formulas, many figures or scanned pages, with FEATURE_OCR)."""
    if ctx.slot.get("server") == "ocr":
        return _priced(ctx, _read_or_fall_back(ctx))
    return _priced(ctx, _convert(ctx))


FALLBACK = later("The full reading was not available: it was read with the fast one, without converting the formulas.")


@handler("documents.pages")
def documents_pages(ctx: Context):
    """The full reading: with the OCR service when the part goes to its slot, or with docling and its stage of
    formulas. If it fails, the fast one, said."""
    return _priced(ctx, _pages(ctx))


def _pages(ctx: Context):
    if ctx.params.get("reading") != "full":
        return _convert(ctx)
    if ctx.slot.get("server") == "ocr":
        return _read_or_fall_back(ctx)
    try:
        return _convert(ctx)
    except (Permanent, httpx.HTTPStatusError, httpx.ReadTimeout):       # too many formulas for its time: trying again takes as long
        return _fast(ctx, ctx.slot, t(FALLBACK))


def _fast(ctx: Context, slot: dict, why: str):
    """The fast reading of docling instead of the full one that failed, said in the result and in the usage."""
    fast = Context(part={**ctx.part, "params": {**ctx.params, "reading": "fast"}}, input=ctx.input, slot=slot,
                   work=ctx.work, models=ctx.models, vllm_priority=ctx.vllm_priority, cancelled=ctx.cancelled,
                   slots=ctx.slots, models_key=ctx.models_key)
    out, usage = _convert(fast)
    result = json.loads(out.read_text(encoding="utf-8"))
    out.write_text(json.dumps({**result, "fallback": why, "errors": [*(result.get("errors") or []), why]},
                              ensure_ascii=False), encoding="utf-8")
    return out, {**usage, "reading": "fast"}


OCR_FALLBACK = later("The full reading (the OCR service) was not available: it was read with the fast one, without converting the "
                      "formulas.")
OCR_TYPES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}
# The kinds of the OCR service as the elements of a conversion name them (as docling does).
OCR_GROUPS = {"table": "tables", "picture": "pictures"}


def _read_or_fall_back(ctx: Context):
    """The OCR service, and docling's fast reading if it cannot read (the service down, or its engine failing)."""
    try:
        return _read(ctx)
    except (Permanent, httpx.HTTPStatusError, httpx.TransportError):
        docling = {"name": "docling", "server": "docling", "url": os.environ.get("DOCLING_URL", "http://docling:5001")}
        return _fast(ctx, docling, t(OCR_FALLBACK))


def plain(content: str) -> str:
    """The text of a block of the OCR service, without HTML nor Markdown marks (to find it in the PDF)."""
    text = re.sub(r"<[^>]+>", " ", content or "")
    return " ".join(text.replace("$", " ").replace("|", " ").split())


def _read(ctx: Context):
    """The full reading of a document with the OCR service (docs/design/ocr.md, 3): its Markdown, with the formulas
    in LaTeX and, if they are asked for, the figures; and its blocks as the elements and the layout of a conversion,
    with their pages and their boxes."""
    name = ctx.params.get("filename") or "document.pdf"
    query = {}
    if ctx.params.get("page_range"):
        first, last = ctx.params["page_range"]
        query["pages"] = f"{first}-{last}"
    if ctx.params.get("figures") in ("extract", "describe") or ctx.params.get("describe_figures"):
        query["figures"] = "1"
    r = ctx.models.post(f"{ctx.slot['url'].rstrip('/')}/v1/read", params=query, content=ctx.input.read_bytes(),
                        headers={"Content-Type": OCR_TYPES.get(name.rsplit(".", 1)[-1].lower(), "application/pdf")})
    if r.status_code in (400, 413):
        raise Permanent(f"the OCR service rejected the document: {r.status_code} {r.text[:300]}")
    r.raise_for_status()
    body = r.json()
    md = body.get("markdown") or ""
    if not md.strip():
        raise Permanent("the OCR service read nothing")
    md = false_headings(md)
    errors: list[str] = []
    described = 0
    if ctx.params.get("describe_figures"):
        md, described = describe_figures(ctx, md, errors)
    result = {"markdown": md, "status": "success", "errors": errors, "seconds": body.get("seconds"),
              "converter": body.get("engine") or "ocr", "model": body.get("model")}
    pages = {str(k): v for k, v in (body.get("pages") or {}).items()}
    blocks = [b for b in body.get("blocks") or [] if b.get("kind") != "formula_number"]
    if ctx.params.get("layout"):
        result["layout"] = {"pages": pages, "items": [[plain(b["content"]), b["page"], *b["box"]] for b in blocks
                                                      if plain(b.get("content")) and b.get("kind") != "picture"]}
    if ctx.params.get("elements"):
        counts: dict[str, int] = {}
        items = []
        for b in blocks:
            group = OCR_GROUPS.get(b.get("kind"), "texts")
            ref = f"{group}-{counts.get(group, 0)}"
            counts[group] = counts.get(group, 0) + 1
            items.append({"ref": ref, "label": b.get("kind") or "text", "text": plain(b.get("content")),
                          "page": b["page"], "box": b["box"]})
        result["elements"] = {"pages": pages, "items": items}
    out = ctx.output("conversion.json")
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    usage = {"characters": len(md), "pages": len(pages), "engine": result["converter"]}
    if ctx.params.get("describe_figures"):
        usage["images"] = described          # each description is charged, as with docling
    return out, usage


FIGURE = re.compile(r"!\[[^\]]*\]\((data:image/[a-z]+;base64,[A-Za-z0-9+/=]+)\)")


def describe_figures(ctx: Context, md: str, errors: list[str]) -> tuple[str, int]:
    """The figures that the OCR service cut, described by the model of the figures (that of the chat, on its server,
    as docling does in its reading; docs/design/ocr.md, 4): the description goes under each image, so that the search
    and the models that only read text know what it shows. A figure that cannot be described stays without it, and
    the conversion says so. Returns the Markdown and how many were described."""
    model = ctx.params.get("figures_model") or ""
    endpoint = figures_endpoint(ctx)
    if endpoint is None:
        errors.append(t(FIGURES_UNKNOWN).format(model=model))
        return md, 0
    url, headers = endpoint
    found, out, last = 0, [], 0
    for n, match in enumerate(FIGURE.finditer(md), start=1):
        out.append(md[last:match.end()])
        last = match.end()
        try:
            r = ctx.models.post(url, timeout=180, headers=headers, json={
                "model": model, "max_tokens": FIGURES_TOKENS, "temperature": 0,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "user", "content": [{"type": "text", "text": FIGURE_PROMPT},
                                                          {"type": "image_url", "image_url": {"url": match.group(1)}}]}]})
            r.raise_for_status()
            text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            text = ""
        if text:
            out.append(f"\n\nDescripción de la figura: {' '.join(text.split())}")
            found += 1
        else:
            errors.append(t("The figure {0} could not be described.", n))
    out.append(md[last:])
    return "".join(out), found


# Headings that are not: a link (something to follow, not the title of what comes after) or a label that ends in a
# colon («Otros:», «Recuerda:»: it introduces what follows, it does not name it). docling takes short lines in bold
# for headings, and in web pages printed to PDF they split what goes together (docs/design/conversion.md, 3).
FALSE_HEADING = re.compile(r"^#{1,6}[ \t]+(?P<text>\[[^\]\n]+\]\([^)\n]+\)|[^\n]*:)[ \t]*$", re.M)


def false_headings(md: str) -> str:
    """The Markdown with the headings that are a link or a label as text."""
    return FALSE_HEADING.sub(lambda m: m["text"], md)


def first_title(md: str, document: dict) -> str:
    """The Markdown, and the order of its document, with the title that is above everything on the first page before everything: docling
    may read it after what has a figure or a table, and then it names another section."""
    pages, top = page_sizes(document), []
    for name in ("texts", "tables", "pictures"):
        for n, item in enumerate(document.get(name) or []):
            prov = (item.get("prov") or [{}])[0]
            if prov.get("page_no") == 1 and prov.get("bbox") and (item.get("content_layer") or "body") == "body":
                _, (_, above, _, below) = top_left(pages, prov)
                top.append((above, below, f"#/{name}/{n}", item))
    top.sort(key=lambda found: found[0])
    if len(top) < 2 or top[0][3].get("label") not in ("title", "section_header") or top[0][1] > top[1][0]:
        return md
    lines = list(re.finditer(r"^#{1,6} " + re.escape(str(top[0][3].get("text"))) + r"[ \t]*\n?", md, re.M))
    if len(lines) != 1 or not md[:lines[0].start()].strip():
        return md
    children = (document.get("body") or {}).get("children") or []
    children.sort(key=lambda child: child.get("$ref") != top[0][2])
    return f"{lines[0][0].strip()}\n\n{md[:lines[0].start()].strip()}\n\n{md[lines[0].end():].lstrip()}"


def _convert(ctx: Context):
    body = _docling(ctx, options(ctx))
    if (ctx.params.get("filename") or "document.pdf").endswith(".pdf"):
        def undecoded(found: dict) -> bool:
            return pages.undecoded(ctx.input, (found.get("document") or {}).get("md_content") or "", ctx.params.get("page_range"))

        if undecoded(body) and not undecoded(other := _docling(ctx, {**options(ctx), "pdf_backend": "pypdfium2"})):
            body = other
    status = body.get("status", "")
    md = (body.get("document") or {}).get("md_content") or ""
    errors = [str(e.get("error_message", e)) if isinstance(e, dict) else str(e) for e in body.get("errors") or []]
    document = (body.get("document") or {}).get("json_content") or {}
    read: dict[int, str] = {}
    if status != "failure" and ctx.params.get("pages_model"):
        md, read = pages.read(ctx, figures_endpoint(ctx, ctx.params["pages_model"]), md, document, errors)
    if status == "failure" or not md.strip():
        raise Permanent("docling could not convert the document: " + ("; ".join(errors)[:300] or status or "empty"))
    md = false_headings(md)
    md = first_title(listings.titles_above(listings.keep_shape(ctx.input, md, document), document), document)
    count = 0
    if ctx.params.get("describe_figures"):
        endpoint = figures_endpoint(ctx)
        if endpoint is None:
            errors.append(t(FIGURES_UNKNOWN).format(model=ctx.params.get("figures_model") or ""))
        else:
            keep = ctx.params.get("figures") in ("extract", "describe")
            md, count = figure_text.describe(ctx, endpoint, md, document, keep, errors)
    result = {"markdown": md, "status": status, "errors": errors, "seconds": body.get("processing_time")}
    if ctx.params.get("layout"):
        result["layout"] = layout((body.get("document") or {}).get("json_content") or {})
    if ctx.params.get("elements"):
        result["elements"] = elements((body.get("document") or {}).get("json_content") or {})
    pages.replaced(result, read)
    out = ctx.output("conversion.json")
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    # The pages read: those of its structured document or, without it, its page breaks.
    usage = {"characters": len(md), "pages": len(document.get("pages") or {}) or md.count(PAGE_BREAK) + 1}
    if ctx.params.get("describe_figures"):
        usage["images"] = count                        # each description is charged
    return out, usage


def _docling(ctx: Context, asked: dict) -> dict:
    name = ctx.params.get("filename") or "document.pdf"
    with ctx.input.open("rb") as f:
        r = ctx.models.post(f"{ctx.slot['url'].rstrip('/')}/v1/convert/file", data=asked,
                            files={"files": (name, f, "application/octet-stream")})
    if r.status_code in (400, 415, 422):
        raise Permanent(f"docling rejected the document: {r.status_code} {r.text[:300]}")
    r.raise_for_status()
    return r.json()


def elements(document: dict) -> dict:
    """The elements of a DoclingDocument in the order of reading, to cite one of them (docs/design/documents.md,
    4.6): {"pages": {page: [width, height]}, "items": [{"ref": "texts-3", "label": "section_header", "text":
    "...", "page": 1, "box": [left, top, right, bottom]}, ...]}, the box in points from the top left corner of
    the page. Without a page and a box where docling does not give them (a Word document has no pages). A table
    brings the text of its cells; a picture, none."""
    pages = page_sizes(document)

    def node(ref: str) -> tuple[str, int, dict] | None:
        parts = ref.lstrip("#/").split("/")
        if len(parts) != 2 or not parts[1].isdigit():
            return None
        group, index = parts[0], int(parts[1])
        items = document.get(group) or []
        return (group, index, items[index]) if index < len(items) else None

    items, seen = [], set()

    def add(group: str, index: int, item: dict) -> None:
        if (group, index) in seen or group not in ("texts", "tables", "pictures"):
            return
        seen.add((group, index))
        if group == "tables":
            cells = (item.get("data") or {}).get("table_cells") or []
            text = " ".join(c.get("text", "") for c in cells if c.get("text"))
        else:
            text = item.get("text") or ""
        found = {"ref": f"{group}-{index}", "label": item.get("label") or "", "text": text}
        prov = (item.get("prov") or [{}])[0]
        if prov.get("page_no") and prov.get("bbox"):
            found["page"], found["box"] = top_left(pages, prov)
        if text or "box" in found:
            items.append(found)

    def walk(parent: dict) -> None:
        for child in parent.get("children") or []:
            found = node(str(child.get("$ref") or child.get("cref") or ""))
            if found is None:
                continue
            group, index, item = found
            add(group, index, item)
            walk(item)

    walk(document.get("body") or {})
    for group in ("texts", "tables", "pictures"):        # what the body does not reach, after it
        for index, item in enumerate(document.get(group) or []):
            if (item.get("content_layer") or "body") == "body":
                add(group, index, item)
    return {"pages": pages, "items": items}


def layout(document: dict) -> dict:
    """Where each text of a DoclingDocument is: {"pages": {page: [width, height]}, "items":
    [[text, page, left, top, right, bottom], ...]} in points, from the top left corner of the page,
    in the order of reading. The cells of the tables are items of their own."""
    pages = page_sizes(document)

    def box(prov: dict, bbox: dict | None = None):
        page, found = top_left(pages, prov, bbox)
        return [page, *found]

    items = []
    for text in document.get("texts") or []:
        for prov in (text.get("prov") or [])[:1]:
            if text.get("text"):
                items.append([text["text"], *box(prov)])
    for table in document.get("tables") or []:
        prov = (table.get("prov") or [{}])[0]
        for cell in (table.get("data") or {}).get("table_cells") or []:
            if cell.get("text") and cell.get("bbox"):
                items.append([cell["text"], *box(prov, cell["bbox"])])
    return {"pages": pages, "items": items}


# The PDF of the viewer (pdf-render: Gotenberg)

CHROMIUM = {"printBackground": "true", "preferCssPageSize": "true", "skipNetworkIdleEvent": "true"}


@handler("document.render")
def document_render(ctx: Context):
    engine = ctx.params.get("engine")
    base = ctx.slot["url"].rstrip("/")
    with ctx.input.open("rb") as f:
        if engine == "libreoffice":
            name = ctx.params.get("filename") or "document.docx"
            r = ctx.models.post(f"{base}/forms/libreoffice/convert", files={"files": (name, f, "application/octet-stream")})
        elif engine == "chromium":
            r = ctx.models.post(f"{base}/forms/chromium/convert/html", data=CHROMIUM,
                                files={"files": ("index.html", f, "text/html")})
        else:
            raise Permanent(f"unknown engine of the PDF: {engine!r}")
    if r.status_code in (400, 413, 415, 422):
        raise Permanent(f"pdf-render rejected the document: {r.status_code} {r.text[:300]}")
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        raise Permanent("pdf-render did not return a PDF")
    out = ctx.output("view.pdf")
    out.write_bytes(r.content)
    return out, {"bytes": len(r.content)}
