"""The code of a PDF, with its lines and its indentation. docling joins the lines of a block with a space, puts the numbers of the lines
among the words, and takes some code for text, or the text that follows for code. Here the letters of the page say it: a code is written
with letters of one width, and a text is not.

Only where both read the same letters: a scanned page has none, and its code stays as it came."""

from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from .boxes import page_sizes, top_left

FENCE = re.compile(r"^```[^\n`]*\n(?P<code>.*?)\n```[ \t]*$", re.M | re.S)
ALIKE = str.maketrans("‘’‛′“”″‐‑‒–—−", "'" * 4 + '"' * 3 + "-" * 6)
NEAR = 4                        # the points that a letter may be out of the box of its block
KNOWN = 6                       # the different letters that say whether all those of a font have one width
LABELS = ("code", "text", "paragraph")
GAP = 4                         # the letters that fit between two columns


@dataclass(slots=True)
class Letter:
    char: str
    left: float
    top: float
    right: float
    bottom: float
    font: tuple = ()
    fixed: bool = False         # of a font whose letters have one width

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2


Line = list[Letter]


def same(text: str) -> str:
    """To compare two readings of a text: without spaces, and with one form of each quote and each dash."""
    return "".join(unicodedata.normalize("NFKC", text).translate(ALIKE).split())


def said(lines: list[Line]) -> str:
    return same("".join(letter.char for line in lines for letter in line))


def letters(page) -> Line:
    """Those of a page, without the spaces. Each one is as wide as what it advances."""
    import ctypes

    import pypdfium2.raw as raw

    height, text, found = page.get_height(), page.get_textpage(), []
    name, flags = ctypes.create_string_buffer(128), ctypes.c_int()
    try:
        for n in range(text.count_chars()):
            char = chr(raw.FPDFText_GetUnicode(text.raw, n) or 32)
            if char.isspace() or not char.isprintable():
                continue
            left, low, right, high = text.get_charbox(n, loose=True)
            raw.FPDFText_GetFontInfo(text.raw, n, name, len(name), ctypes.byref(flags))
            found.append(Letter(char, left, height - high, right, height - low, (name.value, round(raw.FPDFText_GetFontSize(text.raw, n), 1))))
    finally:
        text.close()
    widths = defaultdict(dict)
    for letter in found:
        if letter.char.isalpha():
            widths[letter.font][letter.char] = letter.right - letter.left
    of_one = {font: median(each.values()) for font, each in widths.items()
              if len(each) >= KNOWN and max(each.values()) - min(each.values()) < 0.03 * max(each.values())}
    sizes = {font[1]: width for font, width in of_one.items()}
    for letter in found:        # the keywords in bold may be few: as wide as the others of their size
        width = sizes.get(letter.font[1])
        letter.fixed = letter.font in of_one or bool(width) and abs(letter.right - letter.left - width) < 0.03 * width
    return found


def within(found: Line, boxes: list[list[float]]) -> Line:
    return [x for x in found if any(left - NEAR <= x.left and x.right <= right + NEAR and top - 1 <= x.middle <= bottom + 1
                                    for left, top, right, bottom in boxes)]


def crossed(one: list[float], other: list[float]) -> bool:
    return one[0] < other[2] and other[0] < one[2] and one[1] + 1 < other[3] and other[1] + 1 < one[3]


def in_lines(found: Line) -> list[Line]:
    lines: list[Line] = []
    for letter in sorted(found, key=lambda x: x.middle):
        # Against the tallest of its line: the numbers of the lines are smaller.
        last = max(lines[-1], key=lambda x: x.bottom - x.top) if lines else None
        if last and abs(letter.middle - last.middle) < max(last.bottom - last.top, letter.bottom - letter.top) / 2:
            lines[-1].append(letter)
        else:
            lines.append([letter])
    return [sorted(line, key=lambda x: x.left) for line in lines]


def of_code(line: Line) -> bool:
    return sum(x.fixed for x in line) >= 0.8 * len(line)


