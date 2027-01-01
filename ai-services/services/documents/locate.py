"""Where each fragment is in the PDF of the viewer (docs/design/documents.md, 4.5): its page and its
boxes, so that a citation opens the page with the passage highlighted.

- A PDF with a text layer (almost all: the generated ones always have it): the text of each page
  with the box of each character (pypdfium2), and the text of each fragment looked for in order.
- A scanned PDF (no text layer; docling read it with OCR): the provenance of docling, the page
  and the box of each element of the text (layout.json, from the conversion).
- A block corrected by hand, which is no longer in the PDF: the page of its located neighbour,
  without a box.

The elements of the conversion of docling (its paragraphs, titles, tables and pictures) are placed the same
way, to cite one of them without an indexed fragment (docs/design/documents.md, 4.6; place_elements).

Both texts are compared reduced to their letters and digits, in lower case and in NFKC (spaces,
punctuation, the hyphens at the end of a line and the ligatures do not count). The boxes are
fractions of the page from its top left corner: [page, left, top, right, bottom].
"""

from __future__ import annotations

import bisect
import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field

from django.utils import timezone

from . import storage, textproc
from .models import Chunk, DocumentVersion

log = logging.getLogger("documents.locate")

MAX_BOXES = 60          # per fragment: the lines of a long passage
ANCHOR = 48             # characters of the start and the end of a fragment that is not found whole


@dataclass
class TextMap:
    """The letters and digits of a PDF, in order, each with the box it comes from."""

    keys: list[str] = field(default_factory=list)
    owners: list[int] = field(default_factory=list)            # index of the box of each key
    boxes: list[tuple[int, float, float, float, float]] = field(default_factory=list)  # page, l, t, r, b (fractions)
    joined: str = ""

    def add(self, text: str, box: tuple[int, float, float, float, float]) -> None:
        self.boxes.append(box)
        owner = len(self.boxes) - 1
        for c in normal(text):
            self.keys.append(c)
            self.owners.append(owner)

    def close(self) -> "TextMap":
        self.joined = "".join(self.keys)
        return self


def normal(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).lower() if c.isalnum())


def pdf_map(path) -> TextMap:
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    found = TextMap()
    pdf = pdfium.PdfDocument(str(path))
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            width, height = page.get_size()
            text = page.get_textpage()
            for c in range(text.count_chars()):
                code = raw.FPDFText_GetUnicode(text.raw, c)
                if not code:
                    continue
                char = chr(code)
                if not normal(char):
                    continue
                left, bottom, right, top = text.get_charbox(c)
                found.add(char, (index + 1, left / width, (height - top) / height, right / width, (height - bottom) / height))
            text.close()
            page.close()
    finally:
        pdf.close()
    return found.close()


def layout_map(layout: dict) -> TextMap:
    found = TextMap()
    pages = layout.get("pages") or {}
    for text, page, left, top, right, bottom in layout.get("items") or []:
        width, height = pages.get(str(page)) or [0, 0]
        if not (width and height):
            continue
        found.add(text, (int(page), left / width, top / height, right / width, bottom / height))
    return found.close()


