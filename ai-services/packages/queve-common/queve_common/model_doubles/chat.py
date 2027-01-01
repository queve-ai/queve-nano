"""What the double of an LLM answers, at once and always the same for the same request (what the tests and the probes
of queve need of an answer with sense; docs/design/software-architecture.md, 2.17):

- with `response_format` json_schema, a JSON that holds with the schema (as vLLM and llama.cpp guide it), with the
  words of the request in its texts; with json_object, an object (that of the review of video and music, if it is it);
- with tools, plain text, as a small model that does not call them; a call only when `tool_choice` asks for one
  (a function, or "required") or the person asks for it by its name («usa la herramienta <name>», as the smoke test of a
  calibration), with its required arguments; after the result of a tool, an answer that quotes it;
- with the fragments of the documents of an expert or a notebook (in a system message), the first one, cited [1];
- the fixed answers of ANSWERS, by a pattern of the last message of the person (the probes: "Responde solo con la
  palabra OK.");
- otherwise, "Respuesta simulada:" and the first words of the last message of the person.

With `ignore_eos` (the tests of the admission queue), it writes exactly max_tokens tokens. A double that reasons
(`reasoning`, the tokens of its reasoning: Settings of server.py) writes them before the answer and within the same
max_tokens, apart from it (`reasoning` of vLLM, `reasoning_content` of llama.cpp), unless the request asks it not to
reason as Qwen is asked (chat_template_kwargs, enable_thinking false): with a low max_tokens, the answer comes cut.
One that does not reason does it, a little, for a request that asks for it (enable_thinking true), as Qwen does.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

# Fixed answers: (a pattern of the last message of the person, the answer). The first that matches.
ANSWERS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"di hola en una palabra", re.I), "Hola"),
    (re.compile(r"responde solo con la palabra «?(\w+)", re.I), r"\1"),
    # The title of a conversation of the chat, which LibreChat asks for: its list shows it.
    (re.compile(r"^Provide a concise, \S+ title for the conversation"), "Conversación de prueba"),
    # The conclusions of the analysis (portal/stats/conclusions.py): a draft without figures, so that its check of
    # the numbers does not ask again.
    (re.compile(r"^Datos del periodo, en JSON", re.I), "Borrador simulado de las conclusiones del periodo: el uso "
                                                       "sigue el ritmo de las semanas anteriores."),
]
# The fragments that an expert or a notebook gives to the model (services/documents/service.py, fragments_message).
FRAGMENTS = re.compile(r"^Fragmentos de (?:los documentos|las fuentes):\s*\n\s*\[1\][^\n]*\n(.*?)(?:\n\n---|\Z)",
                       re.S | re.M)
# The review of the requests of video and music (services/media/executor/montage.py, REVIEW_PROMPT): accepted.
REVIEW = re.compile(r"^Revisas encargos de generación de vídeo", re.M)
REVIEWED = {"permitido": True, "motivo": "", "musica": "ambient, calm, piano, slow tempo, instrumental"}
# An object with the keys that the instructions list ("Responde solo con un objeto JSON con estas claves: "objetivo"
# (…), …": the reading card of the documents, services/documents/prompts.py, CARD); each one "No consta", or
# {"valor": "No consta", "pagina": null} if they ask for that.
# The agent of the experts (services/documents/agent.py, TASK): its JSON with the sources, and the passages that its
# search gives ("[document 2 · id art-23 · Title · page 4]" and their text).
AGENT = re.compile(r'"fuentes":\s*\[\{"n"')
PASSAGE = re.compile(r"^\[(?:document (\S+) · )?id (\S+) · [^\n]*\]\n([^\n]+)", re.M)
KEYS = re.compile(r"objeto JSON con estas claves:(.*?)(?:\.\s|$)", re.S)
PIECE = re.compile(r"\S+\s*|\s+")


@dataclass
class Answer:
    content: str | None = None
    tool_calls: list[dict] = field(default_factory=list)

    def pieces(self, body: dict) -> tuple[list[str], str]:
        """Its tokens as it writes them, and why it stops (stop, length or tool_calls), within max_tokens."""
        if self.tool_calls:
            return [], "tool_calls"
        limit = body.get("max_completion_tokens") or body.get("max_tokens")
        pieces = PIECE.findall(self.content or "") or [""]
        if limit and body.get("ignore_eos"):
            numbers = [f" {n}" for n in range(1, int(limit) + 1)]
            return (pieces + numbers)[:int(limit)], "length"
        if limit and len(pieces) > int(limit):
            return pieces[:int(limit)], "length"
        return pieces, "stop"


# What the double reasons, word by word, as many times as its tokens of reasoning need.
THOUGHT = "Pienso qué me piden, qué dicen las fuentes y cómo lo respondo. "
ASKED = 12                      # the tokens that a double that does not reason reasons for a request that asks for it


def thought(body: dict, reasoning: int) -> list[str]:
    """The tokens of reasoning before the answer: `reasoning` of them, unless the request asks the model not to reason
    (chat_template_kwargs: {"enable_thinking": false}), within max_tokens; a few of them, if it does not reason and the
    request asks it to."""
    asked = (body.get("chat_template_kwargs") or {}).get("enable_thinking")
    if asked is True and reasoning <= 0:
        reasoning = ASKED
    if reasoning <= 0 or asked is False:
        return []
    words = PIECE.findall(THOUGHT)
    found = (words * (reasoning // len(words) + 1))[:reasoning]
    limit = body.get("max_completion_tokens") or body.get("max_tokens")
    return found[:int(limit)] if limit else found


def written(answer: Answer, body: dict, reasoning: int = 0) -> tuple[list[str], list[str], str]:
    """What it reasons, what it writes and why it stops: the reasoning spends the max_tokens of the answer first."""
    thinking = thought(body, reasoning)
    if not thinking:
        return [], *answer.pieces(body)
    limit = body.get("max_completion_tokens") or body.get("max_tokens")
    left = int(limit) - len(thinking) if limit else None
    if left is not None and left <= 0:
        return thinking, [], "length"
    pieces, reason = answer.pieces({**body, "max_tokens": left} if left is not None else body)
    return thinking, pieces, reason


def tokens(text: str) -> int:
    """About as many tokens as a tokenizer would count: four characters each (what the quotas of the tests expect)."""
    return max(1, round(len(text) / 4))


def text_of(content) -> str:
    """The text of the content of a message: a string, or the texts of its parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    return ""


