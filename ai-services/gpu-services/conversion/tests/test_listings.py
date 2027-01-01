"""The code of a PDF keeps its lines and its indentation (executor/listings.py), with PDFs made here, letter by letter."""

import json

import httpx
import pytest
from queve_common.executors import base as handlers

from executor import convert, listings  # noqa: F401 - convert registers the steps

CODE = "def pares(n):\n    for i in range(n):\n        if i % 2 == 0:\n            yield i\n\nprint(list(pares(9)))"
HEIGHT, SIZE, LEFT, TOP = 800, 10, 100, 700


def pdf(path, code=CODE, font="Courier", spaces=True):
    """`spaces`: the indentation goes as spaces; without them, each line starts where it has to, as LaTeX does."""
    drawn = []
    for n, line in enumerate(code.split("\n")):
        bare = line.lstrip()
        x = LEFT if spaces else LEFT + (len(line) - len(bare)) * 6
        text = (line if spaces else bare).replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        if bare:
            drawn.append(f"BT /F1 {SIZE} Tf {x} {TOP - n * 12} Td ({text}) Tj ET")
    stream = "\n".join(drawn).encode("cp1252")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 {HEIGHT}] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>".encode(),
               b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
               f"<< /Type /Font /Subtype /Type1 /BaseFont /{font} /Encoding /WinAnsiEncoding >>".encode()]
    out, places = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % place for place in places)
    path.write_bytes(out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % start)
    return path


def read(code: str, lines: int = 7) -> tuple[str, dict]:
    """What docling says of it: in one line, in a box."""
    joined = " ".join(code.split())
    box = {"l": LEFT, "t": TOP + SIZE, "r": 400, "b": TOP - lines * 12, "coord_origin": "BOTTOMLEFT"}
    return f"# Tema\n\n```\n{joined}\n```\n\nY `i` es par.", {
        "pages": {"1": {"page_no": 1, "size": {"width": 600, "height": HEIGHT}}},
        "texts": [{"label": "code", "text": joined, "prov": [{"page_no": 1, "bbox": box}]}]}


@pytest.mark.parametrize("spaces", [True, False])
def test_the_code_is_as_in_the_page(tmp_path, spaces):
    md, document = read(CODE)
    assert listings.keep_shape(pdf(tmp_path / "a.pdf", spaces=spaces), md, document) == f"# Tema\n\n```\n{CODE}\n```\n\nY `i` es par."
    assert document["texts"][0]["text"] == CODE


def test_with_letters_of_several_widths_the_margins_grow_with_each_level(tmp_path):
    md, document = read(CODE)
    listings.keep_shape(pdf(tmp_path / "a.pdf", font="Helvetica", spaces=False), md, document)
    found = document["texts"][0]["text"].split("\n")
    assert [line.strip() for line in found] == [line.strip() for line in CODE.split("\n")]
    margins = [len(line) - len(line.lstrip()) for line in found]
    assert margins[0] == margins[5] == 0 < margins[1] < margins[2] < margins[3]


def test_the_letters_are_those_of_docling(tmp_path):
    """A listing may have curly quotes, which no language takes, and docling writes the straight ones."""
    md, document = read("if a:\n    print('b')", 2)
    listings.keep_shape(pdf(tmp_path / "a.pdf", "if a:\n    print(’b’)"), md, document)
    assert document["texts"][0]["text"] == "if a:\n    print('b')"


@pytest.mark.parametrize("drawn", ["", "def otra(n):\n    return n"])
def test_what_is_not_read_alike_stays_as_it_came(tmp_path, drawn):
    """A scanned page, or a box that is not of that code."""
    md, document = read(CODE)
    assert listings.keep_shape(pdf(tmp_path / "a.pdf", drawn), md, document) == md


def test_a_document_that_is_not_a_pdf_or_is_broken_stays_as_it_came(tmp_path):
    md, document = read(CODE)
    for content in (b"PK\x03\x04", b"%PDF-1.4 broken"):
        (tmp_path / "a").write_bytes(content)
        assert listings.keep_shape(tmp_path / "a", md, document) == md


def test_a_conversion_brings_it_in_the_markdown_and_in_its_elements(tmp_path):
    md, document = read(CODE)
    source = pdf(tmp_path / "input")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(
        200, json={"document": {"md_content": md, "json_content": document}, "status": "success", "errors": []})))
    ctx = handlers.Context(part={"id": 1, "params": {"filename": "a.pdf", "elements": True, "layout": True}}, input=source,
                           slot={"url": "http://docling:5001", "server": "docling"}, work=tmp_path, models=client)
    out, _ = handlers.HANDLERS["document.convert"](ctx)
    found = json.loads(out.read_text())
    assert CODE in found["markdown"] and found["elements"]["items"][0]["text"] == CODE
