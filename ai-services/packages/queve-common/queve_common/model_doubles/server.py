"""The HTTP server of the doubles of the model engines: one engine (vllm, llamacpp, infinity or speaches) with the routes of
OpenAI that queve uses of it (and /v1/completions, the old format, which both LLM engines serve), its health, its key and its metrics, as the real one answers them (the contracts of
gpu-services/vllm, llamacpp, infinity and speech, api.yaml). Standard library only.

The LLMs hold their slots for as long as the tokens that they write take (`token_seconds` each), with `parallel`
requests at a time and the rest waiting (vLLM: by their priority; llama.cpp, in their order, "deferred"): so the
admission queue of the door, the picker of the gateway and the scheduler see the load that they read in its metrics.
"""

from __future__ import annotations

import functools
import heapq
import hmac
import itertools
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import audio, chat, vectors

ENGINES = ("vllm", "llamacpp", "infinity", "speaches")
# The models of the double of Infinity, which serves both at once, with what each one can do.
INFINITY = {"embedding": "embed", "reranker": "rerank"}
# The voices of Kokoro that the double has (the Spanish ones, and some English ones).
VOICES = [{"id": v, "language": v[0]} for v in
          ("ef_dora", "em_alex", "em_santa", "af_heart", "af_bella", "am_adam", "bf_emma", "bm_george")]


@dataclass
class Settings:
    engine: str = "vllm"
    served_name: str = "llm"
    key: str = ""
    parallel: int = 64              # requests at a time (vLLM: --max-num-seqs; llama.cpp: --parallel)
    dimensions: int = 384           # of the embeddings (those of multilingual-e5-small, as in cpu)
    token_seconds: float = 0.01     # what each token written takes
    priorities: bool = True         # vLLM: --scheduling-policy priority (without it, it refuses a priority)
    runner: str = "generate"        # vLLM: generate (the chat) or pooling (the embeddings and the reranker)
    metrics: bool = True            # llama.cpp: --metrics
    context: int = 8192             # of a request: max_model_len of vLLM; of each slot of llama.cpp
    reasoning: int = 0              # the tokens that it reasons before each answer (0: a model that does not reason)
    preloaded: tuple[str, ...] = ("Systran/faster-whisper-tiny", "speaches-ai/Kokoro-82M-v1.0-ONNX")


@dataclass
class Load:
    """The requests in course and waiting, and those finished: what its /metrics says."""

    parallel: int
    lock: threading.Condition = field(default_factory=threading.Condition)
    running: int = 0
    waiting: list = field(default_factory=list)          # a heap of (priority, arrival)
    finished: dict = field(default_factory=dict)         # {finished_reason: count}
    prompt_tokens: int = 0
    generated_tokens: int = 0
    _arrivals: itertools.count = field(default_factory=itertools.count)

    def enter(self, priority: int) -> None:
        with self.lock:
            turn = (priority, next(self._arrivals))
            heapq.heappush(self.waiting, turn)
            while self.running >= self.parallel or self.waiting[0] != turn:
                self.lock.wait()
            heapq.heappop(self.waiting)
            self.running += 1
            self.lock.notify_all()

    def leave(self, reason: str, prompt: int, generated: int) -> None:
        with self.lock:
            self.running -= 1
            self.finished[reason] = self.finished.get(reason, 0) + 1
            self.prompt_tokens += prompt
            self.generated_tokens += generated
            self.lock.notify_all()


