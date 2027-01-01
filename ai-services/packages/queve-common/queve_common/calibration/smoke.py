"""The smoke test of a load: that it answers what it should with the options that it is served with, not that its health
check answers. An engine may be fast and answer nonsense, have its parser of tools wrong, or spend in reasoning every token
that it may write (docs/design/runner-placement.md, 3.1)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..texts import Texts
from .client import Endpoint, Halt

t = Texts(Path(__file__).resolve().parents[1])

# The servers of language models: the others, by their ready path, until their own tests come with their bundles.
LLM_SERVERS = ("vllm", "llamacpp", "lmdeploy")
MAX_TOKENS = 1024
SCHEMA = {"type": "object", "properties": {"asignatura": {"type": "string"}, "creditos": {"type": "integer"}},
          "required": ["asignatura", "creditos"], "additionalProperties": False}
TOOL = {"type": "function", "function": {
    "name": "consultar_horario", "description": "Devuelve el horario de una asignatura",
    "parameters": {"type": "object", "properties": {"asignatura": {"type": "string"}}, "required": ["asignatura"]}}}


def _chat(endpoint: Endpoint, halt: Halt, asked: str, **more) -> tuple[dict, str]:
    """(the message, what it says without its reasoning); ValueError if it says nothing that can be used."""
    answer = endpoint.post("/v1/chat/completions", {
        "model": endpoint.model, "temperature": 0, "max_tokens": MAX_TOKENS,
        "messages": [{"role": "user", "content": asked}], **more}, min(120, max(halt.left(), 1)))
    choice = (answer.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    said = re.sub(r"(?s)^.*</think>", "", message.get("content") or "").strip()
    if not said and not message.get("tool_calls"):
        raise ValueError(t("cut: the reasoning takes all its tokens") if choice.get("finish_reason") == "length"
                         else t("empty"))
    return message, said


def llm(endpoint: Endpoint, halt: Halt, tools: bool) -> str:
    """Why it does not pass; "" if it does."""
    test = t("the answer")
    try:
        _, said = _chat(endpoint, halt, "Responde solo con la palabra OK.")
        if not re.search(r"\bok\b", said, re.I):
            return t("an answer that is not the one asked for: {0}", f"{said[:80]!r}")
        test = t("the answer in JSON")
        _, said = _chat(endpoint, halt, "La ficha de Bases de Datos, de 6 créditos.",
                        response_format={"type": "json_schema", "json_schema": {"name": "ficha", "schema": SCHEMA}})
        card = json.loads(said)
        if not isinstance(card, dict) or not isinstance(card.get("asignatura"), str) \
                or type(card.get("creditos")) is not int or set(card) != set(SCHEMA["required"]):
            return t("a JSON that does not follow its schema: {0}", f"{said[:80]!r}")
        if tools:
            test = t("the call to a tool")
            message, _ = _chat(endpoint, halt, "¿Cuál es el horario de Bases de Datos? Usa la herramienta "
                                               "consultar_horario.", tools=[TOOL], tool_choice="auto")
            calls = message.get("tool_calls") or []
            if not calls:
                return t("it does not call the tool that it is asked to")
            function = calls[0].get("function") or {}
            if function.get("name") != "consultar_horario" or "asignatura" not in json.loads(function.get("arguments") or ""):
                return t("a call to a tool that is wrong")
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return f"{test}: {str(e)[:150] or type(e).__name__}"
    return ""


def vectors(endpoint: Endpoint, halt: Halt) -> str:
    try:
        answer = endpoint.post("/v1/embeddings", {"model": endpoint.model, "input": ["la nota final", "un horario"]},
                               min(120, max(halt.left(), 1)))
        found = [d.get("embedding") for d in answer.get("data") or []]
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return t("the vector: {0}", str(e)[:150])
    if len(found) != 2 or not all(isinstance(v, list) and any(v) for v in found):
        return t("without the vectors asked for")
    return t("the same vector for two different texts") if found[0] == found[1] else ""


def test(server: str, options: dict, endpoint: Endpoint, halt: Halt, tools: bool = False) -> str:
    if server not in LLM_SERVERS:
        return ""
    return vectors(endpoint, halt) if options.get("runner") == "pooling" else llm(endpoint, halt, tools)
