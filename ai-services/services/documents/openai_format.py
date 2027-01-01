"""The answers in the format of OpenAI of the experts served as models (served.py): an error, a completion and its
stream, as /api/openai/v1 gives them."""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import Callable, Iterator

from django.http import JsonResponse, StreamingHttpResponse


def error(status: int, message: str, code: str, type_: str = "invalid_request_error") -> JsonResponse:
    """An error with the shape of OpenAI's, which the gateway passes to the client."""
    return JsonResponse({"error": {"message": message, "type": type_, "param": None, "code": code}}, status=status,
                        json_dumps_params={"ensure_ascii": False})


def completion_id() -> str:
    return "chatcmpl-" + secrets.token_hex(12)


def usage_of(input_tokens: int, output_tokens: int) -> dict:
    return {"prompt_tokens": input_tokens, "completion_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens}


def completion(model: str, content: str, usage: dict | None = None, **extra) -> JsonResponse:
    """A whole answer: chat.completion. `extra`: fields of queve (those that do not know them ignore them)."""
    body = {"id": completion_id(), "object": "chat.completion", "created": int(time.time()), "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": usage or usage_of(0, 0), **extra}
    return JsonResponse(body, json_dumps_params={"ensure_ascii": False})


def stream(model: str, parts: Iterator[str], end: Callable[[], dict], include_usage: bool) -> StreamingHttpResponse:
    """An answer by parts: chat.completion.chunk by SSE. `parts` gives the text; `end`, once it has run, what
    the last chunk carries: "usage" and the fields of queve."""
    ident, created = completion_id(), int(time.time())

    def chunk(choices: list, **extra) -> str:
        return "data: " + json.dumps({"id": ident, "object": "chat.completion.chunk", "created": created,
                                      "model": model, "choices": choices, **extra}, ensure_ascii=False) + "\n\n"

    def events():
        yield chunk([{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}])
        for text in parts:
            if text:
                yield chunk([{"index": 0, "delta": {"content": text}, "finish_reason": None}])
        last = end()
        usage = last.pop("usage", None)
        # The fields of queve also in provider_specific_fields, where the clients found them when the answer went
        # through LiteLLM (1.106.7, streaming_handler), which dropped the fields it did not know.
        yield chunk([{"index": 0, "delta": {}, "finish_reason": "stop"}], **last,
                    **({"provider_specific_fields": last} if last else {}))
        if include_usage:
            yield chunk([], usage=usage or usage_of(0, 0))
        yield "data: [DONE]\n\n"

    response = StreamingHttpResponse(events(), content_type="text/event-stream; charset=utf-8")
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"
    return response