def numbered(line: Line) -> tuple[int | None, Line]:
    """The number of a line, which is apart from its code, and the rest."""
    n = 0
    while n < len(line) and line[n].char.isdigit():
        n += 1
    if not n or n < len(line) and line[n].left - line[n - 1].right < 0.5 * (line[n].right - line[n].left):
        return None, line
    return int("".join(x.char for x in line[:n])), line[n:]


def without_numbers(lines: list[Line]) -> tuple[list[Line], int, float]:
    """The lines without their numbers, the first one (0, without them) and where they end, if they have them: one after another, and all of them. An empty line stays, empty."""
    read = [numbered(line) for line in lines]
    first = read[0][0]
    if first is None or len(read) < 2 or any(number != first + n for n, (number, _) in enumerate(read)):
        return lines, 0, 0
    return [rest for _, rest in read], first, max(line[len(line) - len(rest) - 1].right for line, (_, rest) in zip(lines, read))


def in_columns(lines: list[Line], order: str) -> list[list[Line]]:
    """The lines of each column, if docling read one after the other (`order`): there is a strip between them where nothing is written."""
    if said(lines) == order:
        return [lines]
    everything = sorted((x for line in lines for x in line), key=lambda x: x.left)
    end, strips = everything[0].right, []
    for letter in everything:
        if letter.left - end > GAP * (letter.right - letter.left) * 0.5:
            strips.append((letter.left - end, letter.left))
        end = max(end, letter.right)
    for _, where in sorted(strips, reverse=True):
        sides = [[part for line in lines if (part := [x for x in line if (x.left >= where) is right])] for right in (False, True)]
        if said(sides[0]) + said(sides[1]) == order:
            return sides
    return []


def pace(lines: list[Line], width: float) -> float:
    """From one letter to the next one: what fits best where they are. `listings` of LaTeX leaves more than the width of the letter."""
    offsets = [x.left - line[0].left for line in lines for x in line[1:]]
    if not offsets:
        return width
    tried = [width * (1 + n / 200) for n in range(71)]
    return min(tried, key=lambda step: sum(abs(offset / step - round(offset / step)) for offset in offsets))


def written(lines: list[Line], start: float | None = None) -> str:
    """The code of some lines. `start`: where its margin is, if they do not say it, in what follows from the page before."""
    found = [x for line in lines for x in line]
    width = Counter(round(x.right - x.left, 1) for x in found).most_common(1)[0][0] or 1
    fixed = sum(abs(x.right - x.left - width) < 0.15 for x in found) > 0.9 * len(found)
    if fixed:
        width = pace([line for line in lines if line], width)
    start = min([x.left for x in found] + ([start] if start is not None else []))
    tops = [median(x.middle for x in line) if line else None for line in lines]
    known = [top for top in tops if top is not None]
    step = median([below - above for above, below in zip(known, known[1:])] or [1]) or 1
    out, before = [], None
    for line, top in zip(lines, tops):
        if top is None:                     # only its number was there
            out.append("")
            before = None
            continue
        if before is not None:
            out += [""] * (round((top - before) / step) - 1)
        before = top
        text, end, last = " " * round((line[0].left - start) / width), line[0].left, line[0].left - width
        for x in line:
            if fixed:
                text += " " * (round((x.left - last) / width) - 1)
            elif x.left - end > 0.15 * (x.bottom - x.top):
                text += " "
            text += unicodedata.normalize("NFKC", x.char)
            end, last = x.right, x.left
        out.append(text)
    return "\n".join(out).strip("\n")


@dataclass(slots=True)
class Block:
    """What a block of docling is: pieces of code (True) and of text."""

    pieces: list[tuple[bool, str]]
    start: float                # the margin of its last code
    # Of each of its columns with numbers: that of the line that would go after it, and how far its margin is from them.
    ends: tuple[tuple[int, float], ...] = ()

    def markdown(self) -> str:
        return "\n\n".join(f"```\n{piece}\n```" if code else piece for code, piece in self.pieces)


def pieces_of(text: str, lines: list[Line]) -> str:
    """The stretch of a text of docling with as many letters as those lines; and it has to be theirs."""
    wanted, n = said(lines), 0
    for end, char in enumerate(text, 1):
        n += len(same(char))
        if n >= len(wanted):
            return text[:end]
    return text


