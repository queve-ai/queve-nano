"""The code of a PDF keeps its lines and its indentation (executor/listings.py), with PDFs made here, letter by letter."""

import json
import re
from pathlib import Path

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


# -- What docling 1.43 answered to three PDFs (listings/): a listing that goes on in the next page, two columns, and the text around -----

PAIRS = """def bigramas(tokens):

    pares = []
    for i in range(len(tokens) - 1):
        izquierda = tokens[i]
        derecha = tokens[i + 1]
        pares.append((izquierda, derecha))
    return pares"""
COUNT = ['''def contar(corpus, normalizar=True):
    """Cuenta los bigramas de un corpus."""
    total = {}
    for frase in corpus:
        for tok in bigramas(frase):
            if tok not in total:
                total[tok] = 0''', """            total[tok] += 1
    if normalizar:
        suma = sum(total.values())
        for tok in total:
            total[tok] /= suma
    return total"""]
FAST = """def rapido(tokens):
    siguientes = tokens[1:]
    return list(
        zip(tokens, siguientes)
    )"""


def answered(name: str) -> tuple[str, list[str]]:
    folder = Path(__file__).parent / "listings"
    said = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    md = listings.keep_shape(folder / f"{name}.pdf", said["md_content"], said["json_content"])
    return md, re.findall(r"^```\n(.*?)\n```$", md, re.M | re.S)


@pytest.mark.parametrize("name", ["numbered", "plain"])
def test_each_listing_is_whole_with_numbers_or_without_them(name):
    """Without the numbers, docling gives one as text, and puts the paragraph that follows another inside it."""
    md, code = answered(name)
    # In one of them docling takes twenty equal lines for a code: that is what it says, and it stays.
    assert [one for one in code if not one.startswith("Un bigrama es")] == [PAIRS, *COUNT, PAIRS, FAST]
    assert "```\n\nListado 1. La función bigramas.\n\n" in md and md.count("Un bigrama es un par") == 20


def test_a_block_inside_another_and_one_that_goes_on_after_a_text():
    _, code = answered("crossed")
    assert len(code) == 5 and code[0].startswith('def bigramas(tokens):\n    """Devuelve la lista') and "\n    return pares\n\n\nclass Tokenizador:\n    def" in code[0]
    assert code[1].endswith("\n                tok = tok.lower()") and code[2].startswith("            total[tok] += 1\n    if normalizar:\n        comun")
    assert not re.search(r"^ *\d", "\n".join(code), re.M)


def test_the_listings_of_latex():
    """Their letters are further apart than they are wide, and two columns go on in the next page, each one under its own."""
    _, code = answered("latex")
    assert code[0].startswith("def bigramas(tokens):\n    \"\"\"Devuelve la lista de bigramas de una secuencia de tokens.\"\"\"\n    pares = []\n    for i in range")
    assert "comun = total.most_common(10)\n        return {t: n for t, n in comun}" in code[1]
    assert code[2:] == ["def es_palabra(t):\n    if not t:\n        return False\n    for ch in t:\n        if not ch.isalpha():",
                        "            return False\n    return True",
                        "def limpiar(tokens):\n    salida = []\n    for t in tokens:\n        t = t.strip()",
                        "        if es_palabra(t):\n            salida.append(t)\n    return salida"]


def test_a_document_written_with_letters_of_one_width_is_not_code(tmp_path):
    text = "Querida Ana:\nte escribo a máquina\ndesde la biblioteca."
    md, document = read(text, 3)
    md = "# Carta\n\n" + " ".join(text.split())
    document["texts"][0]["label"] = "text"
    assert listings.keep_shape(pdf(tmp_path / "a.pdf", text), md, document) == md


@pytest.mark.parametrize(("top", "expected"), [(700, "Listado 1. Suma\n\n```\na = 1\n```\n\nDespués"), (300, "```\na = 1\n```\n\nListado 1. Suma\n\nDespués")])
def test_the_title_of_a_block_goes_where_it_is_in_the_page(top, expected):
    from executor.listings import titles_above

    def at(high):
        return [{"page_no": 1, "bbox": {"l": 10, "t": high, "r": 90, "b": high - 10, "coord_origin": "BOTTOMLEFT"}}]
    document = {"pages": {"1": {"page_no": 1, "size": {"width": 600, "height": 800}}},
                "texts": [{"label": "code", "text": "a = 1", "captions": [{"$ref": "#/texts/1"}], "prov": at(600)}, {"label": "caption", "text": "Listado 1. Suma", "prov": at(top)}]}
    assert titles_above("```\na = 1\n```\n\nListado 1. Suma\n\nDespués", document) == expected


def test_the_title_of_a_code_in_two_columns_goes_before_both():
    """And not before the block of another one, that is just above."""
    from executor.listings import titles_above

    def at(high):
        return [{"page_no": 1, "bbox": {"l": 10, "t": high, "r": 90, "b": high - 10, "coord_origin": "BOTTOMLEFT"}}]
    document = {"pages": {"1": {"page_no": 1, "size": {"width": 600, "height": 800}}},
                "texts": [{"label": "code", "text": "otro = 0", "prov": at(700)}, {"label": "code", "text": "a = 1\nb = 2", "captions": [{"$ref": "#/texts/2"}], "prov": at(500)},
                          {"label": "caption", "text": "Listado 3", "prov": at(600)}]}
    other, left, right = "```\notro = 0\n```", "```\na = 1\n```", "```\nb = 2\n```"
    assert titles_above(f"{other}\n\n{left}\n\n{right}\n\nListado 3", document) == f"{other}\n\nListado 3\n\n{left}\n\n{right}"