def find(joined: str, key: str, start: int) -> tuple[int, int] | None:
    """The span of a fragment in the text of the PDF: whole, from where the previous one ended
    (or from the start); if not, from its start to its end; if not, from its start or its end."""
    if not key:
        return None
    for origin in (start, 0):
        i = joined.find(key, origin)
        if i >= 0:
            return i, i + len(key)
    if len(key) < ANCHOR // 2:
        return None
    head, tail = key[:ANCHOR], key[-ANCHOR:]
    for origin in (start, 0):
        h = joined.find(head, origin)
        if h >= 0:
            t = joined.find(tail, h + len(head) // 2, h + 2 * len(key) + len(tail))
            return (h, t + len(tail)) if t >= 0 else (h, min(len(joined), h + len(key)))
    for origin in (start, 0):
        t = joined.find(tail, origin)
        if t >= 0:
            return max(0, t + len(tail) - len(key)), t + len(tail)
    return None


def boxes_of(found: TextMap, span: tuple[int, int]) -> list[list[float]]:
    """The boxes of the characters of a span, joined line by line."""
    rects: list[list[float]] = []
    seen = -1
    for owner in found.owners[span[0]:span[1]]:
        if owner == seen:
            continue
        seen = owner
        page, left, top, right, bottom = found.boxes[owner]
        if right <= left or bottom <= top:
            continue
        last = rects[-1] if rects else None
        middle = (top + bottom) / 2
        if last and last[0] == page and last[2] <= middle <= last[4] and left >= last[1] - 0.01:
            last[1], last[2] = min(last[1], left), min(last[2], top)
            last[3], last[4] = max(last[3], right), max(last[4], bottom)
        else:
            rects.append([page, left, top, right, bottom])
    return [[r[0], *(round(v, 4) for v in r[1:])] for r in rects[:MAX_BOXES]]


def text_map(version: DocumentVersion) -> TextMap | None:
    """The text layer of the PDF of the viewer or, if it has almost none (a scanned PDF), the
    provenance of docling."""
    if not version.has_view_pdf:
        return None
    try:
        # pdfium reads a file on disk: a copy of the PDF while it is read.
        with storage.local(version.view_pdf_path) as path:
            found = pdf_map(path)
    except Exception as e:  # noqa: BLE001 - a broken PDF: the viewer shows the text
        log.warning("cannot read the PDF of version %s: %s", version.pk, e)
        found = TextMap().close()
    if len(found.joined) >= 0.5 * len(normal(textproc.plain(version.text))):
        return found
    layout_path = f"{storage.version_dir(version)}/layout.json"
    if storage.exists(layout_path):
        layout = layout_map(json.loads(storage.read_bytes(layout_path)))
        if len(layout.joined) > len(found.joined):
            return layout
    return found


def place(version: DocumentVersion) -> int:
    """Put the boxes of the fragments of a version, and those of the elements of its conversion: how many
    fragments were found."""
    chunks = list(Chunk.objects.filter(version=version).order_by("seq"))
    found = text_map(version)
    place_elements(version, found)
    if found is None or not chunks:
        return 0
    cursor, located = 0, 0
    for chunk in chunks:
        span = find(found.joined, normal(textproc.plain(chunk.text)), cursor)
        chunk.boxes = boxes_of(found, span) if span else []
        if chunk.boxes:
            cursor, located = span[1], located + 1
    # Not found (corrected by hand): its own page if it has one, or that of its located neighbour.
    for i, chunk in enumerate(chunks):
        if chunk.boxes:
            continue
        neighbours = [c for c in chunks[i - 1::-1] if c.boxes and len(c.boxes[0]) > 1][:1] if i else []
        neighbours = neighbours or [c for c in chunks[i + 1:] if c.boxes and len(c.boxes[0]) > 1][:1]
        page = chunk.page or (neighbours[0].boxes[0][0] if neighbours else None)
        chunk.boxes = [[page]] if page else []
    Chunk.objects.bulk_update(chunks, ["boxes"], batch_size=500)
    DocumentVersion.objects.filter(pk=version.pk).update(located_at=timezone.now())
    return located


# -- The elements of the conversion ----------------------------------------------------------------------------

ELEMENTS = "elements.json"                  # what docling found, from the worker (ingest.conversion_done)
LOCATED = "elements-located.json"           # where each one is in the PDF of the viewer
HEADINGS = ("section_header", "title")


def place_elements(version: DocumentVersion, found: TextMap | None = None) -> int:
    """Where each element of the conversion is in the PDF of the viewer: its page, its boxes and the anchor of
    its section, in LOCATED, by its reference (texts-3, tables-0, pictures-1). Its text is looked for as that of
    a fragment; what has no text (a picture) or is not found takes the box of docling when the viewer shows the
    PDF that docling read, or else the page of its located neighbour. How many were found by their text."""
    base = storage.version_dir(version)
    if not storage.exists(f"{base}/{ELEMENTS}"):
        return 0
    raw = json.loads(storage.read_bytes(f"{base}/{ELEMENTS}"))
    found = found if found is not None else text_map(version)
    sizes = raw.get("pages") or {}
    original = bool(version.view_pdf_path) and version.view_pdf_path == version.original_path
    heads, next_head, anchor = textproc.headings(version.text), 0, ""
    placed, cursor, by_text = [], 0, 0
    for item in raw.get("items") or []:
        text = item.get("text") or ""
        if item.get("label") in HEADINGS:
            for j in range(next_head, len(heads)):
                if normal(heads[j].title) == normal(text):
                    anchor, next_head = heads[j].anchor, j + 1
                    break
        boxes: list[list[float]] = []
        key = normal(text)
        span = find(found.joined, key, cursor) if found is not None and len(key) >= 4 else None
        if span:
            boxes, cursor, by_text = boxes_of(found, span), span[1], by_text + 1
        width, height = sizes.get(str(item.get("page"))) or [0, 0]
        if not boxes and original and item.get("box") and width and height:
            left, top, right, bottom = item["box"]
            boxes = [[int(item["page"]), round(left / width, 4), round(top / height, 4), round(right / width, 4),
                      round(bottom / height, 4)]]
        placed.append({"ref": item.get("ref", ""), "label": item.get("label", ""), "text": text, "anchor": anchor,
                       "boxes": boxes})
    for i, item in enumerate(placed):
        if item["boxes"]:
            continue
        near = next((p for p in [*placed[:i][::-1], *placed[i + 1:]] if p["boxes"] and len(p["boxes"][0]) > 1), None)
        item["boxes"] = [[near["boxes"][0][0]]] if near else []
    located = {p["ref"]: {**p, "page": p["boxes"][0][0] if p["boxes"] else None} for p in placed if p["ref"]}
    storage.write(f"{base}/{LOCATED}", json.dumps(located, ensure_ascii=False))
    return by_text


def elements(version: DocumentVersion) -> dict:
    """The elements of the conversion with where they are, by their reference and in their order (place_elements;
    placed now if they were not yet). Empty without a conversion with elements."""
    base = storage.version_dir(version)
    if not storage.exists(f"{base}/{LOCATED}"):
        if not storage.exists(f"{base}/{ELEMENTS}"):
            return {}
        place_elements(version)
    return json.loads(storage.read_bytes(f"{base}/{LOCATED}"))


def element(version: DocumentVersion, ref: str) -> dict | None:
    """An element of the conversion with where it is."""
    return elements(version).get(ref)


def cited_element(version: DocumentVersion, fragment: str) -> str:
    """The element of the conversion where a fragment of its text starts (a fragment that the file search of the
    chat cites: docs/design/chat-processor.md, 6.2). The search cuts its fragments anywhere: the first stretch of the
    fragment that is inside an element (it may start in the middle of a paragraph, or with the end of the previous
    one), or an element whole in the fragment (a short title), whichever comes first in it. Its reference, or '' if
    it is not found. The marks of queve (<!-- … -->) do not count."""
    key = normal(re.sub(r"<!--.*?-->", " ", fragment, flags=re.S))
    if len(key) < 12:
        return ""
    items = [(ref, normal(item.get("text") or "")) for ref, item in elements(version).items()]
    found = [(i, n) for n, (_, text) in enumerate(items) if len(text) >= 12 and (i := key.find(text)) >= 0]
    # The texts in a row, apart (a stretch never takes two), and where each one starts.
    joined, starts = "", []
    for _, text in items:
        starts.append(len(joined))
        joined += text + "\0"
    # Stretches of ANCHOR characters, shorter at the end of the fragment (an element cut by it), but never under 16.
    for offset in range(0, max(len(key) - 15, 1), 4):
        at = joined.find(key[offset:offset + ANCHOR])
        if at >= 0:
            found.append((offset, bisect.bisect_right(starts, at) - 1))
            break
    return items[min(found)[1]][0] if found else ""
