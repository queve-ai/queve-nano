"""The doubles of the public APIs of queve (docs/service-development-guide.md, 13.5): a queve that answers the routes
of the models and of the jobs that a service asks (model_contract.py), for its tests alone. The double of the SDK
(double.py) answers its models with it (the fixture `queve`: `queve.models`), as a transport of httpx.

- **Programmed**, by default: deterministic answers with the form of the real ones (the chat repeats what it is asked,
  as the simulated models; a vector of DIMENSIONS for each text; a short audio and an image of one point, both valid),
  with their `usage` and, in `model`, the exact model of the alias asked (DESCRIBED), as the door; and the refusals that the test says (`refuse("chat")`, the quota that ran out, 422
  budget_exceeded; `refuse("chat", 429, "Has alcanzado…")`, a limit per minute; `unavailable()`); and the headers of
  LiteLLM that the door gives (model_contract.ANSWER_HEADERS: its identifier, the model asked, the duration and, in a
  whole answer, the cost, which in the double is always 0; the 429, its type and when it resets).
  The jobs of queve too (/api/queve/v1/jobs, step 7): a job ordered ends at once, completed, with a result of the
  format of its type (RESULTS; `answer("jobs:<type>", text)`, its text), unless the test holds its type
  (`hold("jobs:<type>")`: queued until `finish(id)`, or `finish(id, error=…)`, failed); they are listed, read and
  cancelled as in queve, with its refusals (a job that is not there, a result not ended or of another format), its
  Idempotency-Key (the same order again gives the job it made, 200 with Idempotent-Replayed; of another type, 409) and
  its webhook (https and a public host, as in production; its secret, only in the first answer).

Each request has to be one of what the service says that it uses (`uses` of its [[service]]: the uses of the models,
`models`, `model:<name>`, `jobs:<type>`); another fails the test (Unexpected). Each answer is checked
against the contract (model_contract.py), strictly (no field that queve does not give). The list
of the models (GET /models) is always allowed: it is what the key may ask for.

Pure Python with httpx: the layer "contract" (tests/e2e/contract) uses it without Django.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import secrets
import struct
import time
import uuid
import wave
from datetime import datetime, timedelta, timezone
import zlib
from dataclasses import dataclass
from email.parser import BytesParser
from email.policy import HTTP
from fnmatch import fnmatch

import httpx

from queve_common.texts import texts_of

from . import model_contract as contract

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


# The address of the double: what the SDK asks there goes to it (testing.py), and nothing else.
BASE = "https://queve.test"
QUEVE_API = "/api/queve/v1"
# The model of each use by default: those of the catalog of compute of queve (config/compute/
# catalog.yaml; portal/tests/test_service_sdk.py compares them), as a service installed asks them. That of
# the embeddings, by the exact name of its model: a service that keeps vectors keeps those of that model.
MODELS = {"chat": "llm-chat", "reasoning": "llm-reasoning", "agent": "llm-agent", "embedding": "bge-m3", "rerank": "reranker",
          "stt": "stt", "tts": "tts", "image": "image"}
# How each model that reasons is asked not to, and the types of request that go without reasoning there: those of the
# catalog of compute of queve (`reasoning`; portal/tests/test_internal_services.py compares them), as GET
# /internal/v1/default-models gives them.
REASONING = {name: {"disable": {"chat_template_kwargs": {"enable_thinking": False}},
                    "without": ["notebook-materials"]}
             for name in ("llm-chat", "llm-reasoning", "llm-agent", "trial-8b-preview")}
# The family of the model of each use (`family` of /v1/models: the catalog of compute of queve).
FAMILIES = {"chat": "llm", "reasoning": "llm", "agent": "llm", "embedding": "embedding", "rerank": "rerank", "stt": "stt", "tts": "tts",
            "image": "image"}
# The mode of each family (`mode` of /v1/models, as LiteLLM names it: portal/config/compute/, MODES).
MODES = {"llm": "chat", "embedding": "embedding", "rerank": "rerank", "stt": "audio_transcription",
         "tts": "audio_speech", "image": "image_generation"}
# What each of them is and what it offers, as /v1/models says it (portal/config/compute/, Catalog.described;
# portal/tests/test_decisions.py compares them): its exact model, which each answer says in `model`, as the door does
# (docs/api-guide.md, 3), is `target`.
_ALIAS = {"kind": "alias", "status": "ga", "interactive": True, "origin": "queve"}
DESCRIBED = {
    "llm-chat": {**_ALIAS, "target": "qwen3.6-35b-a3b", "context": 32768, "vision": True, "reasoning": True,
                 "tools": True, "description": later("LLM for general use, that of the chat; it sees images")},
    "llm-reasoning": {**_ALIAS, "target": "qwen4-35b-a3b", "context": 131072, "vision": False, "reasoning": True,
                      "tools": True,
                      "description": later("LLM that reasons, for the hardest work, agents, programming and long documents")},
    "llm-agent": {**_ALIAS, "target": "qwen4-35b-a3b", "context": 131072, "vision": False, "reasoning": True, "tools": True,
                  "description": later("LLM for agents, programming and long documents: it reasons and uses tools")},
    "embedding": {**_ALIAS, "target": "bge-m3", "description": later("Vectors for semantic search")},
    "reranker": {**_ALIAS, "target": "bge-reranker-v2-m3",
                 "description": later("It sorts fragments by how relevant they are to a question")},
    "stt": {**_ALIAS, "target": "whisper-large-v3-turbo", "description": later("Speech to text (transcription)")},
    "tts": {**_ALIAS, "target": "kokoro-82m", "description": later("Text to speech (voice)")},
    "image": {**_ALIAS, "target": "z-image-turbo", "description": later("Image generation")},
}
# And by its exact name, after the aliases in /v1/models (docs/design/model-names.md, 5): of two aliases of one model, the
# description of the first, which is that of the model.
DESCRIBED_EXACT = {said["target"]: {"kind": "model", **{k: v for k, v in said.items() if k not in ("kind", "target")}}
                   for said in reversed(DESCRIBED.values())}


def _described(name: str) -> dict:
    found = {**DESCRIBED, **DESCRIBED_EXACT}.get(name, {})
    return {**found, "description": t(found["description"])} if "description" in found else found


# The family of each of them, by its alias or its exact name.
FAMILY_OF = {said: FAMILIES[use] for use, name in MODELS.items() for said in (name, DESCRIBED.get(name, {}).get("target", name))}
FAMILY_OF |= {name: FAMILY_OF[said["target"]] for name, said in DESCRIBED.items()}
# The price of a model of each family, as /v1/models says it (portal/prices/pricing.py, said): the LLMs at 0.10 the 1.000 tokens
# and the rest free, as double.py lists them (a test changes them: `pricing` of the double of the models).
PRICING = {"llm": [("input", 0.10, 1000, "token"), ("output", 0.10, 1000, "token")],
           "embedding": [("input", 0.0, 1_000_000, "token")], "rerank": [("input", 0, 1_000_000, "token")],
           "stt": [("input", 0.0, 60, "second")], "tts": [("input", 0.0, 1000, "character")], "image": [("output", 0.0, 1, "image")]}
# The dimensions of the vectors of the embedding (those of the model of production, bge-m3).
DIMENSIONS = 1024
# The refusal by default: that of the limits of the person, as the door says it (projects/quota.py), with its status
# (422 budget_exceeded, as LiteLLM 1.114.1 answers a budget that ran out: door/entry.py).
REFUSAL = later("You have reached your weekly limit in the project «Standalone project».")
UNAVAILABLE = "The model is not available now."
# The format of the result of a job of each type of queve (that by default: its first one; jobs/api/jobs.py), and its type
# of file; another type, a text.
RESULTS = {"transcription": "txt", "speech": "mp3", "images": "zip", "video": "mp4", "music": "mp3",
           "documents": "zip", "selftest": "txt"}
RESULT_TYPES = {"txt": "text/plain; charset=utf-8", "mp3": "audio/mpeg", "zip": "application/zip",
                "mp4": "video/mp4"}
# The types of error of the door for each code (door/entry.py, ERROR_TYPES).
ERROR_TYPES = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error",
               404: "not_found_error", 422: "budget_exceeded", 429: "rate_limit_error", 503: "service_unavailable"}
_USES = (*MODELS, "models")


class Unexpected(AssertionError):
    """A request that the double does not expect: one of what the service does not say that it uses, or one that does
    not hold with the contract. The message says what to do."""


def check_uses(uses) -> tuple[str, ...]:
    """The `uses` of a manifest, as config/manifests.py takes them (it refuses what does not hold)."""
    uses = tuple(uses)
    for use in uses:
        kind, _, name = use.partition(":")
        if use not in _USES and not (kind in ("model", "jobs", "service") and name):
            raise ValueError(f"uses {use!r}: a use ({', '.join(MODELS)}), models, model:<name>, jobs:<type> or "
                             f"service:<app>")
    return uses


@dataclass
class Call:
    """A request that the service made, and what it got."""

    route: str               # that of the contract (chat, embedding…, models), or the path under /api/queve/v1
    use: str                 # what of its `uses` allowed it
    method: str
    path: str                # under the address of queve: /api/openai/v1/chat/completions
    model: str
    body: dict               # its JSON, or the fields of its form (without its file)
    status: int = 0


def exact(model: str) -> str:
    """The model that answers a name, as the door says it: the exact model of an alias; a name that the double does not
    know, itself."""
    return DESCRIBED.get(model, {}).get("target", model)


def _door_headers(response: httpx.Response, model: str, streamed: bool) -> None:
    """The headers that the door gives in an answer of a model (model_contract.ANSWER_HEADERS), most of them of LiteLLM:
    in one that went well, its identifier, the model asked, the one that answered (Queve-Model), the duration and, if it is whole, its cost (0 in the double); in a 429,
    the type of the limit and when it resets, as LiteLLM 1.114.1."""
    if response.status_code == 429:
        resets = (datetime.now(timezone.utc) + timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M:%S UTC")
        response.headers.update({"Retry-After": "60", "rate_limit_type": "requests", "rate_limited_by": "api_key",
                                 "reset_at": resets})
    if response.status_code >= 400:
        return
    response.headers.update({"x-litellm-call-id": str(uuid.uuid4()), "x-litellm-model-group": model,
                             "Queve-Model": exact(model),
                             "x-litellm-response-duration-ms": "0"})
    if not streamed:
        response.headers[contract.COST_HEADER] = "0.0"


# -- The double ----------------------------------------------------------------------------------------------------

class Double:
    """A queve for the tests of a service: `handle` is the transport of httpx (httpx.MockTransport(double.handle)).

        calls                                  what the service asked, in order (Call)
        answer(use, *texts)                    what the next requests of a use answer (the chat, the transcription, the
                                               result of a job: "jobs:<type>"), in order; after them, the programmed
                                               ones
        hold(use) / finish(id, error="")       the jobs of a type stay queued, until they are finished (or failed)
        jobs                                   the jobs ordered, by their id (their JSON, as queve gives it)
        refuse(use="*", status=422, message)   the next requests of a use (or of all) are refused, as the door does (422:
                                               the quota that ran out; 429, a limit per minute)
        streamed                               the lines of the chat in a stream sent so far, one at a time
        unavailable(use="*")                   they do not answer (503)
        allow(use="*")                         they are answered again
    """

    def __init__(self, uses=(), models: dict | None = None, *, dimensions: int = DIMENSIONS):
        self.uses = check_uses(uses)
        self.models = {**MODELS, **(models or {})}
        self.dimensions = dimensions
        # What a test says of a model in /models, over what the double says ({name: {field: value}}; None, the
        # field, or the model, is not there).
        self.said: dict[str, dict | None] = {}
        self.pricing = {family: [{"for": of, "credits": credits, "per": per, "unit": unit} for of, credits, per, unit in rows]
                        for family, rows in PRICING.items()}
        self.calls: list[Call] = []
        self.images: set[str] = set()       # the addresses of those asked for with response_format url
        self._answers: dict[str, list[str]] = {}
        self._refusals: dict[str, tuple[int, str]] = {}
        self.jobs: dict[str, dict] = {}
        self._results: dict[str, tuple[str, bytes]] = {}
        self._held: set[str] = set()
        self._keys: dict[str, str] = {}
        self._request: httpx.Request | None = None
        self.streamed = 0           # the lines of the chat in a stream sent so far (the pieces arrive as they go)

    # -- What the test says ----------------------------------------------------------------------------------------

    def answer(self, use: str, *texts) -> None:
        """The next answers of a use, in order: a text, or for the chat a dict with its `content` and its `logprobs`
        (those of OpenAI: {"content": [{"token", "logprob", "top_logprobs"}]}), which it gives when asked or not."""
        self._answers.setdefault(use, []).extend(texts)

    def refuse(self, use: str = "*", status: int = 422, message: str = REFUSAL) -> None:
        self._refusals[use] = (status, t(message))

    def unavailable(self, use: str = "*") -> None:
        self._refusals[use] = (503, UNAVAILABLE)

    def hold(self, use: str) -> None:
        self._held.add(use)

    def finish(self, job_id: str, error: str = "") -> dict:
        job = self.jobs[job_id]
        if job["status"] in ("queued", "running"):
            self._end(job, error)
        return job

    def allow(self, use: str = "*") -> None:
        if use == "*":
            self._refusals.clear()
        else:
            self._refusals.pop(use, None)

    # -- What the service asked ------------------------------------------------------------------------------------

    def _use_of(self, route: contract.Route, model: str) -> str:
        """The use of the service that allows a model in a route: that of the model by default or, as queve does
        (projects/catalog.py, uses_model), any of its family."""
        mine = [use for use in route.uses if use in self.uses]
        own = [use for use in mine if model in (self.models.get(use), exact(self.models.get(use) or ""))]
        return next(iter(own or [use for use in mine if FAMILIES[use] == FAMILY_OF.get(model)]), "")

    def allowed(self, route: contract.Route | None, model: str, path: str, body: dict) -> str:
        """What of the `uses` of the service allows this request, or Unexpected."""
        if route is contract.MODELS:
            return "models"
        if route is not None and not route.jobs:
            if use := self._use_of(route, model):
                return use
            for use in self.uses:
                if use.startswith("model:") and fnmatch(model, use[len("model:"):]):
                    return use
            wanted = next((u for u in route.uses if self.models.get(u) == model), "")
            raise Unexpected(f"the service asked {route.name} to the model {model!r}, but its manifest does not say "
                             f"that it uses it: add {wanted or f'model:{model}'!r} to `uses` of its [[service]]")
        if path.startswith(QUEVE_API + "/jobs"):
            jobs = [u for u in self.uses if u.startswith("jobs:")]
            kind = body.get("type", "") if isinstance(body, dict) else ""
            made = self.jobs.get(path[len(QUEVE_API + "/jobs/"):].split("/")[0]) if not kind else None
            kind = made["type"] if made else kind
            if kind and f"jobs:{kind}" in jobs:
                return f"jobs:{kind}"
            if not kind and jobs:
                return jobs[0]
            raise Unexpected(f"the service asked the jobs of queve ({path}{', type ' + kind if kind else ''}), but its "
                             f"manifest does not say that it uses them: add 'jobs:<type>' to `uses`")
        raise Unexpected(f"the service asked {path}, which is not a public route that the doubles know")

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and request.url.raw_path.decode() in self.images:
            return httpx.Response(200, content=point_png(), headers={"content-type": "image/png"})
        route = contract.route_of(request.method, path)
        body, files = _body(request)
        model = str(body.get("model", "")) if isinstance(body, dict) else ""
        use = self.allowed(route, model, path, body)
        call = Call(route.name if route else path[len(QUEVE_API):], use, request.method, path, model, body)
        self.calls.append(call)
        if route is not None and route.request is not None:
            checked = {**body, **{name: "" for name in files}} if route.body == "form" else body
            if problems := contract.errors(route.request, checked):
                raise Unexpected(f"the request of {route.name} does not hold with the contract of queve: "
                                 f"{'; '.join(problems)}")
        self._request = request
        response = self._refused(route, use) or self._programmed(route, call, body, files)
        if route is not None and not route.jobs and route is not contract.MODELS:
            _door_headers(response, model, streamed=bool(isinstance(body, dict) and body.get("stream")))
        call.status = response.status_code
        if route is not None:
            _check(route, response)
        return response

    def _refused(self, route: contract.Route | None, use: str) -> httpx.Response | None:
        refusal = self._refusals.get(use) or self._refusals.get("*")
        if refusal is None:
            return None
        status, message = refusal
        # The error of OpenAI in every route, as the door gives it (as LiteLLM 1.114.1: door/entry.py, refusal).
        return httpx.Response(status, json={"error": {"message": message, "type": ERROR_TYPES.get(
            status, "invalid_request_error"), "param": None, "code": str(status)}})

    def _next(self, use: str) -> str | dict | None:
        queued = self._answers.get(use)
        return queued.pop(0) if queued else None

    def _programmed(self, route, call: Call, body: dict, files: dict) -> httpx.Response:
        if route is None:
            raise Unexpected(f"the doubles do not answer {call.method} {call.path} of the API of queve")
        if route.jobs:
            return self._job_route(route, call, body)
        now = int(time.time())
        if route is contract.CHAT:
            asked = _last_user_text(body.get("messages"))
            text = self._next(call.use)
            given = text if isinstance(text, dict) else {}
            text = f"[simulado] {asked}" if text is None else str(given.get("content", "")) if given else text
            # The probabilities of its tokens, as a model of vLLM gives them with "logprobs": true (those given, or
            # each word certain, with as many alternatives as top_logprobs asks: only itself).
            logprobs = given.get("logprobs")
            if logprobs is None and body.get("logprobs"):
                logprobs = logprobs_of(text, int(body.get("top_logprobs") or 0))
            # The tools that it asks for (an agent: `tool_calls` of what the test answers, each {id, name, arguments}).
            tools = given.get("tool_calls") or []
            if body.get("stream"):
                return _streamed(f"chatcmpl-double-{len(self.calls)}", now, exact(call.model), text, _usage(
                    _tokens(json.dumps(body.get("messages", []), ensure_ascii=False)), _tokens(text)),
                    (body.get("stream_options") or {}).get("include_usage", False), self, tools=tools)
            return httpx.Response(200, json={
                "id": f"chatcmpl-double-{len(self.calls)}", "object": "chat.completion", "created": now,
                "model": exact(call.model), "choices": [{"index": 0, "message": {
                    "role": "assistant", "content": text,
                    **({"tool_calls": [{"id": t["id"], "type": "function", "function": {
                        "name": t["name"], "arguments": t["arguments"]}} for t in tools]} if tools else {})},
                                                  "finish_reason": "tool_calls" if tools else "stop",
                                                  **({"logprobs": logprobs} if logprobs is not None else {})}],
                "usage": _usage(_tokens(json.dumps(body.get("messages", []), ensure_ascii=False)), _tokens(text))})
        if route is contract.COMPLETIONS:
            # The old format (/v1/completions): the prompt as the chat takes the message of the person.
            prompt = body["prompt"]
            asked = str(prompt[0] if isinstance(prompt, list) and prompt else prompt)
            text = self._next(call.use)
            text = f"[simulado] {asked}" if text is None else str(text.get("content", "") if isinstance(text, dict)
                                                                     else text)
            used = _usage(_tokens(asked), _tokens(text))
            if body.get("stream"):
                return _streamed_text(f"cmpl-double-{len(self.calls)}", now, exact(call.model), text, used,
                                      bool((body.get("stream_options") or {}).get("include_usage")), self)
            return httpx.Response(200, json={
                "id": f"cmpl-double-{len(self.calls)}", "object": "text_completion", "created": now,
                "model": exact(call.model), "choices": [{"index": 0, "text": text, "finish_reason": "stop"}], "usage": used})
        if route is contract.EMBEDDINGS:
            texts = body["input"] if isinstance(body["input"], list) else [body["input"]]
            return httpx.Response(200, json={
                "object": "list", "model": exact(call.model),
                "data": [{"object": "embedding", "index": i, "embedding": vector(str(t), self.dimensions)}
                         for i, t in enumerate(texts)],
                "usage": {"prompt_tokens": sum(_tokens(str(t)) for t in texts),
                          "total_tokens": sum(_tokens(str(t)) for t in texts)}})
        if route is contract.RERANK:
            words = set(str(body["query"]).lower().split())
            scores = [len(words & set(str(d).lower().split())) / (len(words) or 1) for d in body["documents"]]
            ranked = sorted(range(len(scores)), key=lambda i: -scores[i])[:body.get("top_n") or len(scores)]
            return httpx.Response(200, json={"results": [{"index": i, "relevance_score": scores[i]} for i in ranked]})
        if route is contract.TRANSCRIPTION:
            audio = next(iter(files.values()), b"")
            text = self._next(call.use)
            text = f"[simulado] {len(audio)} bytes de audio" if text is None else text
            kind = body.get("response_format", "json")
            if kind == "json":
                return httpx.Response(200, json={"text": text})
            if kind == "verbose_json":
                return httpx.Response(200, json={"text": text, "language": body.get("language", "es"),
                                                 "duration": 0.1})
            if kind in ("text", "srt", "vtt"):
                return httpx.Response(200, text=text, headers={"content-type": "text/plain; charset=utf-8"})
            raise Unexpected(f"the transcription with response_format {kind!r}")
        if route is contract.SPEECH:
            kind = body.get("response_format", "mp3")
            audio = {"mp3": silent_mp3, "wav": silent_wav, "pcm": lambda: silent_wav()[44:]}.get(kind)
            if audio is None:
                raise Unexpected(f"the doubles speak in mp3, wav or pcm, not {kind!r}")
            return httpx.Response(200, content=audio(), headers={
                "content-type": {"mp3": "audio/mpeg", "wav": "audio/wav", "pcm": "audio/pcm"}[kind]})
        if route is contract.IMAGES:
            kind, n = body.get("response_format") or "b64_json", int(body.get("n") or 1)
            if kind == "url":       # an address of queve for each one, which opens it without a key (jobs/files/answers.py)
                made = [f"/v1/files/file-{secrets.token_hex(12)}/content?access=f.{now + 3600}.double" for _ in range(n)]
                self.images.update(made)
                return httpx.Response(200, json={"created": now, "data": [{"b64_json": None, "url": BASE + a} for a in made]})
            if kind != "b64_json":
                raise Unexpected(f"the images with response_format {kind!r}: queve refuses it")
            image = base64.b64encode(point_png()).decode()
            return httpx.Response(200, json={"created": now, "data": [{"b64_json": image} for _ in range(n)]})
        if route is contract.MODELS:
            return self._listed()
        raise Unexpected(f"the route {route.name}")

    def _listed(self) -> httpx.Response:
        """GET /models: the names that the uses allow and what each one is."""
        families = {self.models[u]: FAMILIES[u] for u in self.uses if u in self.models and u in FAMILIES}
        of_service = self._request is not None and self._request.url.params.get("for_service") == "true"
        if of_service:      # those that the service may ask: every alias of the families of its uses
            families = {name: family for name, family in {**FAMILY_OF, **families}.items()
                        if family in families.values() and name not in DESCRIBED_EXACT}
        names = sorted(set(families)
                       | {u[len("model:"):] for u in self.uses if u.startswith("model:") and "*" not in u})
        # Then their exact names: who may ask for an alias may ask for its model by its name.
        for name in [n for n in names if n in DESCRIBED and not of_service]:
            names.append(exact(name))
            families.setdefault(exact(name), families.get(name, ""))
        entries = [
            {"id": n, "object": "model",
             **({"mode": MODES[families[n]], "family": families[n]} if families.get(n) else {}),
             **_described(n),
             **({"deferred": True, "deferred_factor": 0.5, "pricing": self.pricing[families[n]]} if families.get(n) else {}),
             **self.said.get(n, {})}
            for n in dict.fromkeys(names) if self.said.get(n, {}) is not None]
        return httpx.Response(200, json={"object": "list", "data": [
            {field: value for field, value in entry.items() if value is not None} for entry in entries]})

    # -- The jobs ----------------------------------------------------------------------------------------------------

    def _job_route(self, route: contract.Route, call: Call, body: dict) -> httpx.Response:
        if route is contract.JOBS_CREATE:
            return self._job_create(call, body)
        if route is contract.JOBS_LIST:
            return httpx.Response(200, json={"object": "list", "data": list(reversed(self.jobs.values())),
                                             "has_more": False, "first_id": next(reversed(self.jobs), None),
                                             "last_id": next(iter(self.jobs), None)})
        job_id = call.path[len(QUEVE_API + "/jobs/"):].split("/")[0]
        job = self.jobs.get(job_id)
        if job is None:
            return _api_error(404, t("The job {0} does not exist.", job_id), "not_found")
        if route is contract.JOBS_CANCEL:
            if job["status"] in ("queued", "running"):
                self._end(job, cancelled=True)
            return httpx.Response(200, json=job)
        if route is contract.JOBS_RESULT:
            if job["status"] != "completed":
                return _api_error(409, t("The job has not ended (state: {0}).", job['status']), "not_completed")
            fmt, content = self._results[job["id"]]
            asked = self._request.url.params.get("format", "") if self._request is not None else ""
            if asked and asked != fmt:
                return _api_error(400, t("Available formats: {0}.", fmt), "invalid_format")
            return httpx.Response(200, content=content, headers={
                "content-type": RESULT_TYPES.get(fmt, "application/octet-stream")})
        return httpx.Response(200, json=job)

    def _job_create(self, call: Call, body: dict) -> httpx.Response:
        """POST /jobs as queve answers it (jobs/api/jobs.py, create_job): its Idempotency-Key (the same order again, 200 with
        the job it made and Idempotent-Replayed; of another type, 409) and its webhook (webhooks.problem, of
        production: https and a public host; the secret, only in the answer of the first order)."""
        params = body.get("params") or {}
        if isinstance(params, str):
            try:
                params = json.loads(params or "{}")
            except ValueError:
                return _api_error(400, t("The parameters are not valid JSON."), "invalid_params")
        kind = str(body["type"])
        key = (self._request.headers.get("Idempotency-Key", "") if self._request is not None else "").strip()
        if len(key) > 255:
            return _api_error(400, t("Idempotency-Key has 255 characters at most."), "invalid_idempotency_key")
        if key and key in self._keys:
            made = self.jobs[self._keys[key]]
            if made["type"] != kind:
                return _api_error(409, t("That Idempotency-Key was already used for a job of another type."),
                                  "idempotency_key_reused")
            return httpx.Response(200, json=made, headers={"Idempotent-Replayed": "true"})
        hook = body.get("webhook")
        if hook is not None and (reason := webhook_problem(hook)):
            return _api_error(400, reason, "invalid_webhook")
        params = {**params, **{k: v for k, v in body.items() if k not in ("type", "params", "webhook")}}
        job_id = f"job_double{len(self.jobs) + 1:04d}"
        now = int(time.time())
        job = {"id": job_id, "object": "job", "type": kind, "title": kind, "status": "queued",
               "status_label": t("Queued"), "url": f"/p/proyecto-suelto/jobs/{job_id}", "project": "proyecto-suelto",
               "created_at": now, "started_at": None, "finished_at": None, "estimated_end": now + 60,
               "deadline": None, "deadline_at_risk": False,
               "priority": "medium", "expires_at": None,
               "progress": {"parts_total": 1, "parts_done": 0, "percent": 0}, "estimated_cost": "0.00",
               "cost": "0.00", "params": params, "results": [], "error": None, "details": {}}
        self.jobs[job_id] = job
        if key:
            self._keys[key] = job_id
        text = self._next(call.use)
        fmt = RESULTS.get(kind, "txt")
        content = text.encode() if text is not None else {
            "mp3": silent_mp3, "zip": _zip_of_point}.get(fmt, lambda: f"[simulado] {kind}\n".encode())()
        self._results[job_id] = (fmt, content)
        if call.use not in self._held:
            self._end(job)
        answer = dict(job)
        if hook is not None:
            answer["webhook"] = {"url": str(body["webhook"]), "secret": "double-secret"}
        return httpx.Response(201, json=answer)

    def _end(self, job: dict, error: str = "", cancelled: bool = False) -> None:
        now = int(time.time())
        status = "cancelled" if cancelled else "failed" if error else "completed"
        job.update(status=status, status_label={"cancelled": t("Cancelled"), "failed": t("Failed"),
                                                "completed": t("Completed")}[status],
                   started_at=job["started_at"] or now, finished_at=now, estimated_end=None,
                   expires_at=now + 7 * 86400, error=error or None,
                   results=[self._results[job["id"]][0]] if status == "completed" else [],
                   progress={"parts_total": 1, "parts_done": 1 if status == "completed" else 0,
                             "percent": 100 if status == "completed" else 0})


def webhook_problem(url) -> str:
    """Why `url` cannot be the webhook of a job, as queve says it in production (jobs/queue/webhooks.py, problem): https, a
    host without user nor password, and a public one (here, without resolving it: not a name of this machine nor an
    address that is not of the Internet)."""
    import ipaddress

    from queve_common import addresses

    if not isinstance(url, str) or len(url) > 500:
        return t("«webhook» is an address of up to 500 characters.")
    try:
        host, _ = addresses.host_of(url, query=True)
    except addresses.NotAllowed:
        host = ""
    if not host or not url.startswith("https:"):
        return t("«webhook» has to be an https address, without user or password.")
    try:
        public = addresses.is_public(ipaddress.ip_address(host))
    except ValueError:
        public = "." in host and not host.endswith((".localhost", ".local", ".internal", ".test"))
    return "" if public else t("«webhook» has to be a public address on the Internet.")


def _api_error(status: int, message: str, code: str) -> httpx.Response:
    """An error of the API of queve (projects/apikeys.api_error): that of OpenAI, with its code."""
    return httpx.Response(status, json={"error": {"message": message, "type": ERROR_TYPES.get(
        status, "invalid_request_error"), "param": None, "code": code}})


def _zip_of_point() -> bytes:
    import zipfile

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("image-1.png", point_png())
    return out.getvalue()


def _streamed(id_: str, created: int, model: str, text: str, usage: dict, with_usage: bool,
              sent_to=None, tools: list | None = None) -> httpx.Response:
    """The answer of the chat in a stream (contract.CHAT_CHUNK): a piece for each word, the tools that it asks for (each
    in two pieces, its name and then its arguments, as a model gives them), the end, its tokens (if they were asked)
    and [DONE], sent one line at a time (`sent_to.streamed` counts those sent)."""
    head = {"id": id_, "object": "chat.completion.chunk", "created": created, "model": model}
    words = text.split(" ") if text or not tools else []
    pieces = [{**head, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""},
                                    "finish_reason": None}]}]
    pieces += [{**head, "choices": [{"index": 0, "delta": {"content": ("" if i == 0 else " ") + word},
                                     "finish_reason": None}]} for i, word in enumerate(words)]
    for i, tool in enumerate(tools or []):
        pieces.append({**head, "choices": [{"index": 0, "delta": {"tool_calls": [{
            "index": i, "id": tool["id"], "type": "function", "function": {"name": tool["name"], "arguments": ""}}]},
            "finish_reason": None}]})
        pieces.append({**head, "choices": [{"index": 0, "delta": {"tool_calls": [{
            "index": i, "function": {"arguments": tool["arguments"]}}]}, "finish_reason": None}]})
    pieces.append({**head, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if tools else "stop"}]})
    if with_usage:
        pieces.append({**head, "choices": [], "usage": usage})
    lines = [f"data: {json.dumps(p, ensure_ascii=False)}\n\n" for p in pieces] + ["data: [DONE]\n\n"]

    def sent():        # one line at a time, as the door sends them: what reads it whole waits for all
        for line in lines:
            if sent_to is not None:
                sent_to.streamed += 1
            yield line.encode()

    response = httpx.Response(200, content=sent(), headers={"content-type": contract.STREAM_TYPE})
    response.extensions["double_text"] = "".join(lines)     # for _check, which does not read the stream
    return response


def _streamed_text(id_: str, created: int, model: str, text: str, usage: dict, with_usage: bool,
                   sent_to=None) -> httpx.Response:
    """A completion of the old format in a stream (contract.TEXT_CHUNK): a piece for each word with its `text`, the
    end, its tokens (if they were asked) and [DONE]."""
    head = {"id": id_, "object": "text_completion", "created": created, "model": model}
    words = text.split(" ")
    pieces = [{**head, "choices": [{"index": 0, "text": ("" if i == 0 else " ") + word, "finish_reason": None}]}
              for i, word in enumerate(words)]
    pieces.append({**head, "choices": [{"index": 0, "text": "", "finish_reason": "stop"}]})
    if with_usage:
        pieces.append({**head, "choices": [], "usage": usage})
    lines = [f"data: {json.dumps(p, ensure_ascii=False)}\n\n" for p in pieces] + ["data: [DONE]\n\n"]

    def sent():
        for line in lines:
            if sent_to is not None:
                sent_to.streamed += 1
            yield line.encode()

    response = httpx.Response(200, content=sent(), headers={"content-type": contract.STREAM_TYPE})
    response.extensions["double_text"] = "".join(lines)
    return response


def _check(route: contract.Route, response: httpx.Response) -> None:
    """That an answer of the double holds with the contract: its JSON, or its type of file."""
    if response.status_code < 400 and response.headers.get("content-type", "").startswith(contract.STREAM_TYPE):
        text = response.extensions.get("double_text")
        text = response.text if text is None else text
        chunk = contract.TEXT_CHUNK if route is contract.COMPLETIONS else contract.CHAT_CHUNK
        problems = [p for piece in contract.chunks(text) for p in contract.errors(chunk, piece, True)]
        if problems:
            raise Unexpected(f"the double answered {route.name} in a stream with what queve does not give: "
                             f"{'; '.join(problems)}")
        return
    if response.status_code >= 400:
        schema = route.refusal
        problems = contract.errors(schema, response.json(), True) if schema else []
    elif route.response is None:
        kind = response.headers.get("content-type", "")
        problems = [] if kind.startswith(route.media) else [f"the type {kind!r}, not {route.media}…"]
    else:
        problems = contract.errors(route.response, response.json(), True)
    if problems:
        raise Unexpected(f"the double answered {route.name} with what queve does not give: {'; '.join(problems)}")


def _body(request: httpx.Request) -> tuple[dict, dict[str, bytes]]:
    """The JSON of a request, or the fields of its form and its files."""
    kind = request.headers.get("content-type", "")
    content = request.read()
    if not content:
        return {}, {}
    if kind.startswith("multipart/form-data"):
        message = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + kind.encode("latin-1") + b"\r\n\r\n"
                                                      + content)
        fields, files = {}, {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            data = part.get_payload(decode=True) or b""
            if part.get_filename() is not None:
                files[str(name)] = data
            elif name:
                fields[str(name)] = data.decode()
        return fields, files
    try:
        return json.loads(content), {}
    except ValueError:
        raise Unexpected(f"a request to {request.url.path} whose body is not JSON nor a form") from None


def _last_user_text(messages) -> str:
    for m in reversed(messages or []):
        if isinstance(m, dict) and m.get("role") == "user":
            content = m.get("content", "")
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
            return str(content)
    return ""


def logprobs_of(text: str, top: int = 0) -> dict:
    """The logprobs of OpenAI for a text: each word a token, certain (logprob 0), its alternatives only itself."""
    def token(t: str) -> dict:
        return {"token": t, "logprob": 0.0, "bytes": list(t.encode())}
    words = [w for w in text.replace(" ", " \0").split("\0") if w] or [""]
    return {"content": [{**token(w), "top_logprobs": [token(w)][:top]} for w in words]}


def _tokens(text: str) -> int:
    return max(1, len(text.split()))


def _usage(prompt: int, completion: int) -> dict:
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}


# -- Small valid files ---------------------------------------------------------------------------------------------

def vector(text: str, dimensions: int = DIMENSIONS) -> list[float]:
    """A vector of `dimensions`, always the same for the same text, of length 1."""
    values, counter = [], 0
    while len(values) < dimensions:
        values += [b - 127.5 for b in hashlib.sha256(f"{counter}:{text}".encode()).digest()]
        counter += 1
    values = values[:dimensions]
    norm = math.sqrt(sum(v * v for v in values)) or 1
    return [v / norm for v in values]


def silent_wav() -> bytes:
    """A tenth of a second of silence, in WAV (16 kHz, mono)."""
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 1600)
    return out.getvalue()


def silent_mp3() -> bytes:
    """A quarter of a second of silence, in MP3: ten frames of MPEG-1 layer III (128 kb/s, 44.1 kHz, mono) without
    sound."""
    return (b"\xff\xfb\x90\xc4" + b"\0" * 413) * 10


def point_png() -> bytes:
    """An image of one grey point, in PNG."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0\x80")) + chunk(b"IEND", b""))