def read(lines: list[Line]) -> str:
    """The text of some lines: another paragraph where they are further apart, or their letters are of another size."""
    tops, tall = [x[0].bottom for x in lines], [x[0].font for x in lines]
    step = median([below - above for above, below in zip(tops, tops[1:])] or [0])
    out = ""
    for n, line in enumerate(lines):
        apart = n and (tops[n] - tops[n - 1] > 1.4 * step or tall[n] != tall[n - 1])
        out += ("\n\n" if apart else " " if n else "") + written([line])
    return out


def follows(text: str, whole: str) -> bool:
    """Whether the letters of a text are in the whole one, in their order."""
    rest = iter(whole)
    return all(char in rest for char in text)


def block_of(found: Line, texts: list[str], label: str, typed: bool, start: float | None, before: Block | None = None) -> Block | None:
    """A block as it is on the page, or None: it stays as docling says. Several texts are of blocks that docling has crossed: one goes
    inside another. `typed`: the whole document is written with letters of one width, and they say nothing. `start`: the margin of what it follows, if it does; `before`, the last code: with its numbers, it may go on."""
    text = "".join(texts)
    lines, order = in_lines(found), same(text)
    if not lines or Counter(said(lines)) != Counter(order):
        return None
    code = [not typed and of_code(line) for line in lines]
    if label == "code" and not any(code):
        code = [True] * len(lines)          # a listing with letters of several widths: docling knows that it is one
    if len(lines) < 2 or sum(code) < 2 and label != "code":
        return None
    runs: list[tuple[bool, list[Line]]] = []
    for line, is_code in zip(lines, code):
        number, rest = numbered(line)
        is_code = is_code or bool(runs) and runs[-1][0] and number is not None and not rest       # the number of an empty line
        if runs and runs[-1][0] == is_code:
            runs[-1][1].append(line)
        else:
            runs.append((is_code, [line]))
    alone = len(texts) == 1
    if not alone:
        if not all(follows(same(one), said(lines)) for one in texts):
            return None
        order = said(lines)
    if len(runs) > 1 and said(lines) != order:
        return None                         # columns with text among them: nobody knows what goes after what
    out: list[tuple[bool, str]] = []
    ends: list[tuple[int, float]] = []
    straight = text == text.translate(ALIKE)         # as docling writes the quotes, which a language takes, and some listings do not
    for is_code, some in runs:
        if not is_code:
            out.append((False, pieces_of(text, some).strip() if alone else read(some)))
        else:
            columns = in_columns(some, order) if len(runs) == 1 else [some]
            if not columns:
                return None
            for column in columns:
                column, first, edge = without_numbers(column)
                count = len(column)
                left = min(x.left for line in column for x in line)
                # It goes on from the page or the column before, wherever that one was.
                goes_on = [edge + apart for number, apart in [*(before.ends if before else ()), *ends] if first and number == first]
                if goes_on:
                    start = goes_on[-1]
                shape = written(column, start if goes_on or len(columns) == 1 and len(runs) == 1 else None)
                out.append((True, shape.translate(ALIKE) if straight else shape))
                start = min([left, *([start] if goes_on and start is not None else [])])
                if first:
                    ends.append((first + count, start - edge))
        if alone:
            text = text[len(pieces_of(text, some)):]
    return Block(out, start if start is not None else 0, tuple(ends))