def metrics(settings: Settings, load: Load) -> str:
    with load.lock:
        running, waiting, finished = load.running, len(load.waiting), dict(load.finished)
        prompt, generated = load.prompt_tokens, load.generated_tokens
    if settings.engine == "llamacpp":
        return ("# HELP llamacpp:prompt_tokens_total Number of prompt tokens processed.\n"
                "# TYPE llamacpp:prompt_tokens_total counter\n"
                f"llamacpp:prompt_tokens_total {prompt}\n"
                "# TYPE llamacpp:tokens_predicted_total counter\n"
                f"llamacpp:tokens_predicted_total {generated}\n"
                "# HELP llamacpp:requests_processing Number of requests processing.\n"
                "# TYPE llamacpp:requests_processing gauge\n"
                f"llamacpp:requests_processing {running}\n"
                "# HELP llamacpp:requests_deferred Number of requests deferred.\n"
                "# TYPE llamacpp:requests_deferred gauge\n"
                f"llamacpp:requests_deferred {waiting}\n")
    if settings.engine == "infinity":
        return ("# HELP infinity:requests_running Requests inside Infinity.\n"
                "# TYPE infinity:requests_running gauge\n"
                f"infinity:requests_running {float(running)}\n"
                "# HELP infinity:requests_waiting Requests waiting for their turn.\n"
                "# TYPE infinity:requests_waiting gauge\n"
                f"infinity:requests_waiting {float(waiting)}\n")
    labels = f'engine="0",model_name="{settings.served_name}"'
    lines = ["# HELP vllm:num_requests_running Number of requests in model execution batches.",
             "# TYPE vllm:num_requests_running gauge", f"vllm:num_requests_running{{{labels}}} {float(running)}",
             "# HELP vllm:num_requests_waiting Number of requests waiting to be processed.",
             "# TYPE vllm:num_requests_waiting gauge", f"vllm:num_requests_waiting{{{labels}}} {float(waiting)}",
             "# HELP vllm:request_success_total Count of successfully processed requests.",
             "# TYPE vllm:request_success_total counter"]
    # The KV cache, as vLLM tells its configuration: a gauge at 1 with it in its labels (here, room for its requests).
    kv = settings.context * settings.parallel
    lines += ["# HELP vllm:cache_config_info Information of the LLMEngine CacheConfig",
              "# TYPE vllm:cache_config_info gauge",
              f'vllm:cache_config_info{{block_size="16",engine="0",kv_cache_size_tokens="{kv}",'
              f'num_gpu_blocks="{kv // 16}"}} 1.0']
    for reason in sorted({"stop", "length", *finished}):
        lines.append(f'vllm:request_success_total{{{labels},finished_reason="{reason}"}} {float(finished.get(reason, 0))}')
    lines += ["# TYPE vllm:prompt_tokens_total counter", f"vllm:prompt_tokens_total{{{labels}}} {float(prompt)}",
              "# TYPE vllm:generation_tokens_total counter",
              f"vllm:generation_tokens_total{{{labels}}} {float(generated)}"]
    return "\n".join(lines) + "\n"


class Refused(Exception):
    def __init__(self, status: int, body):
        super().__init__(status)
        self.status, self.body = status, body


def refusal(engine: str, status: int, message: str, kind: str = "") -> Refused:
    """An error as that engine gives it."""
    if engine == "speaches":
        return Refused(status, {"detail": message})
    if engine == "llamacpp":
        kinds = {400: "invalid_request_error", 401: "authentication_error", 404: "not_found_error",
                 500: "server_error"}
        return Refused(status, {"error": {"code": status, "message": message, "type": kinds.get(status, kind)}})
    if engine == "infinity":
        kinds = {401: "authentication_error", 404: "not_found_error"}
        return Refused(status, {"error": {"message": message, "type": kinds.get(status, "invalid_request_error"),
                                          "param": None, "code": status}})
    kinds = {400: "BadRequestError", 404: "NotFoundError"}
    return Refused(status, {"error": {"message": message, "type": kind or kinds.get(status, "Error"),
                                      "param": None, "code": status}})


def infinity_does(model: str, what: str) -> None:
    """Infinity refuses a name that it does not have, and what its model cannot do."""
    if model not in INFINITY:
        raise refusal("infinity", 400, f"Invalid model: Engine for model name `{model}` not found.")
    if INFINITY[model] != what:
        raise refusal("infinity", 400, f"ModelNotDeployedError: model=`{model}` does not support `{what}`.")


def infinity_models(now: int) -> list[dict]:
    return [{"id": name, "object": "model", "created": now, "owned_by": "infinity", "backend": "torch",
             "capabilities": [can], "stats": {}} for name, can in INFINITY.items()]


def reranked(engine: str, body: dict, dimensions: int) -> tuple[list[dict], int]:
    """The results of a request to the reranker, the most relevant first, and its tokens."""
    if engine == "infinity":
        infinity_does(str(body.get("model")), "rerank")
    query, documents = body.get("query"), body.get("documents")
    if not isinstance(query, str) or not isinstance(documents, list):
        raise refusal(engine, 400, "Fields required: query, documents")
    texts = [d.get("text", "") if isinstance(d, dict) else str(d) for d in documents]
    scores = [vectors.score(query, t, dimensions) for t in texts]
    if engine == "infinity":        # the raw score, on the two sides of 0, or its sigmoid if it is asked for
        scores = [round(vectors.raw(s, body.get("raw_scores") is not False), 6) for s in scores]
    order = sorted(range(len(texts)), key=lambda i: -scores[i])
    if body.get("top_n"):
        order = order[:int(body["top_n"])]
    results: list[dict] = [{"index": i, "relevance_score": scores[i]} for i in order]
    for r in results:
        if engine == "vllm":
            r["document"] = {"text": texts[r["index"]]}
        elif engine == "infinity":
            r["document"] = texts[r["index"]] if body.get("return_documents") else None
    return results, vectors.tokens(query) + sum(vectors.tokens(t) for t in texts)


