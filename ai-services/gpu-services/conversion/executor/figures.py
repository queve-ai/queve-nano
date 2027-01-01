"""The figures of a document converted by docling, described by this service and not by docling
(docs/design/conversion.md, 5), so that it can decide what to describe and how:

- The frame of the pages is not content: an image that is the same (the same bytes) on many pages, the logo of the
  slides of a course, is removed and not described; so is a short line of text repeated on many pages (what the
  logo leaves as text, a footer).
- Each distinct image is described once, however many times it appears.
- Figures under FIGURES_AREA of the page are left without description (adornments).
- A slide whose text is a diagram (many short texts spread over the page: columns, boxes, labels joined by arrows)
  loses in the text what goes with what: the whole page is described too, as an image (slide_pages).

Measured with the slides of a course: estudios «Agentes para consultar documentos», the experts of the example
documents (the questions about figures and diagrams went from 78 % to 87 % right with the full descriptions).
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import re

import httpx
from queve_common.documents import PAGE_BREAK
from queve_common.texts import texts_of

t = texts_of(__file__)

# The description of a figure is all that the experts know of it: complete, not a caption.
FIGURE_PROMPT = ("Describe esta figura en español para quien no puede verla, sin introducciones: qué muestra; todo el "
                 "texto que tenga, copiado tal cual (rótulos, datos, código); el nombre de cada producto, marca o "
                 "logotipo que reconozcas; y, si es un esquema, un diagrama o una tabla, qué elemento va con cuál o "
                 "dentro de cuál.")
SLIDE_PROMPT = ("Esta es una diapositiva cuyo texto ya se ha extraído, pero sin su disposición. Explica en español, "
                "sin introducciones, cómo se organiza: qué elementos van juntos en cada columna, caja o grupo, qué "
                "une cada flecha o línea y qué rótulo corresponde a cada parte. Copia los textos tal cual.")
FIGURES_TOKENS = 600          # at most, for each description
FIGURES_AREA = 0.01           # the smallest figure described, as a fraction of the page (docling's default is 0.05)
FIGURES_AT_ONCE = 4           # descriptions in flight

FRAME_SHARE = 0.3             # an image or a line on this share of the pages (and on 3 or more) is the frame
FRAME_PAGES = 3
SLIDE_TEXTS = 8               # a slide with this many texts or more,
SLIDE_SHORT = 0.7             # most of them short (SHORT_WORDS words or fewer),
SHORT_WORDS = 4
SLIDE_COLUMNS = 2             # in this many columns or more of 2 texts or more (COLUMN_GAP points apart)
COLUMN_GAP = 100

IMAGE = re.compile(r"!\[[^\]]*\]\((data:image/[a-z]+;base64,[A-Za-z0-9+/=]+)\)")
PLACEHOLDER = "<!-- image -->"


def frame_share(pages: int) -> float:
    return max(FRAME_PAGES, FRAME_SHARE * pages)


def pictures(document: dict) -> dict[str, dict]:
    """The images of a DoclingDocument by their data URI: the pages where they are and their largest share of a
    page."""
    sizes = {int(p.get("page_no", k)): ((p.get("size") or {}).get("width") or 0) * ((p.get("size") or {}).get("height") or 0)
             for k, p in (document.get("pages") or {}).items()}
    found: dict[str, dict] = {}
    for picture in document.get("pictures") or []:
        uri = (picture.get("image") or {}).get("uri") or ""
        if not uri.startswith("data:image"):
            continue
        entry = found.setdefault(uri, {"pages": set(), "area": 0.0})
        for prov in picture.get("prov") or []:
            page, box = int(prov.get("page_no") or 0), prov.get("bbox") or {}
            entry["pages"].add(page)
            area = abs((box.get("r", 0) - box.get("l", 0)) * (box.get("t", 0) - box.get("b", 0)))
            if sizes.get(page):
                entry["area"] = max(entry["area"], area / sizes[page])
    return found


def frame_images(found: dict[str, dict], pages: int) -> set[str]:
    """The images that are the frame of the pages: the same bytes on many of them."""
    by_hash: dict[str, set[int]] = {}
    for uri, entry in found.items():
        by_hash.setdefault(_digest(uri), set()).update(entry["pages"])
    frame = {h for h, where in by_hash.items() if len(where) >= frame_share(pages)}
    return {uri for uri in found if _digest(uri) in frame}


def _digest(uri: str) -> str:
    return hashlib.sha256(uri.split(",", 1)[-1].encode()).hexdigest()


def frame_lines(chunks: list[str]) -> set[str]:
    """The short lines of plain text repeated on many pages (outside code, headings, lists and tables): the frame."""
    seen: dict[str, int] = {}
    for chunk in chunks:
        for line in set(_plain_lines(chunk)):
            seen[line] = seen.get(line, 0) + 1
    return {line for line, n in seen.items() if n >= frame_share(len(chunks))}


def _plain_lines(chunk: str):
    code = False
    for line in chunk.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            code = not code
            continue
        if (code or not stripped or stripped[0] in "#-*|>!<" or len(stripped.split()) > SHORT_WORDS
                or not re.search(r"[^\W\d_]", stripped)):
            continue
        yield stripped


def slide_pages(document: dict, frame: set[str]) -> list[int]:
    """The landscape pages whose text is a diagram: many texts, most of them short, in several columns. Only the
    texts of the slide itself: not those of the frame, the footers (furniture) nor those that docling reads inside
    a picture (a screenshot), which is described as a figure."""
    sizes = {int(p.get("page_no", k)): p.get("size") or {} for k, p in (document.get("pages") or {}).items()}
    texts: dict[int, list[tuple[str, float]]] = {}
    for text in document.get("texts") or []:
        words = (text.get("text") or "").strip()
        if (not words or words in frame or (text.get("content_layer") or "body") != "body"
                or str((text.get("parent") or {}).get("$ref") or "").startswith("#/pictures/")):
            continue
        for prov in (text.get("prov") or [])[:1]:
            texts.setdefault(int(prov.get("page_no") or 0), []).append((words, float((prov.get("bbox") or {}).get("l", 0))))
    found = []
    for page, items in sorted(texts.items()):
        size = sizes.get(page) or {}
        if not size.get("width") or size["width"] <= size.get("height", 0) or len(items) < SLIDE_TEXTS:
            continue
        short = sum(len(t.split()) <= SHORT_WORDS for t, _ in items) / len(items)
        if short >= SLIDE_SHORT and _columns(sorted(left for _, left in items)) >= SLIDE_COLUMNS:
            found.append(page)
    return found


def _columns(lefts: list[float]) -> int:
    """How many columns of 2 texts or more: groups of left edges with less than COLUMN_GAP between neighbours."""
    groups, size, last = 0, 0, None
    for left in lefts + [float("inf")]:
        if last is not None and left - last >= COLUMN_GAP:
            groups += size >= 2
            size = 0
        size, last = size + 1, left
    return groups


def describe(ctx, endpoint: tuple[str, dict] | None, md: str, document: dict, keep_images: bool,
             errors: list[str]) -> tuple[str, int]:
    """The Markdown of docling (with its images embedded and its pages separated by PAGE_BREAK) without the frame,
    with the description of each figure under it and that of each slide that is a diagram at the end of its page.
    keep_images: whether the images stay in the Markdown (when they are asked for); if not, their placeholder.
    Returns the Markdown and how many descriptions were made (each is charged)."""
    chunks = md.split(PAGE_BREAK)
    found = pictures(document)
    frame = frame_images(found, len(chunks))
    lines = frame_lines(chunks)
    small = {uri for uri, entry in found.items() if entry["area"] and entry["area"] < FIGURES_AREA}
    wanted = {_digest(uri): uri for uri in IMAGE.findall(md) if uri not in frame and uri not in small}
    slides = slide_pages(document, lines)
    page_images = {p: (document.get("pages") or {}).get(str(p), {}).get("image", {}).get("uri", "") for p in slides}
    jobs = [("figure", h, uri) for h, uri in wanted.items()] + \
           [("slide", p, uri) for p, uri in page_images.items() if uri.startswith("data:image")]
    texts: dict[tuple[str, object], str] = {}
    if endpoint is not None and jobs:
        with cf.ThreadPoolExecutor(FIGURES_AT_ONCE) as pool:
            for (kind, key, _), text in zip(jobs, pool.map(lambda job: _ask(ctx, endpoint, job[0], job[2]), jobs)):
                if text:
                    texts[(kind, key)] = text
                else:
                    errors.append(t("A figure could not be described.") if kind == "figure" else
                                  t("The slide {0} could not be described.", key))

    def image(match: re.Match) -> str:
        uri = match.group(1)
        if uri in frame:
            return ""
        text = texts.get(("figure", _digest(uri)))
        mark = match.group(0) if keep_images else PLACEHOLDER
        return f"{mark}\n\nDescripción de la figura: {text}" if text else mark

    out = []
    for page, chunk in enumerate(chunks, start=1):
        chunk = IMAGE.sub(image, chunk)
        if lines:
            chunk = "\n".join(l for l in chunk.split("\n") if l.strip() not in lines or l.strip().startswith(("#", "-")))
        if ("slide", page) in texts:
            chunk = chunk.rstrip() + f"\n\nDescripción de la diapositiva: {texts[('slide', page)]}\n"
        out.append(chunk)
    return PAGE_BREAK.join(out), len(texts)


def _ask(ctx, endpoint: tuple[str, dict], kind: str, uri: str) -> str:
    url, headers = endpoint
    try:
        r = ctx.models.post(url, timeout=180, headers=headers, json={
            "model": ctx.params.get("figures_model") or "", "max_tokens": FIGURES_TOKENS, "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False},       # a description, not a reasoning
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": FIGURE_PROMPT if kind == "figure" else SLIDE_PROMPT},
                {"type": "image_url", "image_url": {"url": uri}}]}]})
        r.raise_for_status()
        return " ".join((r.json()["choices"][0]["message"].get("content") or "").split())
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return ""
