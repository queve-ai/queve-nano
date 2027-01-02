"""The models of queve (/api/openai/v1, by the door, which measures and charges each request) on behalf of the person of
a delegated token: they pay in their project, with the rules and limits of the web (docs/backlog/service-sdk.md, 4,
decision 7). A refusal (the quota, the limits of the person, a model that the project does not offer) is Refused, with
the message for the person; a model that does not answer, Unavailable.

    models.chat(messages, model="", **params) -> str        the answer of the chat of OpenAI
    models.stream(messages, model="", **params)             the same as it comes: {"delta": text}…, {"usage": {…}}
    models.complete(body) -> dict                           a request of /chat/completions as it is, its answer
    models.turn(messages, tools=[…], model="", **params)    one turn of an agent as it comes: {"reasoning"}, {"delta"},
                                                            {"tool_calls": [{id, name, arguments}]}, {"usage"}
    models.embeddings(texts, model="") -> list[list[float]]
    models.rerank(query, documents, model="") -> list[float]   the relevance of each document, in their order
    models.speak(text, voice="", format="mp3") -> bytes    the audio of a text (/audio/speech)
    models.image(prompt, n=1, size="") -> list[bytes]      the images of a prompt, in PNG (/images/generations)
    models.list() -> list[str]                              GET /models: those that the person may ask
    models.details() -> list[Model]                         what each model that the service may ask for the person is, and what
                                                            it costs (model_details.py): None, what nobody says
    models.options(use) -> list[Option]                     those that serve for a use, by the `model_needs` of the manifest
                                                            of the service: the one by default first
    models.pick(use, asked="") -> str                       the one to ask: that which the person chose, if it is an option
    models.default(use) -> str                              the model of a use, that of the catalog of compute of queve
    models.without_reasoning(request, model="") -> dict     the fields that ask the model not to reason in that type of
                                                            request, if queve says so (the catalog of compute)
"""

from __future__ import annotations

import builtins
import json
import logging

from queve_common.texts import texts_of

from .connection import refused_of
from .errors import QueveError, Refused
from .model_details import Model, Option, needs_of, options, read

t = texts_of(__file__)

log = logging.getLogger("queve_service.models")

# How the refusals of the door for the person begin (door/entry.py, projects/quota.py): the door puts them in the
# error of some routes (the images: "422: …", or an exception with the text quoted), and the person reads them alone. Those of
# this repository come in English or in Spanish; those of the door of queve, always in Spanish.
REFUSALS = ("You have reached", "The project «", "Has alcanzado", "El proyecto «", "Ya no puedes usar", "Servicio saturado")


def person_message(message: str) -> str:
    """The refusal of the door as the person reads it, out of what the gateway wrapped it in."""
    for start in REFUSALS:
        if start in message:
            return message[message.index(start):].split("'", 1)[0].split('"', 1)[0]
    return message


# A quota that ran out, as the door says it: as LiteLLM 1.114.1 answers a budget that ran out (422 budget_exceeded;
# to LibreChat, a 400 with that type: docs/design/custom-services.md, 4.7).
BUDGET_EXCEEDED = "budget_exceeded"


def model_refusal(response) -> Refused:
    """A refusal of the models, as the service gives it back to the person: their quota (422 budget_exceeded, also the
    speech, which says it in `detail`) and their limit per minute (429) as they came, with their Retry-After; any
    other, 400 (the model did not take what the service asked on their behalf), with its code or `model_refused`. A
    route of the service gives it back without more (web.route)."""
    found = refused_of(response)
    exhausted = found.status == 422 or found.type == BUDGET_EXCEEDED
    status = 422 if exhausted else 429 if found.status == 429 else 400
    return Refused(status, person_message(found.message) or t("The model has not accepted the request."),
                   found.code or "model_refused", type=BUDGET_EXCEEDED if exhausted else found.type,
                   headers=found.headers)


