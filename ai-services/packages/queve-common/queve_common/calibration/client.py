"""A request to an engine with the API of OpenAI, in a stream, with its times: when its first token came, how fast it wrote
and what failed. Prompts of a length in tokens, each different, so that the cache of prefixes does not help."""

from __future__ import annotations

import http.client
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from ..texts import Texts

t = Texts(Path(__file__).resolve().parents[1])

# The longest that a read waits for something: a prompt being read, a request in the queue of the engine.
READ_SECONDS = 120
WORDS = ("la evaluación de cada asignatura se rige por su guía docente que publica el departamento antes del inicio del curso "
         "e incluye las pruebas su peso en la nota final las fechas de entrega y los criterios de corrección aprobados").split()


class Halted(Exception):
    """The calibration is over: it was asked to stop, its time ended or something was wrong (reason)."""


class Halt:
    """When to stop: an event from outside, the time that it has, or what a watcher sees (abort)."""

    def __init__(self, stop: threading.Event | None = None, seconds: float | None = None):
        self.stop = stop or threading.Event()
        self.deadline = time.monotonic() + seconds if seconds else None
        self.reason = ""

    def abort(self, reason: str) -> None:
        self.reason = self.reason or reason

    @property
    def interrupted(self) -> bool:
        return self.stop.is_set()

    def over(self) -> bool:
        return bool(self.reason) or self.stop.is_set() or self.left() <= 0

    def left(self) -> float:
        return float("inf") if self.deadline is None else self.deadline - time.monotonic()

    def check(self) -> None:
        if self.over():
            raise Halted(self.reason or (t("interrupted") if self.stop.is_set() else t("it did not end in time")))


@dataclass(frozen=True)
class Endpoint:
    url: str                        # http://127.0.0.1:<port>, or with a path before /v1 (a load behind a tunnel)
    model: str                      # its served name
    key: str = field(default="", repr=False)

    def _connection(self, timeout: float) -> http.client.HTTPConnection:
        parts = urlsplit(self.url)
        return http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)

    def _path(self, path: str) -> str:
        return urlsplit(self.url).path.rstrip("/") + path

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json", **({"Authorization": f"Bearer {self.key}"} if self.key else {})}

    def get(self, path: str, timeout: float = 10) -> tuple[int, bytes]:
        conn = self._connection(timeout)
        try:
            conn.request("GET", self._path(path), headers=self._headers())
            answer = conn.getresponse()
            return answer.status, answer.read()
        finally:
            conn.close()

    def post(self, path: str, body: dict, timeout: float = READ_SECONDS) -> dict:
        """The JSON of an answer that is not a stream; an OSError or a ValueError if there is none."""
        conn = self._connection(timeout)
        try:
            conn.request("POST", self._path(path), json.dumps(body), self._headers())
            answer = conn.getresponse()
            data = answer.read()
            if answer.status != 200:
                raise ValueError(f"responde {answer.status}: {data[:200].decode('utf-8', 'replace')}")
            return json.loads(data)
        except http.client.HTTPException as e:
            raise OSError(type(e).__name__) from None
        finally:
            conn.close()


@dataclass
class Reply:
    """A request that ended: its times, its tokens or its error."""
    started: float                  # Unix time
    first_token_s: float | None = None
    seconds: float = 0
    prompt_tokens: int = 0
    tokens: int = 0
    error: str = ""
    gaps: list[float] = field(default_factory=list, repr=False)     # the seconds between each two of its pieces

    @property
    def tok_s(self) -> float | None:
        if self.error or self.first_token_s is None or self.tokens < 2 or self.seconds <= self.first_token_s:
            return None
        return (self.tokens - 1) / (self.seconds - self.first_token_s)


def ask(endpoint: Endpoint, prompt: str, tokens: int, halt: Halt) -> Reply:
    """A chat completion in a stream that writes exactly `tokens` tokens. It never raises: its error says what failed."""
    reply = Reply(time.time())
    began = time.monotonic()
    body = {"model": endpoint.model, "messages": [{"role": "user", "content": prompt}], "max_tokens": tokens,
            "temperature": 0, "ignore_eos": True, "stream": True, "stream_options": {"include_usage": True}}
    conn = endpoint._connection(min(READ_SECONDS, max(halt.left(), 1)))
    chunks, ended, last = 0, False, None
    try:
        conn.request("POST", endpoint._path("/v1/chat/completions"), json.dumps(body), endpoint._headers())
        answer = conn.getresponse()
        if answer.status != 200:
            reply.error = f"responde {answer.status}"
            return reply
        while line := answer.readline():
            if halt.over():
                reply.error = t("interrupted")
                return reply
            text = line.decode("utf-8", "replace").strip()
            if not text.startswith("data:"):
                continue
            data = text[5:].strip()
            if data == "[DONE]":
                ended = True
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                reply.error = t("error of the engine: {0}", str(chunk['error'])[:150])
                return reply
            usage = chunk.get("usage") or {}
            reply.tokens = usage.get("completion_tokens") or reply.tokens
            reply.prompt_tokens = usage.get("prompt_tokens") or reply.prompt_tokens
            delta = (chunk.get("choices") or [{}])[0].get("delta") or {}
            if delta.get("content") or delta.get("reasoning") or delta.get("reasoning_content"):
                previous, last = last, time.monotonic()
                chunks += 1
                if previous is not None:
                    reply.gaps.append(last - previous)
                if reply.first_token_s is None:
                    reply.first_token_s = last - began
    except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError) as e:
        reply.error = f"{type(e).__name__}: {e}"[:200]
        return reply
    finally:
        conn.close()
        reply.seconds = (last or time.monotonic()) - began
    reply.tokens = reply.tokens or chunks
    if not ended:
        reply.error = t("the answer was cut")
    elif reply.first_token_s is None:
        reply.error = t("without a single token")
    return reply


class Prompts:
    """Prompts of about so many tokens, each different from its first words on."""

    def __init__(self, tokens_per_word: float = 1.6):
        self.tokens_per_word = tokens_per_word

    @classmethod
    def measured(cls, endpoint: Endpoint, halt: Halt) -> "Prompts":
        """With the tokens that the model counts in a text of a known length."""
        found = cls()
        words = 300
        body = {"model": endpoint.model, "max_tokens": 1, "temperature": 0,
                "messages": [{"role": "user", "content": found._text(words)}]}
        counted = (endpoint.post("/v1/chat/completions", body, min(READ_SECONDS, max(halt.left(), 1))).get("usage") or {}) \
            .get("prompt_tokens")
        if isinstance(counted, int) and counted > 0:
            found.tokens_per_word = max(counted / words, 0.1)
        return found

    @staticmethod
    def _text(words: int) -> str:
        return " ".join([uuid.uuid4().hex, *(WORDS[(i * 7) % len(WORDS)] for i in range(words))])

    def of(self, tokens: int) -> str:
        return self._text(max(int(tokens / self.tokens_per_word), 1))