def make_server(address: tuple[str, int], settings: Settings) -> ThreadingHTTPServer:
    load = Load(settings.parallel)
    downloaded = set(settings.preloaded)
    engine = settings.engine

    error = functools.partial(refusal, engine)

    class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm = True      # or each answer in several writes waits 40 ms for an ACK
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # quieter logs
            pass

        # -- Answers

        def _send(self, status: int, body, content_type: str | None = "application/json") -> None:
            if isinstance(body, (dict, list)):
                data = json.dumps(body, ensure_ascii=False).encode()
            elif isinstance(body, str):
                data = body.encode()
            else:
                data = body
            self.send_response(status)
            if content_type:
                self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> None:
            if not settings.key:
                return
            given = self.headers.get("Authorization", "")
            if not hmac.compare_digest(given.encode(), f"Bearer {settings.key}".encode()):
                if engine == "vllm":
                    raise Refused(401, {"error": "Unauthorized"})
                if engine == "speaches":
                    raise Refused(403, {"detail": "Not authenticated" if not given else "Invalid API key"})
                raise error(401, "Invalid API Key")

        def _body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            self.unread = False
            return self.rfile.read(length) if length else b""

        def _json(self) -> dict:
            try:
                body = json.loads(self._body() or b"{}")
            except json.JSONDecodeError:
                raise error(400, "The body is not valid JSON") from None
            if not isinstance(body, dict):
                raise error(400, "The body must be an object")
            return body

        def _handle(self, routes: dict) -> None:
            path = self.path.split("?")[0]
            route = routes.get(path)
            self.unread = True
            if route is None and engine == "speaches" and self.command == "POST" and path.startswith("/v1/models/"):
                route = self._download
            try:
                if route is None:
                    raise error(404, f"Not found: {path}", "NotFoundError")
                route()
            except Refused as refused:
                # A refusal before its body was read (the key, the route): read now, or the connection, which the
                # gateway keeps, would take it for the start of the next request.
                if self.unread:
                    self._body()
                self._send(refused.status, refused.body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):  # noqa: N802
            self._handle({"/health": self._health, "/metrics": self._metrics, "/v1/models": self._models,
                          **({"/models": self._models} if engine != "infinity" else {}),
                          **({"/props": self._props} if engine == "llamacpp" else {})})

        def do_POST(self):  # noqa: N802
            if engine == "speaches":
                routes = {"/v1/audio/transcriptions": self._transcription, "/v1/audio/speech": self._speech}
            elif engine == "infinity":
                routes = {"/v1/embeddings": self._embeddings, "/v1/rerank": self._rerank}
            else:
                routes = {"/v1/chat/completions": self._chat, "/v1/completions": self._completion,
                          "/v1/embeddings": self._embeddings, "/v1/rerank": self._rerank, "/rerank": self._rerank}
                # vLLM serves the rerank of Cohere v2 as its /rerank; llama-server has no /v2/rerank
                # (docs/backlog/litellm-compatibility.md, 9).
                if engine == "vllm":
                    routes["/v2/rerank"] = self._rerank
            self._handle(routes)

        # -- Health, metrics and models

        def _health(self) -> None:
            if engine == "vllm":
                self._send(200, b"", None)
            elif engine == "llamacpp":
                self._send(200, {"status": "ok"})
            elif engine == "infinity":
                self._send(200, {"unix": time.time()})
            else:
                self._authorized()
                self._send(200, "OK", "text/plain; charset=utf-8")

        def _metrics(self) -> None:
            if engine == "speaches":
                raise error(404, "Not Found")
            if engine == "llamacpp":
                self._authorized()
                if not settings.metrics:
                    raise error(501, "This server does not support metrics endpoint.", "not_supported_error")
            self._send(200, metrics(settings, load), "text/plain; version=0.0.4; charset=utf-8")

        def _props(self) -> None:
            """llama.cpp: its slots and the context of each one."""
            self._authorized()
            self._send(200, {"default_generation_settings": {"n_ctx": settings.context},
                             "total_slots": settings.parallel, "model_alias": settings.served_name})

        def _models(self) -> None:
            self._authorized()
            now = int(time.time())
            if engine == "speaches":
                data = [{"id": name, "object": "model", "created": now, "owned_by": name.split("/")[0],
                         "task": "automatic-speech-recognition" if "whisper" in name.lower() else "text-to-speech",
                         **({"voices": VOICES} if "kokoro" in name.lower() else {})}
                        for name in sorted(downloaded)]
                self._send(200, {"object": "list", "data": data})
                return
            if engine == "infinity":
                self._send(200, {"object": "list", "data": infinity_models(now)})
                return
            model = {"id": settings.served_name, "object": "model", "created": now, "owned_by": engine}
            if engine == "vllm":
                model.update(root=settings.served_name, parent=None, max_model_len=settings.context)
            self._send(200, {"object": "list", "data": [model]})

        # -- The LLMs

        def _model_of(self, body: dict) -> str:
            asked = str(body.get("model") or settings.served_name)
            if engine == "vllm" and asked != settings.served_name:
                raise error(404, f"The model `{asked}` does not exist.", "NotFoundError")
            return asked

        def _runner(self, needed: str) -> None:
            if engine == "vllm" and settings.runner != needed:
                raise error(400, f"The model does not support this API (it runs with --runner {settings.runner})")

        def _chat(self) -> None:
            self._authorized()
            body = self._json()
            model = self._model_of(body)
            self._runner("generate")
            if engine == "vllm" and body.get("priority") and not settings.priorities:
                raise error(400, "Priority scheduling is not enabled.")
            messages = body.get("messages")
            if not isinstance(messages, list) or not messages:
                if engine == "llamacpp":
                    raise error(500, "'messages' is required")
                raise error(400, "Field required: messages")
            answer = chat.answer(body)
            prompt = sum(chat.tokens(chat.text_of(m.get("content"))) + 4 for m in messages if isinstance(m, dict))
            thinking, pieces, reason = chat.written(answer, body, settings.reasoning)
            priority = int(body.get("priority") or 0) if engine == "vllm" else 0
            load.enter(priority)
            written = 0
            try:
                if body.get("stream"):
                    written = self._stream(body, model, answer, pieces, reason, prompt, thinking)
                else:
                    time.sleep(settings.token_seconds * (len(thinking) + len(pieces)))
                    written = len(thinking) + len(pieces)
                    self._send(200, chat.completion(model, answer, pieces, reason, prompt, settings.engine, thinking))
            finally:
                load.leave(reason, prompt, written)

        def _completion(self) -> None:
            """/v1/completions, the old format: a prompt instead of messages, answered as the chat answers it."""
            self._authorized()
            body = self._json()
            model = self._model_of(body)
            self._runner("generate")
            if engine == "vllm" and body.get("priority") and not settings.priorities:
                raise error(400, "Priority scheduling is not enabled.")
            if "prompt" not in body:
                if engine == "llamacpp":
                    raise error(400, "\"prompt\" must be provided")
                raise error(400, "Field required: prompt")
            asked = chat.as_chat(body)
            pieces, reason = chat.answer(asked).pieces(asked)
            prompt = chat.tokens(chat.prompt_text(body.get("prompt")))
            priority = int(body.get("priority") or 0) if engine == "vllm" else 0
            load.enter(priority)
            written = 0
            try:
                if body.get("stream"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True
                    usage = bool((body.get("stream_options") or {}).get("include_usage"))
                    for chunk in chat.text_chunks(model, pieces, reason, prompt, usage, settings.engine):
                        if chunk["choices"] and chunk["choices"][0]["text"]:
                            time.sleep(settings.token_seconds)
                            written += 1
                        self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode())
                        self.wfile.flush()
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                else:
                    time.sleep(settings.token_seconds * len(pieces))
                    written = len(pieces)
                    self._send(200, chat.text_completion(model, pieces, reason, prompt, settings.engine))
            finally:
                load.leave(reason, prompt, written)

        def _stream(self, body, model, answer, pieces, reason, prompt, thinking=()) -> int:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            usage = bool((body.get("stream_options") or {}).get("include_usage"))
            written = 0
            for chunk in chat.chunks(model, answer, pieces, reason, prompt, usage, thinking, settings.engine):
                delta = chunk["choices"][0]["delta"] if chunk.get("choices") else {}
                if delta.get("content") or delta.get(chat.reasoning_field(settings.engine)):
                    time.sleep(settings.token_seconds)
                    written += 1
                self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            return written

        def _embeddings(self) -> None:
            self._authorized()
            body = self._json()
            model = self._model_of(body)
            self._runner("pooling")
            if engine == "infinity":
                infinity_does(model, "embed")
            given = body.get("input")
            if given is None or given == [] or given == "":
                raise error(400, "Field required: input")
            texts = given if isinstance(given, list) and not all(isinstance(t, int) for t in given) else [given]
            encoding = body.get("encoding_format") or "float"
            count = sum(vectors.tokens(t) for t in texts)
            self._send(200, {
                "id": f"embd-{uuid.uuid4().hex}", "object": "list", "created": int(time.time()), "model": model,
                "data": [{"index": i, "object": "embedding",
                          "embedding": vectors.encoded(vectors.vector(t, settings.dimensions), encoding)}
                         for i, t in enumerate(texts)],
                "usage": {"prompt_tokens": count, "total_tokens": count,
                          **({} if engine == "infinity" else {"completion_tokens": 0})}})

        def _rerank(self) -> None:
            self._authorized()
            body = self._json()
            model = self._model_of(body)
            self._runner("pooling")
            results, count = reranked(engine, body, settings.dimensions)
            self._send(200, {"id": f"rerank-{uuid.uuid4().hex}", "model": model, "object": "list",
                             "usage": {"prompt_tokens": count, "total_tokens": count}, "results": results})

        # -- The speech

        def _download(self) -> None:
            self._authorized()
            name = self.path.split("?")[0][len("/v1/models/"):]
            if not any(k in name.lower() for k in ("whisper", "kokoro")):
                raise error(404, f"Model '{name}' not found")
            already = name in downloaded
            downloaded.add(name)
            self._send(200 if already else 201, f"Model '{name}' {'already ' if already else ''}downloaded",
                       "text/plain; charset=utf-8")

        def _form(self) -> tuple[dict, dict]:
            kind = self.headers.get("Content-Type", "")
            if not kind.startswith("multipart/form-data"):
                raise error(422, [{"type": "missing", "loc": ["body", "file"], "msg": "Field required"}])
            message = BytesParser(policy=HTTP).parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + self._body())
            fields, files = {}, {}
            for part in message.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if part.get_filename() is not None:
                    files[name] = part.get_payload(decode=True) or b""
                else:
                    fields[name] = (part.get_payload(decode=True) or b"").decode()
            return fields, files

        def _transcription(self) -> None:
            self._authorized()
            fields, files = self._form()
            if "file" not in files or not fields.get("model"):
                missing = [f for f in ("file", "model") if (f not in files if f == "file" else not fields.get(f))]
                raise error(422, [{"type": "missing", "loc": ["body", f], "msg": "Field required"} for f in missing])
            if fields["model"] not in downloaded:
                raise error(404, f"Model '{fields['model']}' is not installed locally.")
            try:
                text, seconds, timed = audio.transcribe(files["file"])
            except audio.NotAudio:
                raise error(415, "Unsupported media type: the file is not an audio that can be decoded") from None
            seconds = round(seconds, 3)
            kind = fields.get("response_format") or "json"
            segments = chat.segments(timed)
            language = fields.get("language") or "es"
            if kind == "json":
                self._send(200, {"text": text})
            elif kind == "verbose_json":
                self._send(200, {"task": "transcribe", "language": language, "duration": seconds, "text": text,
                                 "segments": segments, "words": None})
            elif kind == "text":
                self._send(200, text, "text/plain; charset=utf-8")
            elif kind in ("srt", "vtt"):
                self._send(200, chat.subtitles(segments, kind), "text/plain; charset=utf-8")
            else:
                raise error(422, [{"type": "enum", "loc": ["body", "response_format"], "msg": "Input should be "
                                   "'json', 'text', 'srt', 'vtt' or 'verbose_json'"}])

        def _speech(self) -> None:
            self._authorized()
            body = self._json()
            model, text, voice = body.get("model"), body.get("input"), body.get("voice")
            if not isinstance(text, str) or not text or not isinstance(model, str):
                raise error(422, [{"type": "missing", "loc": ["body", "input"], "msg": "Field required"}])
            if model not in downloaded or "kokoro" not in model.lower():
                raise error(404, f"Model '{model}' is not installed locally.")
            if voice not in {v["id"] for v in VOICES}:
                raise error(422, f"Voice '{voice}' is not supported by the model '{model}'.")
            kind = body.get("response_format") or "mp3"
            if kind not in audio.FORMATS:
                raise error(422, [{"type": "enum", "loc": ["body", "response_format"], "msg": "Input should be "
                                   f"one of {', '.join(audio.FORMATS)}"}])
            rate = body.get("sample_rate")
            if rate is not None and not (type(rate) is int and 8000 <= rate <= 48000):
                raise error(422, [{"type": "int_range", "loc": ["body", "sample_rate"], "msg": "Input should be "
                                   "between 8000 and 48000"}])
            self._send(200, audio.speak(text, kind, rate), audio.FORMATS[kind])

    server = Server(address, Handler)
    server.daemon_threads = True
    return server


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        import sys

        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):  # a client that went away: nothing
            super().handle_error(request, client_address)
