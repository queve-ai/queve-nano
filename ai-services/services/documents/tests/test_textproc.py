"""Conversion rules, anchors, chunking by structure and by articles, warnings and the viewer."""

from documents import textproc

NORM = """# Normativa de TFG

<!-- page 1 -->

TÍTULO I. Disposiciones generales

**Artículo 1. Objeto**

Esta norma regula el trabajo de fin de grado.

Artículo 2. Convocatorias

Hay dos convocatorias por curso, salvo lo dispuesto en el artículo 5.

<!-- page 2 -->

## Artículo 5. Excepciones

Se puede pedir una convocatoria extraordinaria.

Disposición final primera. Entrada en vigor

Entra en vigor al día siguiente.
"""


def test_norms_get_one_heading_and_anchor_per_article():
    md = textproc.normalise(NORM, norms=True)
    anchors = [h.anchor for h in textproc.headings(md)]
    assert anchors == ["normativa-de-tfg", "titulo-i-disposiciones-generales", "art-1", "art-2", "art-5",
                       "disp-final-1"]
    assert "##### Artículo 1. Objeto" in md and "## TÍTULO I. Disposiciones generales" in md


def test_a_paragraph_that_starts_with_articulo_is_not_a_heading():
    md = textproc.normalise("# N\n\nArtículo 3 establece que los plazos se cuentan en días hábiles, salvo que la "
                            "convocatoria diga otra cosa, y que el cómputo empieza al día siguiente de la publicación, "
                            "como se ha hecho siempre en esta universidad y en las demás.\n", norms=True)
    assert [h.anchor for h in textproc.headings(md)] == ["n"]


def test_chunks_by_article_with_path_page_and_references():
    md = textproc.normalise(NORM, norms=True)
    pieces = textproc.chunk(md, norms=True)
    by_anchor = {p.anchor: p for p in pieces}
    assert by_anchor["art-2"].heading_path == "Normativa de TFG > TÍTULO I. Disposiciones generales > Artículo 2. Convocatorias"
    assert by_anchor["art-2"].page == 1 and by_anchor["art-5"].page == 2
    assert by_anchor["art-2"].refs == ["art-5"]
    assert all("@@PAGE" not in p.text for p in pieces)


def test_long_sections_are_split_near_the_target_and_short_ones_kept():
    body = "\n\n".join(f"Párrafo {i}. " + "texto " * 60 for i in range(12))
    md = f"# Tema 3.2 Enrutamiento\n\n{body}\n\n## Tema 3.3 Otra\n\nCorta.\n"
    pieces = textproc.chunk(md, target=800, maximum=1500)
    assert {p.anchor for p in pieces} == {"tema-3-2", "tema-3-3"}
    assert all(len(p.text) <= 1500 for p in pieces)
    assert len([p for p in pieces if p.anchor == "tema-3-2"]) >= 3


def test_page_breaks_of_docling_become_page_marks():
    md = textproc.normalise("uno<!-- page-break -->dos<!-- page-break -->tres")
    assert textproc.PAGE_MARK.findall(md) == ["1", "2", "3"]


def test_warnings_of_the_review():
    md = textproc.normalise("<!-- page 1 -->\n\nTexto suficiente " * 3 + "\n\n<!-- page 2 -->\n\n<!-- image -->\n\n"
                            "| a | b |\n|---|---|\n| 1 | 2 |\n")
    found = " ".join(textproc.warnings(md, converter="docling", ocr=True))
    assert "Páginas casi sin texto: 2" in found
    assert "tabla" in found and "OCR" in found and "figura" in found and "no tiene títulos" in found


def test_a_figure_with_its_description_is_not_warned_of():
    md = "# Sedes\n\n<!-- image -->\n\nDescripción de la figura: Un gráfico de barras.\n\n"
    assert "figura" not in " ".join(textproc.warnings(md, converter="docling"))
    assert "1 figura(s) sin descripción" in " ".join(textproc.warnings(md + "<!-- image -->\n\nOtro texto.\n", converter="docling"))


def test_viewer_escapes_html_drops_remote_images_and_keeps_anchors():
    md = ("# Título\n\n<script>alert(1)</script>\n\n![foto](https://tracker.example/x.png) ![local](img/a.png)\n\n"
          "[malo](javascript:alert(1)) [bueno](https://example.org)\n\n<!-- page 3 -->\n")
    html = textproc.render(md, asset_url=lambda src: f"/assets/{src}")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "tracker.example" not in html and "[imagen: foto]" in html and 'src="/assets/img/a.png"' in html
    assert 'href="javascript' not in html and 'rel="noopener noreferrer"' in html
    assert 'id="titulo"' in html and 'id="p-3"' in html


def test_section_text_and_outline():
    md = textproc.normalise(NORM, norms=True)
    title, text = textproc.section_text(md, "art-5")
    assert title == "Artículo 5. Excepciones" and "extraordinaria" in text and "Disposición" not in text
    assert textproc.outline(md, 2)[1]["anchor"] == "titulo-i-disposiciones-generales"


SLIDES = """<!-- page 7 -->

## Nacimiento de la web Nacimiento de la web

## Internet

El servidor espera peticiones.

<!-- page 8 -->

## Nacimiento de la web Nacimiento de la web

## Internet

El servidor escucha en un puerto.

<!-- page 9 -->

## Nacimiento de la web Nacimiento de la web

## Protocolos y formatos

El protocolo es http.

<!-- page 10 -->

## Otro tema

## Internet

Otra cosa.
"""


def test_the_headings_repeated_on_every_page_of_some_slides_are_one_section():
    """A deck repeats the title of its section on every slide (docling also writes it twice on one line): one section
    per title, not one per slide, or the text is cut in tiny fragments and the outline is the same line many times."""
    md = textproc.normalise(SLIDES)
    assert [(h.level, h.title) for h in textproc.headings(md)] == [
        (2, "Nacimiento de la web"), (2, "Internet"), (2, "Protocolos y formatos"), (2, "Otro tema"), (2, "Internet")]
    internet = textproc.section_text(md, "internet")[1]
    assert "espera peticiones" in internet and "puerto" in internet and "@@PAGE" not in internet
    assert "<!-- page 8 -->" in md                       # the pages are kept, for the citations


def test_a_norm_keeps_its_headings():
    md = textproc.normalise(NORM, norms=True)
    assert len(textproc.headings(md)) == len(textproc.headings(textproc.normalise(NORM, norms=True)))
    assert [h.anchor for h in textproc.headings(md)][-1].startswith("disp-final")
