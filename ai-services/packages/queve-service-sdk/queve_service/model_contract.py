"""The contract of the public routes that a service asks of queve (docs/service-development-guide.md, 13.5): those of
the API compatible with OpenAI that the door measures (/api/openai/v1: chat, completions of the old format, embeddings,
rerank, transcriptions, speech, images), the list of the models, and the jobs of its own API (/api/queve/v1/jobs: order, list, get, cancel and
result; step 7), with their requests and their answers as queve gives them (with their `usage`), and its refusals.

Its doubles (doubles.py) answer with it, and are checked against it in each test of a service: a double that invents a
field fails there, not in production. The layer "contract" of scripts/test.sh (tests/e2e/contract) asks a deployed
queve (cpu) the same and checks its answers against it, and that the fields of the doubles are among theirs.

The schemas are a small part of JSON Schema: type (one or a list), properties, required, items, enum and
additionalProperties (true: fields that it does not name are allowed). Only what a service may read is named.

    ROUTES                                      each route by its name (that of the ledger of usage: door/measure.py)
    route_of(method, path) -> Route | None      the route of a request (its path under /api/openai/v1 or /api/queve/v1)
    errors(schema, value, strict) -> [str]      what does not hold in `value`; strict: no field that it does not name
    fields(value) -> set[str]                   the paths of the fields of an answer ("choices[].message.content")
    CHAT_CHUNK, chunks(text) -> [dict]          each piece of the chat in a stream, and the pieces of its answer
    TEXT_CHUNK                                  each piece of a completion of the old format in a stream
    example(route, model) -> dict               a request of the route, the one the layer "contract" asks
"""

from __future__ import annotations

from dataclasses import dataclass

OPENAI = "/api/openai/v1"
QUEVE = "/api/queve/v1"

STRING, INTEGER, NUMBER, BOOLEAN = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}


def obj(required: dict | None = None, optional: dict | None = None, *, more: bool = False) -> dict:
    """An object with its required fields and its optional ones (name -> schema); `more`, others are allowed."""
    required, optional = required or {}, optional or {}
    return {"type": "object", "properties": {**required, **optional}, "required": list(required),
            "additionalProperties": more}


def array(items: dict) -> dict:
    return {"type": "array", "items": items}


def nullable(schema: dict) -> dict:
    return {**schema, "type": [schema["type"], "null"]}


USAGE = obj({"prompt_tokens": INTEGER, "total_tokens": INTEGER}, {"completion_tokens": INTEGER}, more=True)
MESSAGES = array(obj({"role": STRING}, {"content": {"type": ["string", "array", "null"]}}, more=True))

# The refusal of a route, as the door gives it (door/entry.py, refusal): the error of OpenAI, in every route; in the
# speech, also {"detail": …}, as the gateway may give what it refuses itself (a model that it does not have).
_ERROR = obj({"message": STRING}, {"type": nullable(STRING), "param": nullable(STRING),
                                   "code": {"type": ["string", "integer", "null"]}})
ERROR = obj({"error": _ERROR})
DETAIL = obj({}, {"detail": {"type": ["string", "object", "array"]}, "error": _ERROR})
# The refusal of the API of queve (/api/queve/v1: projects/apikeys.api_error), with the identifier of the request.
API_ERROR = obj({"error": obj({"message": STRING}, {"type": nullable(STRING), "param": nullable(STRING),
                                                   "code": {"type": ["string", "integer", "null"]},
                                                   "request_id": STRING})})


@dataclass(frozen=True)
class Route:
    name: str                          # that of the ledger of usage (door/measure.py, ROUTES), "models" or "jobs.…"
    method: str
    path: str                          # under its base; {id}, a segment of an identifier
    request: dict | None               # the schema of its JSON body, or of the fields of its form (body = "form")
    response: dict | None              # that of its JSON answer; None: its answer is a file (`media`)
    uses: tuple[str, ...]              # the uses of the SDK that ask it (model_double.MODELS)
    body: str = "json"                 # json, form (multipart, with a file) or none
    media: str = ""                    # the type of the file of its answer ("audio/")
    refusal: dict | None = None               # the schema of its refusals
    base: str = OPENAI                 # /api/openai/v1, or /api/queve/v1 (the jobs)

    @property
    def address(self) -> str:
        return self.base + self.path

    @property
    def jobs(self) -> bool:
        """A route of the jobs: allowed by the `jobs:<type>` of the uses of a service, not by a model."""
        return self.base == QUEVE

    def matches(self, method: str, path: str) -> bool:
        mine, asked = self.path.split("/"), path.rstrip("/").split("/")
        return self.method == method and len(mine) == len(asked) and all(
            m == a or (m == "{id}" and a) for m, a in zip(mine, asked))