def last(messages: list, role: str) -> dict | None:
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == role:
            return message
    return None


def answer(body: dict) -> Answer:
    messages = [m for m in body.get("messages") or [] if isinstance(m, dict)]
    asked = text_of((last(messages, "user") or {}).get("content"))
    tools = [t for t in body.get("tools") or [] if isinstance(t, dict) and t.get("type", "function") == "function"]
    after_tool = bool(messages) and messages[-1].get("role") == "tool"
    if tools and not after_tool:
        call = tool_call(tools, body.get("tool_choice"), asked)
        if call:
            return Answer(tool_calls=[call])
    if after_tool:
        results = []
        for message in reversed(messages):
            if message.get("role") != "tool":
                break
            results.insert(0, text_of(message.get("content")))
        system = "\n\n".join(text_of(m.get("content")) for m in messages if m.get("role") in ("system", "developer"))
        if AGENT.search(system):
            question = asked.strip().split("\n\n")[0]
            return Answer(json.dumps(agent_answer(question, "\n\n".join(results)), ensure_ascii=False))
        found = " ".join(" ".join(results).split())
        return Answer(f"Según lo encontrado: {found[:1200]}" if found else "La herramienta no ha encontrado nada.")
    system = "\n\n".join(text_of(m.get("content")) for m in messages if m.get("role") in ("system", "developer"))
    form = body.get("response_format") or {}
    if isinstance(form, dict) and form.get("type") == "json_schema":
        schema = (form.get("json_schema") or {}).get("schema") or {}
        return Answer(json.dumps(instance(schema, schema, asked), ensure_ascii=False))
    if REVIEW.search(system):
        return Answer(json.dumps(REVIEWED, ensure_ascii=False))
    if isinstance(form, dict) and form.get("type") == "json_object":
        return Answer(json.dumps({"respuesta": words(asked, 30)}, ensure_ascii=False))
    keys = KEYS.search(system)
    if keys:
        value = {"valor": "No consta", "pagina": None} if '"valor"' in system else "No consta"
        names = re.findall(r'"(\w+)"', keys.group(1))
        return Answer(json.dumps(dict.fromkeys(names, value), ensure_ascii=False))
    fragment = FRAGMENTS.search(system)
    if fragment:
        return Answer(f"Según los documentos: {words(fragment.group(1), 80)} [1]")
    for pattern, text in ANSWERS:
        found = pattern.search(asked)
        if found:
            return Answer(found.expand(text))
    return Answer(f"Respuesta simulada: {words(asked, 60)}" if asked.strip() else "Respuesta simulada.")


