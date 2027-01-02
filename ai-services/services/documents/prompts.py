"""The instructions of what the AI does with each document of a batch (docs/design/documents-service.md, 3.2): the
summary, from those of the platform skill «resumir» adapted to a whole document, and the reading card of an article.
They have a version, which goes in the LEEME.md of the ZIP, to cite it in the methodology of a work."""

from __future__ import annotations

VERSION = "2026-11-29"

SUMMARY = (
    "Resume el documento entero que viene a continuación, en castellano:\n"
    "1. Empieza por una frase que diga de qué trata el documento.\n"
    "2. Sigue con su estructura: sus partes y lo esencial de cada una, en una lista breve.\n"
    "3. Si procede, sus conclusiones.\n"
    "Pon entre paréntesis la página de lo que digas, (pág. N), según las marcas <!-- page N --> del texto.\n"
    "No inventes información que no esté en el documento. Escribe solo el resumen, sin introducciones.")

SECTION = (
    "Esto es una parte de un documento más largo. Resume esta parte en castellano, en un párrafo breve, con la "
    "página de lo que digas entre paréntesis, (pág. N), según las marcas <!-- page N --> del texto. No inventes "
    "nada. Escribe solo el resumen.")

JOIN = (
    "Estos son los resúmenes de las partes de un documento, en su orden. Escribe el resumen del documento entero, "
    "en castellano: empieza por una frase que diga de qué trata y sigue con su estructura en una lista breve, "
    "conservando las páginas entre paréntesis. No inventes nada. Escribe solo el resumen.")

# The reading card of an article: the first step of the extraction of data of a systematic review.
CARD_FIELDS = [
    ("objetivo", "Pregunta u objetivo"),
    ("metodo", "Método"),
    ("datos", "Datos o muestra"),
    ("resultados", "Resultados principales"),
    ("limitaciones", "Limitaciones"),
]

CARD = (
    "Lee el artículo y rellena su ficha de lectura en castellano. Responde solo con un objeto JSON con estas claves: "
    + ", ".join(f'"{key}" ({label.lower()})' for key, label in CARD_FIELDS) + ". "
    'Cada clave tiene un objeto {"valor": un texto breve, "pagina": el número de la página de la que sale, según las '
    'marcas <!-- page N --> del texto, o null}. Si el artículo no lo dice, "valor": "No consta". No inventes nada.')


def ai_params(summary: bool, card: bool, max_chars: int) -> dict:
    """What the part documents.ai needs (executor/steps.py): the tasks and their instructions."""
    return {"summary": summary, "card": card, "max_chars": max_chars, "max_tokens": 1200, "version": VERSION,
            "prompts": {"summary": SUMMARY, "section": SECTION, "join": JOIN, "card": CARD}}