class Models:
    """The models of queve: on behalf of a person (their delegated token, or their key; the door charges them), or,
    with `platform`, those of the platform (the key of the service in the gateway: a hook, a periodic task, what is not
    of any person and no project pays)."""

    def __init__(self, connection, token: str, defaults: dict | None = None, *, platform: bool = False):
        self.connection, self._defaults, self.platform = connection, defaults, platform
        self.token = connection.platform_key if platform else token
        if platform and connection.lacks_platform_key:
            from .gateway_keys import SECRET, variable

            log.error("the service %s asks the models of the platform without its key (%s, or %s)", connection.service,
                      variable(connection.service), SECRET)

    def default(self, use: str) -> str:
        """The model of a use (`chat`, `embedding`…), that of the catalog of compute of the queve that answers: those
        of the context of the request (ctx.models) or, without one (a hook, a periodic task), what queve says (GET
        /internal/v1/default-models, kept a while by the connection). Never the last context of the process nor a table of
        the SDK; a use that queve does not know, QueveError (unknown_use)."""
        found = self._defaults if self._defaults else self.connection.model_defaults()
        if not found.get(use):
            if self.platform:       # nobody to answer: a mistake of the configuration of the service, for its log
                log.error("the service %s asks the model of the use %r, which queve does not have",
                          self.connection.service, use)
                raise QueveError(500, t("queve has no model by default for «{0}».", use), "unknown_use")
            raise QueveError(400, t("queve has no model by default for «{0}».", use), "unknown_use")
        return found[use]

    def without_reasoning(self, request: str, model: str = "") -> dict:
        """The fields that a request of that type adds to ask the model not to reason (`chat_template_kwargs` of Qwen…),
        if the catalog of compute of queve says that the type goes without reasoning with that model (GET
        /internal/v1/default-models, kept a while); otherwise, none: it reasons as the model does. They depend on the
        model, so a service never writes them (docs/design/notebooks.md, 8.4)."""
        found = self.connection.model_reasoning().get(model or self.default("chat")) or {}
        return dict(found.get("disable") or {}) if request in (found.get("without") or ()) else {}

    def _post(self, path: str, body: dict, **kwargs):
        response = self.connection.send("openai", "POST", f"{self.connection.openai}{path}",
                                        headers={"Authorization": f"Bearer {self.token}"}, json=body, **kwargs)
        if response.status_code >= 400:
            raise model_refusal(response)
        return response

    def complete(self, body: dict) -> dict:
        return self._post("/chat/completions", body).json()

    def chat(self, messages: builtins.list[dict], *, model: str = "", **params) -> str:
        found = self.complete({"model": model or self.default("chat"), "messages": messages, **params})
        return found["choices"][0]["message"]["content"] or ""

    def stream(self, messages: builtins.list[dict], *, model: str = "", **params):
        """Each piece as it comes (the lines of Server-Sent Events, read one by one), not the answer whole before the
        first: the person sees the text while the model writes it. Leaving the loop early closes the request."""
        body = {"model": model or self.default("chat"), "messages": messages, "stream": True,
                "stream_options": {"include_usage": True}, **params}
        with self.connection.stream("openai", "POST", f"{self.connection.openai}/chat/completions",
                                    headers={"Authorization": f"Bearer {self.token}"}, json=body) as response:
            if response.status_code >= 400:
                response.read()
                raise model_refusal(response)
            for line in response.iter_lines():
                if not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                data = json.loads(line[5:])
                for choice in data.get("choices") or []:
                    if text := (choice.get("delta") or {}).get("content"):
                        yield {"delta": text}
                if data.get("usage"):
                    yield {"usage": data["usage"]}

    def turn(self, messages: builtins.list[dict], *, tools: builtins.list[dict] | None = None, model: str = "", **params):
        """One turn of an agent (the chat with `tools`, its function definitions), as it comes: what the model reasons,
        {"reasoning": text}, and writes, {"delta": text}, for each piece; the tools that it asks for, {"tool_calls":
        [{"id", "name", "arguments"}]} (`arguments`, the JSON text as it came), once it has asked for all of them; and
        {"usage": {…}} at the end. Leaving the loop early closes the request."""
        body = {"model": model or self.default("chat"), "messages": messages, "stream": True,
                "stream_options": {"include_usage": True}, **({"tools": tools} if tools else {}), **params}
        calls: dict[int, dict] = {}
        with self.connection.stream("openai", "POST", f"{self.connection.openai}/chat/completions",
                                    headers={"Authorization": f"Bearer {self.token}"}, json=body) as response:
            if response.status_code >= 400:
                response.read()
                raise model_refusal(response)
            for line in response.iter_lines():
                if not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                data = json.loads(line[5:])
                for choice in data.get("choices") or []:
                    delta = choice.get("delta") or {}
                    # vLLM and llama.cpp give the reasoning apart, as `reasoning_content` or `reasoning`.
                    if thought := delta.get("reasoning_content") or delta.get("reasoning"):
                        yield {"reasoning": thought}
                    if text := delta.get("content"):
                        yield {"delta": text}
                    for piece in delta.get("tool_calls") or []:
                        call = calls.setdefault(piece.get("index", len(calls)), {"id": "", "name": "", "arguments": ""})
                        function = piece.get("function") or {}
                        call["id"] = piece.get("id") or call["id"]
                        call["name"] += function.get("name") or ""
                        call["arguments"] += function.get("arguments") or ""
                if data.get("usage"):
                    if calls:
                        yield {"tool_calls": [calls[i] for i in sorted(calls)]}
                        calls = {}
                    yield {"usage": data["usage"]}
        if calls:
            yield {"tool_calls": [calls[i] for i in sorted(calls)]}

    def rerank(self, query: str, documents: builtins.list[str], *, model: str = "", **params) -> builtins.list[float]:
        """The relevance of each document for `query`, in the order of `documents` (higher, more): /rerank gives them
        sorted and perhaps not all, so a document that it leaves out has 0."""
        documents = list(documents)
        if not documents:
            return []
        found = self._post("/rerank", {"model": model or self.default("rerank"), "query": query,
                                       "documents": documents, "top_n": len(documents), **params}).json()
        scores = [0.0] * len(documents)
        for item in found.get("results") or []:
            scores[int(item["index"])] = float(item.get("relevance_score", item.get("score", 0)))
        return scores

    def embeddings(self, texts: builtins.list[str], *, model: str = "") -> builtins.list[builtins.list[float]]:
        found = self._post("/embeddings", {"model": model or self.default("embedding"), "input": texts}).json()
        return [d["embedding"] for d in sorted(found["data"], key=lambda d: d["index"])]

    def speak(self, text: str, *, voice: str = "", format: str = "mp3", model: str = "", timeout: float = 300,
              **params) -> bytes:
        """The audio of `text`, in `format` (mp3, wav…), with the voice `voice` or that of the server. A long text takes
        a while: `timeout`, in seconds."""
        body = {"model": model or self.default("tts"), "input": text, "response_format": format,
                **({"voice": voice} if voice else {}), **params}
        return self._post("/audio/speech", body, timeout=timeout).content

    def image(self, prompt: str, *, n: int = 1, size: str = "", model: str = "", timeout: float = 300,
              **params) -> builtins.list[bytes]:
        """The images of `prompt`, in PNG: `n` of them, of `size` (1024x1024) or that of the server."""
        import base64

        body = {"model": model or self.default("image"), "prompt": prompt, "n": n, "response_format": "b64_json",
                **({"size": size} if size else {}), **params}
        found = self._post("/images/generations", body, timeout=timeout).json()
        return [base64.b64decode(item["b64_json"]) for item in found.get("data") or [] if item.get("b64_json")]

    def list(self) -> builtins.list[str]:
        response = self.connection.send("openai", "GET", f"{self.connection.openai}/models",
                                        headers={"Authorization": f"Bearer {self.token}"})
        if response.status_code >= 400:
            raise model_refusal(response)
        return [m["id"] for m in response.json().get("data", [])]

    def details(self) -> builtins.list[Model]:
        """What each model is and what it costs (model_details.py), of those that this service may ask on behalf of the
        person: also those that only take deferred work now. Not the same as list(), which gives the names of those that the
        person may ask with a key of their own, whatever this service uses."""
        response = self.connection.send("openai", "GET", f"{self.connection.openai}/models",
                                        headers={"Authorization": f"Bearer {self.token}"},
                                        params={"for_service": "true", "include_deferred": "true"})
        if response.status_code >= 400:
            raise model_refusal(response)
        return [read(m) for m in response.json().get("data", [])]

    def _fitting(self, use: str, service: str) -> builtins.list[Option]:
        return options(self.details(), use, needs_of(self.connection.manifest, use, service), self.default(use))

    def options(self, use: str, *, service: str = "") -> builtins.list[Option]:
        """The models between which the person may choose for a use: those that fit what the manifest says that the service
        needs (`model_needs`; `service`, which of its [[service]]). With one, or none, there is nothing to ask. A model whose
        alias is there too is not repeated by its exact name."""
        found = self._fitting(use, service)
        aliased = {o.exact for o in found if o.exact != o.name}
        return [o for o in found if o.name not in aliased]

    def pick(self, use: str, asked: str = "", *, service: str = "") -> str:
        """The model to ask for a use. `asked`, the one that the person chose: 400 model_not_offered if it does not serve.
        Without it, the one by default; if the person cannot use that one here, the only other one, or 400 model_needed for
        them to choose: the price of another one is not decided for them. With none, the one by default, whose refusal says why."""
        default, fitting = self.default(use), self._fitting(use, service)
        names = {name for o in fitting for name in (o.name, o.exact)}
        if asked:
            if asked not in names:
                raise QueveError(400, t("The model «{0}» does not work for this, or you cannot use it here.", asked), "model_not_offered")
            return asked
        if not fitting or default in names:
            return default
        others = [o.name for o in self.options(use, service=service)]
        if len(others) > 1:
            raise QueveError(400, t("The model «{0}» cannot be used in this project now. Choose another: {1}.",
                                    default, ', '.join(others)), "model_needed")
        return others[0]