def agent_answer(question: str, found: str) -> dict:
    """The answer of the agent of the experts after its search: the first passage, cited by its section and its first
    words; under the threshold of the reranker (its warning), or if the passage does not answer the question (as its
    double scores it: under 0.05, the threshold of the answer in one step), that it is not in the documents."""
    from . import vectors

    passage = PASSAGE.search(found)
    if found.startswith("Low confidence") or passage is None:
        return {"respuesta": "No consta en los documentos.", "fuentes": []}
    document, section, text = passage.groups()
    if vectors.score(f"query: {question}", text) < 0.05:
        return {"respuesta": "No consta en los documentos.", "fuentes": []}
    source = {"n": 1, **({"documento": document} if document else {}), "apartado": section,
              "inicio": words(text, 4)}
    return {"respuesta": f"Según los documentos: {words(text, 80)} [1]", "fuentes": [source]}


def words(text: str, count: int) -> str:
    return " ".join(text.split()[:count])


# -- Tools ------------------------------------------------------------------------------------------------------------

def tool_call(tools: list[dict], choice, asked: str) -> dict | None:
    functions = {t["function"]["name"]: t["function"] for t in tools if isinstance(t.get("function"), dict)}
    name = None
    if isinstance(choice, dict):
        name = (choice.get("function") or {}).get("name")
    elif choice == "none":
        return None
    elif choice == "required":
        name = next(iter(functions), None)
    elif found := re.search(r"usa la herramienta (\w+)", asked, re.I):
        name = found.group(1)
    if name not in functions:
        return None
    schema = functions[name].get("parameters") or {"type": "object"}
    arguments = instance(schema, schema, asked, only_required=True)
    return {"id": f"call_{uuid.uuid4().hex[:24]}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}


# -- JSON of a schema -------------------------------------------------------------------------------------------------

def instance(schema, root: dict, asked: str, only_required: bool = False, depth: int = 0):
    """A value that holds with the schema (its $ref, anyOf, enum, const, types, minimums and lengths), with the words
    of the request in its strings."""
    if not isinstance(schema, dict) or depth > 12:
        return None
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            target = target.get(part, {}) if isinstance(target, dict) else {}
        return instance(target, root, asked, only_required, depth + 1)
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]
    for key in ("anyOf", "oneOf", "allOf"):
        if schema.get(key):
            options = [s for s in schema[key] if not (isinstance(s, dict) and s.get("type") == "null")]
            return instance((options or schema[key])[0], root, asked, only_required, depth + 1)
    kind = schema.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "null")
    if kind is None:
        kind = "object" if "properties" in schema else ("array" if "items" in schema else "string")
    if kind == "object":
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        names = [n for n in properties if not only_required or n in required] or list(required)
        return {n: instance(properties.get(n, {}), root, asked, only_required, depth + 1) for n in names}
    if kind == "array":
        count = max(int(schema.get("minItems") or 1), 1)
        if schema.get("maxItems") is not None:
            count = min(count, int(schema["maxItems"]))
        return [instance(schema.get("items") or {}, root, asked, only_required, depth + 1) for _ in range(count)]
    if kind in ("integer", "number"):
        low, high = schema.get("minimum"), schema.get("maximum")
        if low is None and "exclusiveMinimum" in schema:
            low = schema["exclusiveMinimum"] + 1
        value = low if low is not None else (min(1, high) if high is not None else 1)
        return int(value) if kind == "integer" else float(value)
    if kind == "boolean":
        return False
    if kind == "null":
        return None
    text = f"Texto simulado: {words(asked, 12)}".strip()
    if schema.get("maxLength"):
        text = text[:int(schema["maxLength"])]
    if schema.get("minLength") and len(text) < int(schema["minLength"]):
        text = text.ljust(int(schema["minLength"]), ".")
    return text