CHAT = Route(
    "chat", "POST", "/chat/completions",
    obj({"model": STRING, "messages": MESSAGES}, more=True),
    obj({"id": STRING, "object": STRING, "created": INTEGER, "model": STRING,
         "choices": array(obj({"index": INTEGER,
                               "message": obj({"role": STRING, "content": nullable(STRING)},
                                              {"reasoning_content": nullable(STRING),
                                               "tool_calls": {"type": ["array", "null"]}}, more=True),
                               "finish_reason": nullable(STRING)},
                              {"logprobs": {"type": ["object", "null"]}}, more=True)),
         "usage": obj({"prompt_tokens": INTEGER, "completion_tokens": INTEGER, "total_tokens": INTEGER}, more=True)},
        more=True),
    ("chat", "reasoning", "agent"), refusal=ERROR)

# Each piece of the chat in a stream ("stream": true; models.py, stream): a line "data: {…}" of Server-Sent
# Events, the last ones with the tokens used (stream_options.include_usage) and then "data: [DONE]".
CHAT_CHUNK = obj({"id": STRING, "object": STRING, "created": INTEGER, "model": STRING,
                  "choices": array(obj({"index": INTEGER,
                                        "delta": obj({}, {"role": nullable(STRING), "content": nullable(STRING),
                                                          "reasoning_content": nullable(STRING),
                                                          # The tools that an agent asks for, in pieces (models.turn).
                                                          "tool_calls": {"type": ["array", "null"]}}, more=True)},
                                       {"finish_reason": nullable(STRING)}, more=True))},
                 {"usage": nullable(USAGE)}, more=True)
STREAM_TYPE = "text/event-stream"
# The headers that queve gives in each answer of a model that went well (the door): those of LiteLLM (docs/api-guide.md,
# 13.2), and the model that answered, which may not be the name asked (Queve-Model; the field `model` says it too),
# and the cost in credits only in a whole one (not in a stream); a limit per minute (429) says its type and when it
# resets. Those of the limits of the key and its budget (x-ratelimit-*, x-litellm-key-*) depend on the key: the doubles
# do not give them.
ANSWER_HEADERS = ("x-litellm-call-id", "x-litellm-model-group", "x-litellm-response-duration-ms", "queve-model")
COST_HEADER = "x-litellm-response-cost"
RATE_LIMIT_HEADERS = ("rate_limit_type", "rate_limited_by", "reset_at")


def chunks(text: str) -> list[dict]:
    """The pieces of an answer in a stream (its text): the JSON of each line "data: {…}" until "data: [DONE]"."""
    import json

    found = []
    for line in text.splitlines():
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        found.append(json.loads(payload))
    return found


# The completions of the old format (/v1/completions; docs/design/custom-services.md, 4.10.1): a prompt instead of
# messages, with the models of the chat; in a stream, each piece with its `text` and the usage at the end, if asked.
COMPLETIONS = Route(
    "completion", "POST", "/completions",
    obj({"model": STRING, "prompt": {"type": ["string", "array"]}}, more=True),
    obj({"id": STRING, "object": STRING, "created": INTEGER, "model": STRING,
         "choices": array(obj({"index": INTEGER, "text": STRING, "finish_reason": nullable(STRING)},
                              {"logprobs": {"type": ["object", "null"]}}, more=True)),
         "usage": obj({"prompt_tokens": INTEGER, "completion_tokens": INTEGER, "total_tokens": INTEGER}, more=True)},
        more=True),
    ("chat", "reasoning", "agent"), refusal=ERROR)
TEXT_CHUNK = obj({"id": STRING, "object": STRING, "created": INTEGER, "model": STRING,
                  "choices": array(obj({"index": INTEGER, "text": STRING}, {"finish_reason": nullable(STRING)},
                                       more=True))},
                 {"usage": nullable(USAGE)}, more=True)


EMBEDDINGS = Route(
    "embedding", "POST", "/embeddings",
    obj({"model": STRING, "input": {"type": ["string", "array"]}}, more=True),
    obj({"object": STRING, "model": STRING,
         "data": array(obj({"object": STRING, "index": INTEGER, "embedding": array(NUMBER)})),
         "usage": USAGE}, more=True),
    ("embedding",), refusal=ERROR)

