"""The Markdown of a document: normalisation after the conversion, rules of the norms, warnings
for the review, structure (headings, anchors, pages), chunking and HTML for the viewer
(docs/design/documents.md).

Pages are kept in the Markdown as "<!-- page N -->" marks, so that the lead sees them while
correcting and the fragments can cite the page of the original. Everything that needs the
structure parses the Markdown the same way (parse()), so that the anchors of the viewer, of the
index and of the citations are always the same.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field

from markdown_it import MarkdownIt
from queve_common.documents import PAGE_BREAK

from . import texts

PAGE_MARK = re.compile(r"^<!--\s*page\s+(\d+)\s*-->\s*$", re.M)
COMMENT = re.compile(r"<!--\s*(image|formula-not-decoded)\s*-->")

# Norms (section 6.5): structural headings and their levels.
NORM_LEVELS = [
    (re.compile(r"^(pre[áa]mbulo|exposici[óo]n de motivos)\b", re.I), 2),
    (re.compile(r"^t[íi]tulo\s+([ivxlcdm]+|\d+|preliminar)\b", re.I), 2),
    (re.compile(r"^cap[íi]tulo\s+([ivxlcdm]+|\d+|preliminar|[úu]nico)\b", re.I), 3),
    (re.compile(r"^secci[óo]n\s+([ivxlcdm]+|\d+|\w+)\b", re.I), 4),
    (re.compile(r"^art[íi]culo\s+(\d+)", re.I), 5),
    (re.compile(r"^art\.\s*(\d+)", re.I), 5),
    (re.compile(r"^disposici[óo]n\s+(adicional|transitoria|derogatoria|final)", re.I), 5),
]
ARTICLE = re.compile(r"^art(?:[íi]culo|\.)\s*(\d+)\s*(bis|ter|quater)?", re.I)
# A paragraph (often in bold) that is the title of an article: "Artículo 12. Título", "Art. 3 bis"…
ARTICLE_LINE = re.compile(
    r"^\s*(?:\*\*|__)?\s*((?:art[íi]culo|art\.)\s*\d+\s*(?:bis|ter|quater)?\s*(?:[º°.:\-–].*)?)\s*(?:\*\*|__)?\s*$",
    re.I)
# Titles, chapters, sections and final provisions written as paragraphs.
STRUCTURE_LINE = re.compile(
    r"^\s*(?:\*\*|__)?\s*((?:t[íi]tulo|cap[íi]tulo|secci[óo]n)\s+(?:[ivxlcdm]+|\d+|preliminar|[úu]nico)\b.*?"
    r"|disposici[óo]n\s+(?:adicional|transitoria|derogatoria|final)\b.*?"
    r"|pre[áa]mbulo|exposici[óo]n de motivos)\s*(?:\*\*|__)?\s*$", re.I)
REFERENCE = re.compile(r"\bart[íi]culos?\s+(\d+(?:\s*(?:,|y|e|o)\s*\d+)*)", re.I)
ORDINALS = {"primera": 1, "segunda": 2, "tercera": 3, "cuarta": 4, "quinta": 5, "sexta": 6, "séptima": 7,
            "septima": 7, "octava": 8, "novena": 9, "décima": 10, "decima": 10, "única": 1, "unica": 1}


def slugify(text: str, words: int = 8) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9.\s-]", " ", text)
    text = text.replace(".", "-")
    parts = [p for p in re.split(r"[\s-]+", text) if p][:words]
    return "-".join(parts)[:80].strip("-") or "seccion"


# Normalisation after the conversion

def from_page_breaks(md: str) -> str:
    """docling separates pages with a placeholder: turn it into page marks."""
    pages = md.split(PAGE_BREAK)
    if len(pages) == 1:
        return md
    return "\n\n".join(f"<!-- page {i} -->\n\n{p.strip()}" for i, p in enumerate(pages, start=1))


def normalise(md: str, *, norms: bool = False) -> str:
    md = md.replace("\r\n", "\n").replace("\r", "\n")
    md = from_page_breaks(md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    if norms:
        md = norm_headings(md)
    md = repeated_headings(md)
    return md.strip() + "\n"


HEADING_LINE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def _undoubled(title: str) -> str:
    """«Nacimiento de la web Nacimiento de la web» (a title of a slide that the conversion wrote twice): once."""
    words = title.split()
    half = len(words) // 2
    if len(words) >= 2 and len(words) % 2 == 0 and words[:half] == words[half:]:
        return " ".join(words[:half])
    return title


def repeated_headings(md: str) -> str:
    """The same section is not opened again: a title written twice on its line is written once; the first heading of
    a page equal to the first one of the page before is the same section going on (a deck repeats it on every slide,
    and a PDF its running header), and is dropped; and a heading equal to the one just before it, with only text
    between them, too. Any document: the headings of a norm do not repeat."""
    out: list[str] = []
    in_code = False
    last = None               # the last heading kept, (level, title)
    page_first = None         # the first heading of the page before
    this_first = None         # the first heading of this page
    new_page = False
    for line in md.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        if in_code:
            out.append(line)
            continue
        if PAGE_MARK.match(line):
            page_first, this_first, new_page = this_first, None, True
            out.append(line)
            continue
        m = HEADING_LINE.match(line)
        if not m:
            out.append(line)
            continue
        key = (len(m.group(1)), _undoubled(m.group(2).strip()))
        first = new_page
        new_page = False
        if first:
            this_first = key
            if key == page_first:
                continue
        if key == last:
            continue
        last = key
        out.append(f"{m.group(1)} {key[1]}")
    return "\n".join(out)


def norm_headings(md: str) -> str:
    """Norms: every "Título", "Capítulo", "Sección", "Artículo" and "Disposición" is a heading of
    its level, whether the conversion made it a heading or a paragraph (often in bold)."""
    out = []
    in_code = False
    for line in md.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        if in_code:
            out.append(line)
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        text = heading.group(2).strip() if heading else None
        if text is None:
            m = ARTICLE_LINE.match(line) or STRUCTURE_LINE.match(line)
            # A line is only a heading if it is short (the title of an article, not a paragraph
            # that starts with "Artículo 3 establece…").
            if m and len(m.group(1)) <= 140 and not m.group(1).rstrip().endswith((",", ";")):
                text = m.group(1).strip().strip("*_ ").strip()
        level = norm_level(text) if text else None
        if text is not None and level is not None:
            out.append(f"{'#' * level} {text}")
        else:
            out.append(line)
    return "\n".join(out)


def norm_level(text: str) -> int | None:
    for pattern, level in NORM_LEVELS:
        if pattern.match(text):
            return level
    return None


# Warnings for the review (section 6.5)

def warnings(md: str, *, converter: str, ocr: bool = False, pages: int = 0) -> list[str]:
    found = []
    if converter == "docling":
        page_texts = PAGE_MARK.split(md)
        # split -> [before, n1, text1, n2, text2, …]
        empty = [int(page_texts[i]) for i in range(1, len(page_texts) - 1, 2)
                 if len(re.sub(r"\s|<!--.*?-->", "", page_texts[i + 1])) < 40]
        if empty:
            listed = ", ".join(map(str, empty[:15])) + ("…" if len(empty) > 15 else "")
            found.append(texts.t("Pages with almost no text: {0}. They may be figures or scanned: check that nothing is "
                                 "missing.", listed))
        tables = len(re.findall(r"^\|.*\|\s*$\n^\|\s*[-:| ]+\|\s*$", md, re.M))
        if tables:
            found.append(texts.t("{0} table(s): check that the rows and the columns were converted well.", tables))
        if ocr:
            found.append(texts.t("Text recognition (OCR) was used: some letters or words may be misread."))
    # That with its description after it is not one (gpu-services/conversion/executor/figures.py).
    figures = len(re.findall(r"<!--\s*image\s*-->(?!\s*Descripción de la figura:)", md))
    if figures:
        found.append(texts.t("{0} figure(s) without a description: the search does not see their content. If they matter, "
                             "describe them in the text or turn on the description of figures.", figures))
    formulas = len(re.findall(r"<!--\s*formula-not-decoded\s*-->", md))
    if formulas:
        found.append(texts.t("{0} formula(s) not recognised: write them in the text if the answers need them.", formulas))
    if not re.search(r"^#{1,6}\s", md, re.M):
        found.append(texts.t("The document has no headings: it is split by paragraphs and the citations will not be able "
                             "to point to sections. A format with structure (Markdown, HTML or DOCX with heading styles) "
                             "is better."))
    if len(md.strip()) < 200:
        found.append(texts.t("The conversion has very little text."))
    return found


# Structure

def parser() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")


def prepare(md: str, figure: str = "[figura]", formula: str = "[fórmula]") -> str:
    """Page marks and the placeholders of docling become plain paragraphs that the renderer
    recognises (raw HTML is not allowed in the viewer)."""
    md = PAGE_MARK.sub(lambda m: f"\n@@PAGE {m.group(1)}@@\n", md)
    return COMMENT.sub(lambda m: figure if m.group(1) == "image" else formula, md)


@dataclass
class Heading:
    level: int
    title: str
    anchor: str
    line: int


def article_anchor(title: str) -> str | None:
    m = ARTICLE.match(title)
    if m:
        return f"art-{m.group(1)}" + (f"-{m.group(2).lower()}" if m.group(2) else "")
    m = re.match(r"^disposici[óo]n\s+(adicional|transitoria|derogatoria|final)\s*(\w+)?", title, re.I)
    if m:
        n = ORDINALS.get((m.group(2) or "única").lower(), m.group(2) or "")
        return f"disp-{slugify(m.group(1))}-{n}"
    return None


def heading_anchor(title: str, used: set[str]) -> str:
    anchor = article_anchor(title)
    if anchor is None:
        m = re.match(r"^(tema|unidad|cap[íi]tulo|secci[óo]n|lecci[óo]n|bloque|parte)\s+(\d+(?:\.\d+)*)", title, re.I)
        anchor = slugify(f"{m.group(1)} {m.group(2)}", 6) if m else slugify(title, 6)
    base, n = anchor, 2
    while anchor in used:
        anchor, n = f"{base}-{n}", n + 1
    used.add(anchor)
    return anchor


def headings(md: str) -> list[Heading]:
    tokens = parser().parse(prepare(md))
    used: set[str] = set()
    found = []
    for i, t in enumerate(tokens):
        if t.type == "heading_open":
            title = tokens[i + 1].content.strip()
            found.append(Heading(int(t.tag[1]), title, heading_anchor(title, used), t.map[0] if t.map else 0))
    return found


def outline(md: str, max_level: int = 4) -> list[dict]:
    return [{"level": h.level, "title": h.title, "anchor": h.anchor} for h in headings(md) if h.level <= max_level]


# Chunking (section 7.1): by structure, with the path of headings, the anchor and the page

@dataclass
class Piece:
    text: str
    heading_path: str
    anchor: str
    page: int | None
    refs: list[str] = field(default_factory=list)


def _blocks(md: str):
    """Top-level blocks with their source text, the heading stack and the page where they start."""
    prepared = prepare(md)
    lines = prepared.split("\n")
    tokens = parser().parse(prepared)
    used: set[str] = set()
    stack: list[Heading] = []
    page: int | None = None
    for i, t in enumerate(tokens):
        # Top-level blocks only: their opening token (or the block itself) at level 0.
        if t.level != 0 or t.nesting == -1 or t.map is None:
            continue
        start, end = t.map
        text = "\n".join(lines[start:end]).strip()
        if t.type == "heading_open":
            title = tokens[i + 1].content.strip()
            level = int(t.tag[1])
            while stack and stack[-1].level >= level:
                stack.pop()
            stack.append(Heading(level, title, heading_anchor(title, used), start))
            yield ("heading", text, list(stack), page)
            continue
        m = re.fullmatch(r"@@PAGE (\d+)@@", text)
        if m:
            page = int(m.group(1))
        elif text:
            yield ("block", text, list(stack), page)


def _split_long(text: str, limit: int) -> list[str]:
    """A block longer than the limit, cut at line or sentence ends."""
    pieces, current = [], ""
    for unit in re.split(r"(?<=\n)|(?<=[.!?;:])\s+", text):
        if not unit:
            continue
        if len(current) + len(unit) + 1 > limit and current:
            pieces.append(current.strip())
            current = ""
        while len(unit) > limit:
            pieces.append(unit[:limit])
            unit = unit[limit:]
        current += (" " if current and not current.endswith("\n") else "") + unit
    if current.strip():
        pieces.append(current.strip())
    return pieces


def references(text: str, own: str) -> list[str]:
    found = []
    for m in REFERENCE.finditer(text):
        for n in re.findall(r"\d+", m.group(1)):
            anchor = f"art-{n}"
            if anchor != own and anchor not in found:
                found.append(anchor)
    return found


def chunk(md: str, *, target: int = 1500, maximum: int = 3000, norms: bool = False) -> list[Piece]:
    """Sections become fragments; a long section is split by blocks (paragraphs, lists, tables)
    near the target size, and a block longer than the maximum by sentences. In norms, each
    article is its own fragment, with the articles it refers to."""
    pieces: list[Piece] = []
    current: list[str] = []
    meta: tuple[str, str, int | None] | None = None

    def flush():
        nonlocal current
        if current and meta:
            text = "\n\n".join(current).strip()
            if text:
                refs = references(text, meta[1]) if norms else []
                pieces.append(Piece(text, meta[0], meta[1], meta[2], refs))
        current = []

    for kind, text, stack, page in _blocks(md):
        path = " > ".join(h.title for h in stack)
        anchor = stack[-1].anchor if stack else ""
        if kind == "heading":
            flush()
            meta = (path, anchor, page)
            continue
        if meta is None or meta[1] != anchor:
            flush()
            meta = (path, anchor, page)
        size = sum(len(c) for c in current)
        for part in (_split_long(text, maximum) if len(text) > maximum else [text]):
            if current and size + len(part) > target:
                flush()
                meta = (path, anchor, page)
                size = 0
            current.append(part)
            size += len(part)
    flush()
    return pieces


def section_texts(md: str, *, pages: bool = False) -> dict[str, tuple[str, str]]:
    """Title and text (with its subsections) of every section, by anchor, from one reading of the document. With
    `pages`, the pages where a section goes on are marked «(page N)» in its text (the slides of one title are one
    section, see repeated_headings, and the model has to know on which of them a sentence is)."""
    found = headings(md)
    lines = prepare(md).split("\n")
    texts = {}
    for i, h in enumerate(found):
        end = next((x.line for x in found[i + 1:] if x.level <= h.level), len(lines))
        body = "\n".join(lines[h.line:end])
        texts[h.anchor] = (h.title, re.sub(r"^@@PAGE (\d+)@@$", r"(page \1)" if pages else "", body,
                                           flags=re.M).strip())
    return texts


def section_text(md: str, anchor: str) -> tuple[str, str] | None:
    """Title and text of a section (with its subsections), for summaries and small-to-big."""
    return section_texts(md).get(anchor)


def plain(md: str) -> str:
    """The Markdown without page marks or placeholders (what the model reads)."""
    return re.sub(r"^@@PAGE \d+@@$\n?", "", prepare(md), flags=re.M).strip()


# HTML for the viewer (section 5.2)

def render(md: str, *, asset_url=None) -> str:
    """HTML of the viewer: anchors on every heading (the same as the index), page marks, images
    of the upload only (remote images are not loaded) and safe links."""
    md_parser = parser()
    found = iter(headings(md))
    tokens = md_parser.parse(prepare(md, texts.t("[figure]"), texts.t("[formula]")))
    for t in tokens:
        if t.type == "heading_open":
            h = next(found, None)
            if h:
                t.attrSet("id", h.anchor)
        if t.type == "inline" and t.children:
            for child in t.children:
                if child.type == "link_open":
                    href = child.attrGet("href") or ""
                    if not re.match(r"^(https?:|mailto:|#|/)", href):
                        child.attrSet("href", "#")
                    elif href.startswith("http"):
                        child.attrSet("rel", "noopener noreferrer")
                        child.attrSet("target", "_blank")
                if child.type == "image":
                    src = child.attrGet("src") or ""
                    if re.match(r"^[a-z][a-z0-9+.-]*:", src, re.I) or src.startswith("/") or asset_url is None:
                        # Remote images are not loaded (privacy): shown as their description.
                        child.type, child.tag, child.nesting = "text", "", 0
                        child.content = texts.t("[image: {0}]", child.content or texts.t("no description"))
                        child.children = None
                    else:
                        child.attrSet("src", asset_url(src))
                        child.attrSet("loading", "lazy")
    out = md_parser.renderer.render(tokens, md_parser.options, {})
    return re.sub(r"<p>@@PAGE (\d+)@@</p>",
                  lambda m: f'<span class="page-mark" id="p-{m.group(1)}" data-page="{m.group(1)}">'
                            f'{texts.t("Page {0}", m.group(1))}</span>', out)


def escape(text: str) -> str:
    return html.escape(text, quote=True)