# -- The answer, whole or in pieces -----------------------------------------------------------------------------------

def usage(prompt: int, completion: int) -> dict:
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}


# The fields that vLLM adds to an answer, all of them null, as the real one gives them.
VLLM_MESSAGE = dict.fromkeys(("refusal", "annotations", "audio", "function_call", "reasoning"))
VLLM_CHOICE = dict.fromkeys(("stop_reason", "token_ids", "routed_experts"))
VLLM_ANSWER = {"system_fingerprint": "vllm-double", **dict.fromkeys((
    "prompt_logprobs", "prompt_token_ids", "prompt_text", "kv_transfer_params", "ec_transfer_params", "metrics"))}


def reasoning_field(engine: str) -> str:
    """Where the engine gives the reasoning apart: vLLM, `reasoning`; llama.cpp, `reasoning_content`."""
    return "reasoning" if engine == "vllm" else "reasoning_content"


def completion(model: str, answer: Answer, pieces: list[str], reason: str, prompt: int, engine: str = "vllm",
               thinking: Sequence[str] = ()) -> dict:
    vllm = engine == "vllm"
    message = {"role": "assistant", "content": None if answer.tool_calls else "".join(pieces),
               **(VLLM_MESSAGE if vllm else {})}
    if thinking:
        message[reasoning_field(engine)] = "".join(thinking)
    if answer.tool_calls:
        message["tool_calls"] = answer.tool_calls
    choice = {"index": 0, "message": message, "logprobs": None, "finish_reason": reason,
              **(VLLM_CHOICE if vllm else {})}
    return {"id": f"chatcmpl-{uuid.uuid4().hex}", "object": "chat.completion", "created": int(time.time()),
            "model": model, "choices": [choice],
            "usage": usage(prompt, len(thinking) + len(pieces) + len(answer.tool_calls) * 10),
            **(VLLM_ANSWER if vllm else {})}


def chunks(model: str, answer: Answer, pieces: list[str], reason: str, prompt: int, with_usage: bool,
           thinking: Sequence[str] = (), engine: str = "vllm"):
    base = {"id": f"chatcmpl-{uuid.uuid4().hex}", "object": "chat.completion.chunk", "created": int(time.time()),
            "model": model}

    def chunk(delta: dict, finish=None) -> dict:
        return {**base, "choices": [{"index": 0, "delta": delta, "logprobs": None, "finish_reason": finish}]}

    yield chunk({"role": "assistant", "content": ""})
    for piece in thinking:
        yield chunk({reasoning_field(engine): piece})
    for i, call in enumerate(answer.tool_calls):
        yield chunk({"tool_calls": [{"index": i, **call}]})
    for piece in pieces:
        if piece:
            yield chunk({"content": piece})
    yield chunk({}, reason)
    if with_usage:
        yield {**base, "choices": [],
               "usage": usage(prompt, len(thinking) + len(pieces) + len(answer.tool_calls) * 10)}



# -- The completions of the old format (/v1/completions) --------------------------------------------------------------