RERANK = Route(
    "rerank", "POST", "/rerank",
    obj({"model": STRING, "query": STRING, "documents": array(STRING)}, more=True),
    obj({"results": array(obj({"index": INTEGER, "relevance_score": NUMBER}, more=True))}, more=True),
    ("rerank",), refusal=ERROR)

TRANSCRIPTION = Route(
    "transcription", "POST", "/audio/transcriptions",
    obj({"model": STRING}, {"language": STRING, "response_format": STRING, "user": STRING}, more=True),
    obj({"text": STRING}, {"duration": NUMBER, "language": STRING}, more=True),
    ("stt",), body="form", refusal=ERROR)

SPEECH = Route(
    "speech", "POST", "/audio/speech",
    obj({"model": STRING, "input": STRING}, {"voice": STRING, "response_format": STRING}, more=True),
    None, ("tts",), media="audio/", refusal=DETAIL)

IMAGES = Route(
    "image", "POST", "/images/generations",
    obj({"model": STRING, "prompt": STRING}, {"n": INTEGER, "size": STRING, "response_format": STRING}, more=True),
    obj({"created": INTEGER, "data": array(obj({}, {"b64_json": nullable(STRING), "url": nullable(STRING), "revised_prompt": nullable(STRING)},
                                               more=True))}, more=True),
    ("image",), refusal=ERROR)

MODELS = Route(
    "models", "GET", "/models", None,
    obj({"object": STRING, "data": array(obj({"id": STRING, "object": STRING},
                                             {"created": INTEGER, "owned_by": STRING, "mode": STRING,
                                              "family": STRING,
                                              # What the name is and what it offers (docs/api-guide.md, 3).
                                              "kind": {"type": "string", "enum": ["alias", "model", "variant"]},
                                              "target": STRING, "status": STRING, "deprecated": STRING,
                                              "retires": STRING, "replaced_by": STRING, "changes": STRING, "next": STRING,
                                              "interactive": BOOLEAN, "origin": STRING, "context": INTEGER, "max_input_mb": INTEGER,
                                              "admits": {"type": "object"},
                                              "vision": BOOLEAN, "reasoning": BOOLEAN, "tools": BOOLEAN,
                                              "description": STRING,
                                              # Whether it takes deferred work, and its price (docs/design/model-names.md, 6).
                                              "deferred": BOOLEAN, "deferred_factor": NUMBER,
                                              "pricing": array(obj({"for": {"type": "string", "enum": ["input", "output"]},
                                                                    "credits": NUMBER, "per": INTEGER,
                                                                    "unit": {"type": "string",
                                                                             "enum": ["token", "character", "second", "image"]}}))},
                                             more=True))}, more=True),
    (), body="none", refusal=ERROR)

# The jobs (/api/queve/v1/jobs; docs/api-guide.md, 6): a job as GET /jobs/{id} gives it (jobs/api/jobs.py, job_json),
# with what a service may read; the fields of each type (its `summary`) are allowed besides.
_WHEN = nullable(INTEGER)
JOB = obj({"id": STRING, "object": STRING, "type": STRING, "status": {"type": "string", "enum": [
              "splitting", "queued", "running", "merging", "completed", "failed", "cancelling", "cancelled",
              "expired"]},
           "project": STRING, "created_at": INTEGER, "started_at": _WHEN, "finished_at": _WHEN,
           "estimated_end": _WHEN, "priority": STRING, "expires_at": _WHEN,
           "progress": obj({"parts_total": INTEGER, "parts_done": INTEGER, "percent": INTEGER}),
           "estimated_cost": STRING, "cost": STRING, "params": {"type": "object"}, "results": array(STRING),
           "error": nullable(STRING), "details": {"type": "object"}},
          {"deadline": _WHEN, "deadline_at_risk": BOOLEAN, "title": STRING, "status_label": STRING, "url": STRING, "links": obj({}, {"result": STRING}),
           "webhook": obj({"url": STRING, "secret": STRING})}, more=True)

JOBS_CREATE = Route("jobs.create", "POST", "/jobs", obj({"type": STRING}, more=True), JOB, (), refusal=API_ERROR,
                    base=QUEVE)
JOBS_LIST = Route("jobs.list", "GET", "/jobs", None,
                  obj({"object": STRING, "data": array(JOB), "has_more": BOOLEAN, "first_id": nullable(STRING),
                       "last_id": nullable(STRING)}), (), body="none", refusal=API_ERROR, base=QUEVE)
JOBS_GET = Route("jobs.get", "GET", "/jobs/{id}", None, JOB, (), body="none", refusal=API_ERROR, base=QUEVE)
JOBS_CANCEL = Route("jobs.cancel", "POST", "/jobs/{id}/cancel", None, JOB, (), body="none", refusal=API_ERROR,
                    base=QUEVE)
