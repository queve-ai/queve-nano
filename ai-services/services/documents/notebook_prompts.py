"""The templates of the materials of a notebook (docs/design/notebooks.md, 8): what the model is asked for each kind,
the JSON schema of its answer (structured output: llama.cpp and vLLM keep the answer to it) and how its answer is
checked before it is shown. Each template has a version, kept with the material it made.

The model gets the sources as numbered fragments, as the chat does ([1], [2]…), and cites them with those numbers:
the app turns them into the same citations that open the viewer at the passage.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from queve_common.jobs import SHORT

from .texts import later, t

VERSION = "2026-12-27"

COMMON = ("Trabajas solo con las fuentes de un cuaderno de estudio, que recibes como fragmentos numerados. No añadas "
          "nada que no esté en ellas. Cita con el número del fragmento entre corchetes, como [3] o [2, 5], lo que "
          "saques de cada uno. Escribe en español, salvo que las fuentes y la persona usen otro idioma. Responde solo "
          "con el objeto JSON que se pide, sin texto alrededor.")


def _string(description: str = "") -> dict:
    return {"type": "string", **({"description": description} if description else {})}


def _list(items: dict, low: int = 1, high: int = 50) -> dict:
    return {"type": "array", "items": items, "minItems": low, "maxItems": high}


def _object(**properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


LEAF = _object(label=_string())
BRANCH = _object(label=_string(), children=_list(LEAF, 0, 8))
TOPIC = _object(label=_string(), children=_list(BRANCH, 0, 8))


@dataclass(frozen=True)
class Template:
    kind: str
    title: str                 # the title of a material of this kind, before the model gives its own
    instructions: str
    schema: dict
    max_tokens: int
    options: tuple[str, ...] = field(default=())    # the options that it takes (focus, difficulty, count…)


# An answer of each kind about a subject that is not in the sources, so that the model sees the shape that the schema
# asks (the small models write only citations without it, as the front of a card) and does not copy its content.
EXAMPLES: dict[str, dict] = {
    "overview": {"title": "La fotosíntesis", "summary": "Las fuentes explican cómo las plantas transforman la luz en "
                 "energía química [1] y qué papel tiene la clorofila [2].",
                 "questions": ["¿Qué papel tiene la clorofila?", "¿Qué produce la fotosíntesis?", "¿Dónde ocurre?"]},
    "study_guide": {"title": "Guía de la fotosíntesis", "markdown": "## Conceptos clave\n\n- **Clorofila:** el pigmento "
                    "que capta la luz [1].\n\n## Preguntas de repaso\n\n1. ¿Dónde ocurre? En los cloroplastos [2].\n\n"
                    "## Preguntas para desarrollar\n\n1. ¿Por qué depende la vida de la fotosíntesis?\n\n## Glosario\n\n"
                    "- **Estoma:** poro de la hoja por el que entra el dióxido de carbono [3]."},
    "briefing": {"title": "La fotosíntesis, para ponerse al día", "markdown": "## Resumen\n\nLas plantas producen su "
                 "alimento con la luz [1].\n\n## Temas principales\n\n### La fase luminosa\n\n- La clorofila capta la "
                 "luz [2].\n\n## Conclusiones\n\nSin luz no hay fotosíntesis [1]."},
    "faq": {"title": "Preguntas sobre la fotosíntesis", "items": [
        {"question": "¿Qué necesita una planta para la fotosíntesis?", "answer": "Luz, agua y dióxido de carbono [1]."}]},
    "timeline": {"title": "Historia del estudio de la fotosíntesis", "events": [
        {"date": "1779", "event": "Se descubre que las plantas necesitan luz para producir oxígeno [1]."}],
        "people": [{"name": "Jan Ingenhousz", "role": "Botánico que descubrió el papel de la luz"}]},
    "mind_map": {"title": "La fotosíntesis", "root": {"label": "Fotosíntesis", "children": [
        {"label": "Fase luminosa", "children": [{"label": "Clorofila"}, {"label": "Oxígeno"}]},
        {"label": "Fase oscura", "children": [{"label": "Ciclo de Calvin"}]}]}},
    "flashcards": {"title": "Repaso de la fotosíntesis", "cards": [
        {"front": "¿Dónde ocurre la fotosíntesis?", "back": "En los cloroplastos de las células vegetales [2]."}]},
    "quiz": {"title": "Repaso de la fotosíntesis", "questions": [
        {"question": "¿Dónde ocurre la fotosíntesis?", "options": ["En las raíces", "En los cloroplastos", "En el tallo",
                                                                 "En las flores"], "answer": 1,
         "hint": "Piensa en lo que hace verde a la hoja", "explanation": "Ocurre en los cloroplastos [2]."}]},
    "audio": {"title": "La luz que alimenta a las plantas", "turns": [
        {"speaker": "A", "text": "Hola, soy Álex, y hoy hablamos de la fotosíntesis."},
        {"speaker": "B", "text": "Y yo soy Dora. ¿Por qué es tan importante?"}]},
}


TEMPLATES: dict[str, Template] = {t.kind: t for t in [
    Template("overview", later("Notebook overview"),
             "Resume de qué tratan las fuentes en uno o dos párrafos, con sus ideas principales y sus citas; ponle un "
             "título breve al cuaderno (sin comillas) y propón tres preguntas que la persona podría hacer a sus "
             "fuentes.",
             _object(title=_string("Título breve del cuaderno"), summary=_string("Uno o dos párrafos, con citas"),
                     questions=_list(_string(), 3, 3)), 900),
    Template("study_guide", later("Study guide"),
             "Escribe una guía de estudio en Markdown con estas secciones: «Conceptos clave» (lista con una "
             "explicación breve de cada uno), «Preguntas de repaso» (de respuesta corta, cada una con su respuesta), "
             "«Preguntas para desarrollar» (sin respuesta) y «Glosario».",
             _object(title=_string(), markdown=_string("La guía en Markdown, con citas")), 2500, ("focus",)),
    Template("briefing", later("Briefing document"),
             "Escribe un documento informativo en Markdown para alguien que tiene que ponerse al día: un resumen al "
             "principio, los temas principales con sus puntos clave y lo más importante de cada uno, y las "
             "conclusiones. Incluye citas literales breves de las fuentes cuando ayuden.",
             _object(title=_string(), markdown=_string("El documento en Markdown, con citas")), 2500, ("focus",)),
    Template("faq", later("Frequently asked questions"),
             "Escribe las preguntas frecuentes que haría alguien que estudia estas fuentes, con sus respuestas "
             "breves y citadas.",
             _object(title=_string(), items=_list(_object(question=_string(), answer=_string()), 3, 20)), 2200,
             ("focus",)),
    Template("timeline", later("Timeline"),
             "Ordena en el tiempo los hechos que cuentan las fuentes, cada uno con su fecha tal como aparece "
             "(o aproximada, si las fuentes solo la dan así) y una frase citada; y lista las personas o entidades "
             "principales con su papel. Si las fuentes no tienen hechos fechados, devuelve las listas vacías.",
             _object(title=_string(), events=_list(_object(date=_string(), event=_string()), 0, 40),
                     people=_list(_object(name=_string(), role=_string()), 0, 20)), 2500, ("focus",)),
    Template("mind_map", later("Mind map"),
             "Organiza los temas de las fuentes en un mapa mental: un tema central, sus ramas principales y, debajo, "
             "sus subtemas, con etiquetas de pocas palabras y sin citas.",
             _object(title=_string(), root=TOPIC), 1500, ("focus",)),
    Template("flashcards", later("Flashcards"),
             "Escribe tarjetas de estudio: en el anverso, una pregunta o un concepto escrito con palabras, nunca solo "
             "una cita; en el reverso, la respuesta breve, con su cita.",
             _object(title=_string(), cards=_list(_object(front=_string(), back=_string()), 3, 40)), 2500,
             ("focus", "difficulty", "count")),
    Template("quiz", later("Quiz"),
             "Escribe un cuestionario de opción múltiple: cada pregunta con cuatro opciones, una sola correcta (su "
             "posición, de 0 a 3, en «answer»), una pista que no dé la respuesta y una explicación citada de por qué "
             "es la correcta.",
             _object(title=_string(), questions=_list(_object(question=_string(), options=_list(_string(), 4, 4),
                                                              answer={"type": "integer", "minimum": 0, "maximum": 3},
                                                              hint=_string(), explanation=_string()), 2, 30)),
             3500, ("focus", "difficulty", "count")),
    Template("audio", later("Audio overview"),
             "Escribe el guion de un episodio de pódcast en el que dos presentadores, A (Álex) y B (Dora), conversan "
             "sobre las fuentes con naturalidad: se presentan brevemente, se hacen preguntas, reaccionan a lo que dice el "
             "otro, ponen ejemplos de las fuentes y cierran con lo más importante. Cada intervención tiene al menos una "
             "frase completa, sin interjecciones sueltas de una o dos palabras: la reacción va dentro de la frase, como en "
             "«Exacto, y por eso las plantas necesitan luz». Escribe las siglas y los números como se pronuncian, sin "
             "Markdown, sin acotaciones ni efectos de sonido y sin citas: es para leerlo en voz alta.",
             _object(title=_string(), turns=_list(_object(speaker={"type": "string", "enum": ["A", "B"]},
                                                          text=_string()), 4, 200)),
             3000, ("focus", "format", "length")),
]}

# What the person can ask of each material (the forms of the panel «Studio»).
DIFFICULTIES = {"easy": "fácil", "medium": "media", "hard": "difícil"}
COUNTS = {"fewer": "pocas (unas 5)", "standard": "las habituales (unas 10)", "more": "muchas (unas 20)"}
FORMATS = {
    "deep_dive": ("Análisis en profundidad", "una conversación animada que analiza a fondo los temas de las fuentes y "
                                             "cómo se relacionan"),
    "brief": ("Resumen breve", "un repaso rápido de las ideas principales, para hacerse una idea en poco tiempo"),
    "critique": ("Crítica", "una revisión experta de las fuentes, con sus puntos fuertes, sus puntos débiles y cómo "
                            "mejorarlas"),
    "debate": ("Debate", "un debate entre los dos presentadores, que defienden perspectivas distintas sobre las "
                         "fuentes"),
}
LENGTHS = {"short": ("Más corto", 600), "default": ("Predeterminado", 1100), "long": ("Más largo", 1800)}


def clean_options(kind: str, options: dict) -> dict:
    """The options of a material, with their default values; what does not apply is dropped."""
    template = TEMPLATES[kind]
    out: dict = {}
    if "focus" in template.options:
        out["focus"] = " ".join(str(options.get("focus") or "").split())[:500]
    if "difficulty" in template.options:
        out["difficulty"] = options.get("difficulty") if options.get("difficulty") in DIFFICULTIES else "medium"
    if "count" in template.options:
        out["count"] = options.get("count") if options.get("count") in COUNTS else "standard"
    if "format" in template.options:
        out["format"] = options.get("format") if options.get("format") in FORMATS else "deep_dive"
    if "length" in template.options:
        out["length"] = options.get("length") if options.get("length") in LENGTHS else "default"
    return out


def instructions(kind: str, options: dict) -> str:
    """The system message of a material, with what the person asked."""
    template = TEMPLATES[kind]
    lines = [COMMON, "", template.instructions]
    if options.get("focus"):
        lines.append(f"Céntrate en esto, que es lo que pide la persona: {options['focus']}")
    if "difficulty" in options:
        lines.append(f"Dificultad: {DIFFICULTIES[options['difficulty']]}.")
    if "count" in options:
        lines.append(f"Cuántas: {COUNTS[options['count']]}.")
    if "format" in options:
        name, what = FORMATS[options["format"]]
        lines.append(f"Formato del episodio: {name.lower()}, {what}.")
    if "length" in options:
        lines.append(f"Extensión del guion: unas {LENGTHS[options['length']][1]} palabras en total.")
    lines.append("Forma de la respuesta, con un ejemplo inventado sobre otro tema (escribe la tuya con lo que digan las "
                 f"fuentes, sin copiar nada del ejemplo, tampoco su título): {json.dumps(EXAMPLES[kind], ensure_ascii=False)}")
    return "\n".join(lines)


def max_tokens(kind: str, options: dict) -> int:
    if kind == "audio":
        return int(LENGTHS[options.get("length", "default")][1] * 2.2) + 200
    if options.get("count") == "more":
        return int(TEMPLATES[kind].max_tokens * 1.6)
    return TEMPLATES[kind].max_tokens


def response_format(kind: str) -> dict:
    return {"type": "json_schema", "json_schema": {"name": kind, "strict": True, "schema": TEMPLATES[kind].schema}}


# -- Checking the answer --------------------------------------------------------------------------------------

class Invalid(ValueError):
    """The answer of the model does not have the shape of its material."""


CITATIONS = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")


def _text(value, limit: int = 20_000) -> str:
    return str(value or "").strip()[:limit]


def _bare(value, limit: int) -> str:
    """A text that does not cite (the front of a card, a question, an option, a topic): without citations; a small
    model sometimes writes only the citation there."""
    return CITATIONS.sub("", str(value or "")).strip()[:limit]


def _items(value, limit: int) -> list:
    return [v for v in value if isinstance(v, dict)][:limit] if isinstance(value, list) else []


def _node(value, depth: int) -> dict | None:
    if not isinstance(value, dict) or not _bare(value.get("label"), 200):
        return None
    children = [n for n in (_node(c, depth + 1) for c in (value.get("children") or [])[:12]) if n] if depth < 3 else []
    return {"label": _bare(value.get("label"), 200), "children": children}


# Turns that only say that the other one is heard: without them nothing is lost.
FILLERS = {"exacto", "exactamente", "claro", "claro que sí", "vale", "ya", "ya veo", "ajá", "eso es", "así es", "por supuesto", "desde luego",
           "cierto", "es cierto", "correcto", "bien", "muy bien", "genial", "perfecto", "vaya", "anda", "qué interesante", "interesante",
           "y eso", "y eso por qué", "por qué", "de verdad", "en serio", "sí", "sí claro", "totalmente", "entiendo"}


def _whole_turns(turns: list[dict]) -> list[dict]:
    """The script without turns of one or two words, which the voice does not say well (docs/design/speech-and-images.md, 5.3): a
    filler goes, unless it answers a question, and another one goes with that beside it of the same presenter. If there is none, it
    stays: with one further away it would be said out of its place. What is said is what the app shows."""
    out: list[dict] = []
    for turn in turns:
        text, last = turn["text"], out[-1] if out else None
        words = " ".join(re.findall(r"\w+", text.lower()))
        if words in FILLERS and not (last and last["text"].rstrip("»\"' ").endswith("?")):
            continue
        if last and last["speaker"] == turn["speaker"] and min(len(text), len(last["text"])) < SHORT:
            end = "" if last["text"][-1] in ".,;:!?…»\"" else "."
            out[-1] = {**last, "text": f"{last['text']}{end} {text}"}
        else:
            out.append(turn)
    return out if len(out) > 1 else turns


def _not_copied(kind: str, data: dict) -> dict:
    """What the model copied from the example of its kind goes (a small model copies its title): its texts, and the
    items equal to those of the example."""
    example = EXAMPLES.get(kind, {})
    data = dict(data)
    for name in ("title", "summary", "markdown"):
        if name in example and str(data.get(name) or "").strip() == example[name]:
            data[name] = ""
    for name, key in (("cards", "front"), ("questions", "question"), ("items", "question")):
        shown = {i.get(key) for i in example.get(name, []) if isinstance(i, dict)}
        if isinstance(data.get(name), list) and shown:
            data[name] = [i for i in data[name] if not (isinstance(i, dict) and i.get(key) in shown)]
    return data


def check(kind: str, data: dict) -> dict:
    """The result of a material from the JSON of the model, with only what the app paints, each text cut. Raises
    Invalid if what matters is missing."""
    if not isinstance(data, dict):
        raise Invalid(t("it is not an object"))
    if kind in EXAMPLES and data != EXAMPLES[kind]:
        data = _not_copied(kind, data)
    title = _text(data.get("title"), 200)
    if kind == "overview":
        summary = _text(data.get("summary"), 6000)
        if not summary:
            raise Invalid(t("the overview is missing"))
        questions = [_text(q, 300) for q in (data.get("questions") or []) if _text(q, 300)][:3]
        return {"title": title, "summary": summary, "questions": questions}
    if kind in ("study_guide", "briefing"):
        markdown = _text(data.get("markdown"), 40_000)
        if not markdown:
            raise Invalid(t("the text is missing"))
        return {"title": title, "markdown": markdown}
    if kind == "faq":
        items = [{"question": _bare(i.get("question"), 500), "answer": _text(i.get("answer"), 3000)}
                 for i in _items(data.get("items"), 30)]
        items = [i for i in items if i["question"] and i["answer"]]
        if not items:
            raise Invalid(t("there are no questions"))
        return {"title": title, "items": items}
    if kind == "timeline":
        events = [{"date": _text(e.get("date"), 100), "event": _text(e.get("event"), 1000)}
                  for e in _items(data.get("events"), 60)]
        people = [{"name": _text(p.get("name"), 200), "role": _text(p.get("role"), 500)}
                  for p in _items(data.get("people"), 30)]
        return {"title": title, "events": [e for e in events if e["event"]], "people": [p for p in people if p["name"]]}
    if kind == "mind_map":
        root = _node(data.get("root"), 0)
        if root is None:
            raise Invalid(t("the central topic is missing"))
        return {"title": title or root["label"], "root": root}
    if kind == "flashcards":
        cards = [{"front": _bare(c.get("front"), 500), "back": _text(c.get("back"), 2000)}
                 for c in _items(data.get("cards"), 60)]
        cards = [c for c in cards if c["front"] and c["back"]]
        if not cards:
            raise Invalid(t("there are no flashcards"))
        return {"title": title, "cards": cards}
    if kind == "quiz":
        questions = []
        for q in _items(data.get("questions"), 40):
            options = [_bare(o, 500) for o in (q.get("options") or [])][:6]
            answer = q.get("answer")
            if not _bare(q.get("question"), 1000) or not all(options) or len(options) < 2 or not isinstance(answer, int) \
                    or not 0 <= answer < len(options):
                continue
            questions.append({"question": _bare(q.get("question"), 1000), "options": options, "answer": answer,
                              "hint": _text(q.get("hint"), 500), "explanation": _text(q.get("explanation"), 2000)})
        if not questions:
            raise Invalid(t("there are no questions"))
        return {"title": title, "questions": questions}
    if kind == "audio":
        turns = [{"speaker": "B" if t.get("speaker") == "B" else "A", "text": _text(t.get("text"), 3000)}
                 for t in _items(data.get("turns"), 300)]
        turns = _whole_turns([t for t in turns if t["text"]])
        if len(turns) < 2:
            raise Invalid(t("the script is empty"))
        return {"title": title, "turns": turns}
    raise Invalid(t("unknown kind: {0}", kind))