def shapes(path: Path, document: dict) -> list[tuple[list[dict], Block]]:
    """The blocks of a document that are code, or have it, with those of docling that each one is."""
    import pypdfium2 as pdfium

    sizes, found = page_sizes(document), []
    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError:
        return []
    try:
        pages: dict[int, Line] = {}
        asked = [item for item in document.get("texts") or [] if len(item.get("prov") or []) == 1 and (item.get("content_layer") or "body") == "body"]
        for number in {int(item["prov"][0].get("page_no") or 0) for item in asked} & set(range(1, len(pdf) + 1)):
            page = pdf[number - 1]
            pages[number] = letters(page)
            page.close()
        every = [x for page in pages.values() for x in page]
        typed = sum(x.fixed for x in every) > 0.97 * len(every)
        last: tuple[int, float] | None = None       # the page and the margin of the code that was the last thing of its page
        done: set[int] = set()
        before: Block | None = None
        for n, item in enumerate(asked):
            number, box = top_left(sizes, item["prov"][0])
            if n in done:
                continue
            if item.get("label") not in LABELS or number not in pages:
                last = None
                continue
            some, boxes = [n], [box]
            for m in range(n + 1, len(asked)):
                where, other = top_left(sizes, asked[m]["prov"][0])
                if where == number and m not in done and asked[m].get("label") in LABELS and any(crossed(one, other) for one in boxes):
                    some.append(m)
                    boxes.append(other)
            start = last[1] if last and last[0] == number - 1 else None
            label = "code" if any(asked[m]["label"] == "code" for m in some) else item["label"]
            block = block_of(within(pages[number], boxes), [str(asked[m].get("text") or "") for m in some], label, typed, start, before)
            if block:
                before = block
                found.append(([asked[m] for m in some], block))
                done |= set(some)
            last = (number, block.start) if block and block.pieces[-1][0] else None
    finally:
        pdf.close()
    return found


def keep_shape(path: Path, md: str, document: dict) -> str:
    """The Markdown, and the texts of its document, with the code as it is in the PDF."""
    with path.open("rb") as file:
        if file.read(5) != b"%PDF-":
            return md
    wanted: dict[str, list[str]] = defaultdict(list)        # what goes instead of each text; nothing, if it went with another
    for items, block in shapes(path, document):
        if any("```" in piece for _, piece in block.pieces):
            continue
        for item, instead in zip(items, [block.markdown()] + [""] * len(items)):
            wanted[same(str(item.get("text") or ""))].append(instead)
        items[0]["text"] = "\n\n".join(piece for _, piece in block.pieces)
        if all(code for code, _ in block.pieces):
            items[0]["label"] = "code"
    if not wanted:
        return md

    def put(text: str, otherwise: str) -> str:
        found = wanted.get(same(text))
        return found.pop(0) if found else otherwise

    out, end = [], 0
    for fence in FENCE.finditer(md):
        out += [_paragraphs(md[end:fence.start()], put), put(fence["code"], fence[0])]
        end = fence.end()
    return "".join([*out, _paragraphs(md[end:], put)])


def _paragraphs(md: str, put) -> str:
    """docling escapes what Markdown would read in a text."""
    return "\n\n".join(put(re.sub(r"\\([\\`*_{}\[\]()#+.!|~-])", r"\1", html.unescape(part)), part) for part in md.split("\n\n"))


def titles_above(md: str, document: dict) -> str:
    """The Markdown, with the title of each block of code before it, if that is where it is in the page: docling always writes it after."""
    texts = document.get("texts") or []
    for item in texts:
        if item.get("label") != "code":
            continue
        for index in (str(ref.get("$ref") or "").rpartition("/")[2] for ref in item.get("captions") or []):
            title = texts[int(index)] if index.isdigit() and int(index) < len(texts) else {}
            places = [(one.get("prov") or [{}])[0] for one in (title, item)]
            if not title.get("text") or places[0].get("page_no") != places[1].get("page_no"):
                continue
            (_, above), (_, below) = (top_left(page_sizes(document), place) for place in places)
            if above[1] >= below[1]:
                continue
            blocks = list(FENCE.finditer(md))
            for n, block in enumerate(blocks):
                after = re.match(r"\s*" + re.escape(title["text"]) + r"[ \t]*(?=\n|\Z)", md[block.end():])
                if after:
                    # A code in two columns is two blocks, one after the other.
                    while n and not md[blocks[n - 1].end():blocks[n].start()].strip() and same(blocks[n - 1]["code"]) in same(str(item.get("text") or "")):
                        n -= 1
                    start = blocks[n].start()
                    md = f"{md[:start]}{title['text']}\n\n{md[start:block.end()]}{md[block.end() + after.end():]}"
                    break
    return md