JOBS_RESULT = Route("jobs.result", "GET", "/jobs/{id}/result", None, None, (), body="none", refusal=API_ERROR,
                    base=QUEVE)

ROUTES = {r.name: r for r in (CHAT, COMPLETIONS, EMBEDDINGS, RERANK, TRANSCRIPTION, SPEECH, IMAGES, MODELS, JOBS_CREATE,
                              JOBS_LIST, JOBS_GET, JOBS_CANCEL, JOBS_RESULT)}
# The route of each use of the SDK (model_double.MODELS): the first that it allows (the chat, not the completions).
USE_ROUTES: dict[str, Route] = {}
for _route in ROUTES.values():
    for _use in _route.uses:
        USE_ROUTES.setdefault(_use, _route)


def route_of(method: str, path: str) -> Route | None:
    """The route of a request: `path`, its address under /api/openai/v1 or /api/queve/v1 (with it; without it, under
    /api/openai/v1)."""
    path = path.split("?", 1)[0]
    base = QUEVE if path.startswith(QUEVE) else OPENAI
    if path.startswith(base):
        path = path[len(base):]
    return next((r for r in ROUTES.values() if r.base == base and r.matches(method, path)), None)


# -- The checks ----------------------------------------------------------------------------------------------------

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "null": type(None),
          "object": dict, "array": list}


def _is(value, kind: str) -> bool:
    if kind in ("integer", "number") and isinstance(value, bool):
        return False
    return isinstance(value, _TYPES[kind])


def errors(schema: dict, value, strict: bool = False, where: str = "") -> list[str]:
    """What does not hold of `schema` in `value`, each with its path. `strict`: an object has no field that its schema
    does not name, even where it allows others (what a double answers: it only says what queve says)."""
    found: list[str] = []
    kinds = schema.get("type")
    if kinds is not None:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(_is(value, k) for k in kinds):
            return [f"{where or '/'}: {type(value).__name__}, not {' or '.join(kinds)}"]
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{where or '/'}: {value!r}, not one of {schema['enum']}")
    if isinstance(value, dict) and "properties" in schema:
        properties = schema["properties"]
        found += [f"{where}.{name}: missing" for name in schema.get("required", ()) if name not in value]
        for name, item in value.items():
            if name in properties:
                found += errors(properties[name], item, strict, f"{where}.{name}")
            elif strict or not schema.get("additionalProperties", False):
                found.append(f"{where}.{name}: a field that the contract does not have")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            found += errors(schema["items"], item, strict, f"{where}[{i}]")
    return found


def fields(value, where: str = "") -> set[str]:
    """The paths of the fields of `value`: "choices[].message.content". The items of a list, all as one ("[]")."""
    found: set[str] = set()
    if isinstance(value, dict):
        for name, item in value.items():
            found.add(f"{where}.{name}")
            found |= fields(item, f"{where}.{name}")
    elif isinstance(value, list):
        for item in value:
            found |= fields(item, f"{where}[]")
    return found


# -- The requests of the layer "contract" --------------------------------------------------------------------------

def example(route: Route, model: str) -> dict:
    """A request of `route` to `model`, as a service asks it (models.py): its JSON (`json`) or its form
    (`data` and `files`), for httpx. The audio of a transcription, that which the speech gives (`speech`, set by
    whoever asks: the layer asks it first)."""
    if route is CHAT:
        return {"json": {"model": model, "max_tokens": 8, "messages": [{"role": "user", "content": "Di hola."}]}}
    if route is COMPLETIONS:
        return {"json": {"model": model, "max_tokens": 8, "prompt": "La capital de Francia es"}}
    if route is EMBEDDINGS:
        return {"json": {"model": model, "input": ["hola", "adiós"]}}
    if route is RERANK:
        return {"json": {"model": model, "query": "¿Cuál es la capital de Francia?", "top_n": 2,
                         "documents": ["Me gusta el queso.", "París es la capital de Francia."]}}
    if route is SPEECH:
        return {"json": {"model": model, "input": "Hoy es un buen día para aprender.", "response_format": "mp3"}}
    if route is TRANSCRIPTION:
        return {"data": {"model": model}, "files": {"file": ("audio.mp3", b"", "audio/mpeg")}}
    if route is IMAGES:
        return {"json": {"model": model, "prompt": "Un gato leyendo", "n": 1, "response_format": "b64_json"}}
    return {}
