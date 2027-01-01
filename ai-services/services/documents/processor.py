"""What the processor of documents adds to a conversion (docs/backlog/document-processor.md, 5.2 and 5.4): the figures,
taken out of the Markdown into files; what is doubtful, each with its reason and its page; and a grade of the reading.

The signals of what is doubtful are those that need no model (the others come with the model of OCR): the pages read
with OCR, the pages almost without text, the formulas whose LaTeX does not close, the tables whose rows do not have the
same cells, the figures without a caption and the warnings of the converter. None is calibrated yet: everything that
any of them marks is said (5.2), with its reason, never a number."""

from __future__ import annotations

import base64
import re

from . import textproc
from .texts import t

DATA_IMAGE = re.compile(r"!\[([^\]]*)\]\(data:image/(png|jpe?g|webp|gif);base64,([A-Za-z0-9+/=\s]+)\)")
BLOCK_FORMULA = re.compile(r"\$\$(.+?)\$\$", re.S)
# What docling leaves where a formula was, when it did not read it (the fast reading has no stage of formulas).
UNDECODED = re.compile(r"<!--\s*formula-not-decoded\s*-->")
INLINE_FORMULA = re.compile(r"(?<![\\$])\$(?!\$)([^$\n]{1,400}?)(?<![\\$])\$(?!\$)")
CAPTION = re.compile(r"^\s*(?:\*\*|_)?\s*(fig(?:ura|ure)?\.?|gr[áa]fic[oa]|imagen|tabla|table)\s*\d", re.I)
GENERIC_ALT = {"", "image", "imagen", "figure", "figura", "picture"}
MAX_DOUBTS = 200


def take_figures(md: str, write) -> tuple[str, list[dict]]:
    """The images that docling embeds in the Markdown, written as files (`write(name, bytes)`) and put back as links
    to them, `figuras/figura-N.ext`: what the ZIP and the viewer show next to the text."""
    figures: list[dict] = []

    def put(match: re.Match) -> str:
        n = len(figures) + 1
        ext = "jpg" if match.group(2).startswith("jp") else match.group(2)
        name = f"figuras/figura-{n}.{ext}"
        try:
            write(name, base64.b64decode(re.sub(r"\s+", "", match.group(3))))
        except ValueError:
            return ""
        alt = match.group(1).strip()
        figures.append({"n": n, "file": name, "caption": "" if alt.lower() in GENERIC_ALT else alt})
        return f"![{alt if alt.lower() not in GENERIC_ALT else f'Figura {n}'}]({name})"

    return DATA_IMAGE.sub(put, md), figures


def page_at(md: str, position: int) -> int | None:
    """The page of a point of the Markdown, by its page marks."""
    found = None
    for m in textproc.PAGE_MARK.finditer(md, 0, position):
        found = int(m.group(1))
    return found


def _closes(latex: str) -> str:
    """Why a formula does not close, or "" if it does: braces, \\left with \\right, \\begin with \\end."""
    depth = 0
    for i, c in enumerate(latex):
        if c == "{" and (i == 0 or latex[i - 1] != "\\"):
            depth += 1
        elif c == "}" and (i == 0 or latex[i - 1] != "\\"):
            depth -= 1
            if depth < 0:
                return t("it has one closing brace too many")
    if depth:
        return t("it lacks a closing brace")
    if len(re.findall(r"\\left\b", latex)) != len(re.findall(r"\\right\b", latex)):
        return t("its \\left and \\right parentheses do not match")
    if sorted(re.findall(r"\\begin\{(\w+\*?)\}", latex)) != sorted(re.findall(r"\\end\{(\w+\*?)\}", latex)):
        return t("its \\begin and \\end environments do not match")
    return ""


def doubts(md: str, *, scanned_pages: list[int] | None = None, elements: dict | None = None,
           errors: list[str] | None = None) -> list[dict]:
    """What may be wrong in a conversion: [{"kind", "reason", "page", "excerpt"}], in the order of the text."""
    found: list[dict] = []

    def add(kind: str, reason: str, page: int | None, excerpt: str = "") -> None:
        if len(found) < MAX_DOUBTS:
            found.append({"kind": kind, "reason": reason, "page": page, "excerpt": excerpt[:160]})

    for page in scanned_pages or []:
        add("page", t("scanned page: read with OCR"), page)
    for warning in textproc.warnings(md, converter="docling"):
        empty = re.match(r"^(?:Páginas casi sin texto|Pages with almost no text): ([\d, ]+)", warning)
        for page in [int(p) for p in empty.group(1).replace(" ", "").split(",") if p] if empty else []:
            add("page", t("page with almost no text: something may be missing"), page)
    for m in UNDECODED.finditer(md):
        add("formula", t("formula not read: the quick reading does not convert the formulas; do it again with the full "
                         "reading"),
            page_at(md, m.start()), m.group(0))
    for regex in (BLOCK_FORMULA, INLINE_FORMULA):
        for m in regex.finditer(md):
            reason = _closes(m.group(1))
            if reason:
                add("formula", t("this formula cannot be drawn: {0}", reason), page_at(md, m.start()), m.group(0))
    table: list[int] = []
    start = 0
    for line_start, line in _lines(md + "\n"):
        if line.lstrip().startswith("|"):
            if not table:
                start = line_start
            if not re.fullmatch(r"\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*", line):
                table.append(line.strip().strip("|").count("|") + 1)
            continue
        if table and len(set(table)) > 1:
            add("table", t("this table does not add up: its rows do not have the same cells"), page_at(md, start),
                md[start:start + 160])
        table = []
    lines = md.split("\n")
    for i, line in enumerate(lines):
        image = re.match(r"\s*!\[([^\]]*)\]\(([^)]+)\)", line)
        if not image:
            continue
        near = [x for x in lines[max(0, i - 2):i + 3] if x.strip() and x is not line]
        if image.group(1).strip().lower() in GENERIC_ALT or re.fullmatch(r"Figura \d+", image.group(1).strip()):
            if not any(CAPTION.match(x) for x in near):
                add("figure", t("figure without a caption"), page_at(md, md.find(line)), image.group(2))
    for error in errors or []:
        add("converter", t("notice of the converter: {0}", error)[:200], None)
    return found


