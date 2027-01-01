"""The code of a PDF, with its lines and its indentation. docling knows that a block is code and where it is, and joins its lines with a
space: in Python it no longer says the same. Here the text is that of docling, and its shape, that of the letters on the page.

Only what both read alike: a scanned page has no letters, and its code stays as it came."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path
from statistics import median

from .boxes import page_sizes, top_left

FENCE = re.compile(r"^(?P<open>```[^\n`]*\n)(?P<code>.*?)(?P<close>\n```[ \t]*)$", re.M | re.S)
ALIKE = str.maketrans("‘’‛′“”″‐‑‒–—−", "'" * 4 + '"' * 3 + "-" * 6)
NEAR = 4                        # the points that a letter may be out of the box of its block
Letter = tuple[str, float, float, float, float]         # the letter, and its left, top, right and bottom


def same(text: str) -> str:
    """To compare two readings of a text: without spaces, and with one form of each quote and each dash."""
    return "".join(unicodedata.normalize("NFKC", text).translate(ALIKE).split())


def letters(page, box: list[float]) -> list[Letter]:
    """Those of a box of a page, without the spaces. Each one is as wide as what it advances."""
    import pypdfium2.raw as raw

    left, top, right, bottom = box
    height, text, found = page.get_height(), page.get_textpage(), []
    try:
        for n in range(text.count_chars()):
            char = chr(raw.FPDFText_GetUnicode(text.raw, n) or 32)
            if char.isspace() or not char.isprintable():
                continue
            x1, y1, x2, y2 = text.get_charbox(n, loose=True)
            middle = height - (y1 + y2) / 2
            if left - NEAR <= x1 and x2 <= right + NEAR and top - 1 <= middle <= bottom + 1:
                found.append((char, x1, height - y2, x2, height - y1))
    finally:
        text.close()
    return found


def in_lines(found: list[Letter]) -> list[list[Letter]]:
    lines: list[list[Letter]] = []
    for letter in sorted(found, key=lambda item: (item[2] + item[4]) / 2):
        middle = (letter[2] + letter[4]) / 2
        last = lines[-1][0] if lines else None
        if last and middle - (last[2] + last[4]) / 2 < (last[4] - last[2]) / 2:
            lines[-1].append(letter)
        else:
            lines.append([letter])
    return [sorted(line, key=lambda item: item[1]) for line in lines]


def shaped(found: list[Letter], code: str) -> str:
    """The code with the lines of its letters; as it came, if they do not say the same."""
    lines = in_lines(found)
    if len(lines) < 2 or same("".join(letter[0] for line in lines for letter in line)) != same(code):
        return code
    width = Counter(round(letter[3] - letter[1], 1) for letter in found).most_common(1)[0][0]
    if width <= 0:
        return code
    start = min(line[0][1] for line in lines)
    tops = [line[0][2] for line in lines]
    step = median(below - above for above, below in zip(tops, tops[1:]))
    # A code is written with letters of one width, and then each one has its column. With others, only the margin and the gaps count.
    fixed = sum(abs(letter[3] - letter[1] - width) < 0.15 for letter in found) > 0.9 * len(found)
    rest, out = iter("".join(code.split())), []
    for n, line in enumerate(lines):
        if n:
            out += [""] * (round((tops[n] - tops[n - 1]) / step) - 1)
        text, end = " " * round((line[0][1] - start) / width), line[0][1]
        for char, left, _, right, _ in line:
            if fixed:
                text += " " * (round((left - start) / width) - len(text))
            elif left - end > 0.15 * (line[0][4] - line[0][2]):
                text += " "
            # As docling wrote it: a quote of a listing may be another character in the PDF.
            text += "".join(next(rest, "") for _ in unicodedata.normalize("NFKC", char))
            end = right
        out.append(text)
    return "\n".join(out)


def keep_shape(path: Path, md: str, document: dict) -> str:
    """The Markdown, and the texts of its document, with the code as it is in the PDF."""
    blocks = [item for item in document.get("texts") or [] if item.get("label") == "code" and len(item.get("prov") or []) == 1]
    with path.open("rb") as file:
        if not blocks or file.read(5) != b"%PDF-":
            return md
    import pypdfium2 as pdfium

    sizes, shapes = page_sizes(document), {}
    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError:
        return md
    try:
        for item in blocks:
            number, box = top_left(sizes, item["prov"][0])
            if 0 < number <= len(pdf):
                page = pdf[number - 1]
                code = str(item.get("text") or "")
                if (shape := shaped(letters(page, box), code)) != code and "```" not in shape:
                    shapes[code.strip()] = item["text"] = shape
                page.close()
    finally:
        pdf.close()
    return FENCE.sub(lambda m: m["open"] + shapes.get(m["code"].strip(), m["code"]) + m["close"], md)