def prompt_text(prompt) -> str:
    """The text of the prompt of a completion: a string, or the first of a list of them."""
    if isinstance(prompt, list):
        prompt = next((p for p in prompt if isinstance(p, str)), "")
    return prompt if isinstance(prompt, str) else ""


def as_chat(body: dict) -> dict:
    """A completion asked as the chat with its prompt as the message of the person: what the double answers it."""
    return {**{k: v for k, v in body.items() if k != "prompt"},
            "messages": [{"role": "user", "content": prompt_text(body.get("prompt"))}]}


# The fields that vLLM adds to each choice of a completion and to its answer, null, as the real one gives them.
VLLM_TEXT_CHOICE = dict.fromkeys(("stop_reason", "token_ids", "prompt_logprobs", "prompt_token_ids"))
VLLM_TEXT_ANSWER = {"service_tier": None, "system_fingerprint": None,
                    **dict.fromkeys(("kv_transfer_params", "ec_transfer_params", "metrics"))}


def text_completion(model: str, pieces: list[str], reason: str, prompt: int, engine: str = "vllm") -> dict:
    """A whole completion: vLLM's (CompletionResponse) or llama-server's (its id «chatcmpl-», its fingerprint)."""
    vllm = engine == "vllm"
    choice = {"index": 0, "text": "".join(pieces), "logprobs": None, "finish_reason": reason,
              **(VLLM_TEXT_CHOICE if vllm else {})}
    return {"id": f"{'cmpl' if vllm else 'chatcmpl'}-{uuid.uuid4().hex}", "object": "text_completion",
            "created": int(time.time()), "model": model, "choices": [choice], "usage": usage(prompt, len(pieces)),
            **(VLLM_TEXT_ANSWER if vllm else {"system_fingerprint": "llamacpp-double"})}


def text_chunks(model: str, pieces: list[str], reason: str, prompt: int, with_usage: bool, engine: str = "vllm"):
    """A completion in a stream: vLLM gives its usage in a last chunk without choices, only if asked
    (stream_options.include_usage); llama-server, always, in the chunk of its finish_reason."""
    vllm = engine == "vllm"
    base = {"id": f"{'cmpl' if vllm else 'chatcmpl'}-{uuid.uuid4().hex}", "object": "text_completion",
            "created": int(time.time()), "model": model}

    def chunk(text: str, finish=None, **more) -> dict:
        return {**base, "choices": [{"index": 0, "text": text, "logprobs": None, "finish_reason": finish,
                                     **({"stop_reason": None} if vllm else {})}], **more}

    for piece in pieces:
        if piece:
            yield chunk(piece)
    if not vllm:
        yield chunk("", reason, usage=usage(prompt, len(pieces)))
        return
    yield chunk("", reason)
    if with_usage:
        yield {**base, "choices": [], "usage": usage(prompt, len(pieces))}

# -- Transcriptions ---------------------------------------------------------------------------------------------------

def segments(timed: list[tuple[float, float, str]]) -> list[dict]:
    """The sentences of a transcription with their times, as Whisper gives them (the first one from 0)."""
    return [{"id": i, "seek": 0, "start": round(start, 3), "end": round(end, 3), "text": " " + text, "tokens": [],
             "temperature": 0.0, "avg_logprob": -0.2, "compression_ratio": 1.2, "no_speech_prob": 0.01}
            for i, (start, end, text) in enumerate(timed)]


def subtitles(found: list[dict], kind: str) -> str:
    def stamp(seconds: float) -> str:
        whole = int(seconds)
        millis = int(round((seconds - whole) * 1000))
        sep = "," if kind == "srt" else "."
        return f"{whole // 3600:02d}:{whole % 3600 // 60:02d}:{whole % 60:02d}{sep}{millis:03d}"

    blocks = [f"{i + 1}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text'].strip()}\n" for i, s in enumerate(found)]
    return ("WEBVTT\n\n" if kind == "vtt" else "") + "\n".join(blocks)