BLOCKS = ("|", "$$", "![", "\\[")


def _place(md: str, doubt: dict) -> tuple[int, int | None]:
    """Where a doubt goes in the Markdown: (start, end) of its excerpt if it is inline; (start of its block, None) if
    it is a block (a table, a formula of its own, a figure) or a page; the beginning, if it is not found."""
    excerpt = (doubt.get("excerpt") or "").strip()
    position = md.find(excerpt) if excerpt else -1
    if position >= 0:
        line = md.rfind("\n", 0, position) + 1
        if excerpt.startswith(BLOCKS) or md[line:position + 1].lstrip().startswith(BLOCKS):
            return line, None
        return position, position + len(excerpt)
    if doubt.get("page"):
        for m in textproc.PAGE_MARK.finditer(md):
            if int(m.group(1)) == doubt["page"]:
                return m.end() + 1 if m.end() < len(md) else m.end(), None
    return 0, None


def annotate(md: str, doubts: list[dict], style: str = "markdown") -> str:
    """The doubts in their place in the text (docs/design/documents-service.md, 4), for whoever reviews it in their
    editor: in the Markdown, as comments that any editor finds (`<!-- queve: duda: … -->`); for pandoc (`style=
    "word"`), as spans that its Word writer turns into comments of Word over the doubtful text."""
    inserts: list[tuple[int, int, str]] = []          # (position, order, text): the later first, so positions hold
    for i, doubt in enumerate(doubts):
        reason = re.sub(r"\s+", " ", doubt.get("reason") or "").strip()
        page = f" (pág. {doubt['page']})" if doubt.get("page") else ""
        start, end = _place(md, doubt)
        if style == "word":
            note = reason.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
            opening = f'[{note}]{{.comment-start id="{i}" author="queve"}}'
            closing = f'[]{{.comment-end id="{i}"}}'
            if end is None:
                inserts.append((start, 2 * i, f"{opening}{closing}\n\n"))
            else:
                inserts += [(end, 2 * i, closing), (start, 2 * i + 1, opening)]
        else:
            comment = f"<!-- queve: duda{page}: {reason.replace('--', '–')} -->"
            inserts.append((start, 2 * i, f"{comment}\n\n" if end is None else f"{comment} "))
    for position, _, text in sorted(inserts, key=lambda x: (-x[0], -x[1])):
        md = md[:position] + text + md[position:]
    return md


def _lines(text: str):
    position = 0
    for line in text.split("\n"):
        yield position, line
        position += len(line) + 1


def quality(doubts_found: list[dict], pages: int) -> str:
    """A grade of the reading for the tables of the batch: buena, regular or mala, by its doubts."""
    serious = [d for d in doubts_found if d["kind"] in ("formula", "table", "converter")]
    empty = [d for d in doubts_found if d["kind"] == "page" and ("sin texto" in d["reason"] or "almost no text" in d["reason"])]
    if len(serious) > 5 or (pages and len(empty) > max(1, pages // 5)):
        return "mala"
    if doubts_found:
        return "regular"
    return "buena"


def title_of(md: str, default: str) -> str:
    """The title of a document: its first heading, or else its first line of text."""
    for line in md.split("\n"):
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip()[:300] or default
    for line in md.split("\n"):
        line = re.sub(r"<!--.*?-->", "", line).strip()
        if len(line) > 3:
            return line[:120]
    return default


def first_sentence(text: str) -> str:
    """The first sentence of a summary: what the document is about, for the table of the batch."""
    text = re.sub(r"^\s*#+\s.*$", "", text, flags=re.M).strip()
    found = re.match(r"(.+?[.!?])(\s|$)", text, re.S)
    return re.sub(r"\s+", " ", found.group(1) if found else text)[:400]
