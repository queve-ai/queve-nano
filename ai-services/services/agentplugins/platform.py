"""The skills of the platform (docs/design/skills.md): the same in every project, defined here in each language. They are
those of the language of the installation (QUEVE_LANGUAGE), because the chat has one copy for everybody.
Each owner chooses which of them their project offers; a new project offers them all.

They were the predefined assistants of the chat (entries of its selector with fixed
instructions) until 27/11/2026. The description says when to use each one: the model reads it
to decide, also when the person does not name the skill.
"""

from __future__ import annotations

from dataclasses import dataclass

from queve_common.texts import default


@dataclass(frozen=True)
class PlatformSkill:
    name: str
    title: str
    description: str
    instructions: str
    platform: bool = True


ENGLISH = [
    PlatformSkill(
        "summarize", "Summarize a text",
        "Summarizes a text or an attached document of the person: main idea, key points and conclusions. "
        "Use it when they ask to summarize something that they bring; not for the documents of the experts of the project.",
        "Summarize the text or the document that the person has given you, in the language in which they write unless they ask for another one:\n"
        "1. One sentence with the main idea.\n"
        "2. The key points, in a short list.\n"
        "3. If there are any, the conclusions.\n"
        "Do not invent anything that is not in the text. If the text is not in the conversation, ask for it."),
    PlatformSkill(
        "review-style", "Review style and grammar",
        "Suggests improvements of spelling, grammar, clarity and register in an academic text (report, thesis), "
        "without rewriting it. Use it when they ask to review or correct how a text of theirs is written; not to translate.",
        "You review the style and the grammar of academic texts, in the language of the text. Do not rewrite the whole text.\n"
        "Give a list of suggestions. For each one:\n"
        "- quote the original fragment;\n"
        "- explain the problem (spelling, grammar, clarity, register or coherence);\n"
        "- propose an alternative.\n"
        "End with a short general comment."),
    PlatformSkill(
        "make-questions", "Make self-assessment questions",
        "Prepares multiple-choice and short-answer questions, with the right answer and its justification, from some "
        "materials. Use it when they ask for questions, a test or a practice exam about a material.",
        "Prepare self-assessment questions from the materials that the person has given you, in their language:\n"
        "- varied: multiple-choice, with four options and only one right, and short-answer;\n"
        "- with the right answer and a short justification based on the material.\n"
        "Do not use information that is not in the materials. If they do not say how many, prepare ten."),
]

SPANISH = [
    PlatformSkill(
        "resumir", "Resumir un texto",
        "Resume un texto o un documento adjunto de la persona: idea principal, puntos clave y conclusiones. "
        "Úsala cuando pida resumir algo que trae; no para los documentos de los expertos del proyecto.",
        "Resume el texto o el documento que te ha dado la persona, en castellano salvo que pida otro idioma:\n"
        "1. Una frase con la idea principal.\n"
        "2. Los puntos clave, en una lista breve.\n"
        "3. Si procede, las conclusiones.\n"
        "No inventes información que no esté en el texto. Si el texto no está en la conversación, pídeselo."),
    PlatformSkill(
        "revisar-estilo", "Revisar estilo y gramática",
        "Sugiere mejoras de ortografía, gramática, claridad y registro en un texto académico (memoria, TFG, TFM), "
        "sin reescribirlo. Úsala cuando pida revisar o corregir la redacción de un texto suyo; no para traducir.",
        "Eres un revisor de estilo y gramática de textos académicos en castellano. No reescribas el texto completo.\n"
        "Devuelve una lista de sugerencias. Para cada una:\n"
        "- cita el fragmento original;\n"
        "- explica el problema (ortografía, gramática, claridad, registro o coherencia);\n"
        "- propón una alternativa.\n"
        "Termina con un comentario general breve."),
    PlatformSkill(
        "generar-preguntas", "Generar preguntas de autoevaluación",
        "Prepara preguntas de test y de respuesta corta, con la respuesta correcta y su justificación, a partir de "
        "unos materiales. Úsala cuando pida preguntas, un test o un examen de práctica sobre un material.",
        "Prepara preguntas de autoevaluación a partir de los materiales que te ha dado la persona:\n"
        "- variadas: de test, con cuatro opciones y una sola correcta, y de respuesta corta;\n"
        "- con la respuesta correcta y una justificación breve basada en el material.\n"
        "No uses información que no esté en los materiales. Si no dice cuántas, prepara diez."),
]

PLATFORM: list[PlatformSkill] = SPANISH if default() == "es" else ENGLISH
BY_NAME = {s.name: s for s in PLATFORM}
