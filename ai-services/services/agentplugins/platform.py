"""The skills of the platform (docs/design/skills.md): the same in every project, defined here.
Each owner chooses which of them their project offers; a new project offers them all.

They were the predefined assistants of the chat (entries of its selector with fixed
instructions) until 27/11/2026. The description says when to use each one: the model reads it
to decide, also when the person does not name the skill.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlatformSkill:
    name: str
    title: str
    description: str
    instructions: str
    platform: bool = True


PLATFORM: list[PlatformSkill] = [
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

BY_NAME = {s.name: s for s in PLATFORM}
