"""The format of the files of a batch, which is the one of OpenAI."""

import json
from dataclasses import dataclass
from typing import Any

from nano_batches import media

ENDPOINTS = (
    "/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/v1/decisions",
    "/v1/rerank",  # OpenAI does not have it, here nor outside a batch
    *media.ENDPOINTS,
)  # fmt: skip
# The types of model of each one. The gateway has the same ones: see litellm/catalogue.py.
TYPES = {
    "/v1/chat/completions": {"chat"},
    "/v1/completions": {"chat"},
    "/v1/embeddings": {"embedding"},
    "/v1/decisions": {"classification"},
    "/v1/rerank": {"rerank"},
    media.IMAGES: {"image"},
    media.EDITS: {"image"},
    media.SPEECH: {"speech", "music"},
    media.TRANSCRIPTIONS: {"transcription"},
    media.VIDEOS: {"video"},
}
MAX_ERRORS = 20


@dataclass(frozen=True)
class Request:
    line: int
    custom_id: str
    model: str
    body: str


class InvalidLineError(ValueError):
    pass


def parse_line(number: int, text: str, endpoint: str) -> Request:
    try:
        entry = json.loads(text)
    except ValueError:
        message = "This line is not valid JSON."
        raise InvalidLineError(message) from None
    body = entry.get("body") if isinstance(entry, dict) else None
    if not isinstance(body, dict):
        message = "This line needs an object with `custom_id`, `method`, `url` and `body`."
        raise InvalidLineError(message)
    custom_id, model = entry.get("custom_id"), body.get("model")
    checks = (
        (isinstance(custom_id, str) and custom_id, "`custom_id` must be a text."),
        (entry.get("method") == "POST", "`method` must be POST."),
        (entry.get("url") == endpoint, f"`url` must be {endpoint}, as in the batch."),
        (isinstance(model, str) and model, "`body.model` must be the name of a model."),
        (not body.get("stream"), "`stream` is not possible in a batch."),
        # PostgreSQL does not store this character.
        ("\0" not in f"{custom_id}{model}", "There is a character that is not valid."),
    )
    for passed, message in checks:
        if not passed:
            raise InvalidLineError(message)
    return Request(number, str(custom_id), str(model), json.dumps(body))


def error(code: str, message: str, line: int | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, "param": None, "line": line}


def parse(
    content: bytes, endpoint: str, max_requests: int
) -> tuple[list[Request], list[dict[str, Any]]]:
    """The requests of the file, or its errors. An error never quotes the content."""
    try:
        lines = content.decode("utf-8-sig").split("\n")
    except UnicodeDecodeError:
        return [], [error("invalid_file", "The file is not UTF-8 text.")]
    requests: list[Request] = []
    errors: list[dict[str, Any]] = []
    seen: set[str] = set()
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            request = parse_line(number, line, endpoint)
        except InvalidLineError as problem:
            errors.append(error("invalid_json_line", str(problem), number))
        else:
            if request.custom_id in seen:
                errors.append(error("duplicate_custom_id", "`custom_id` is repeated.", number))
            elif requests and request.model != requests[0].model:
                message = "All the requests of a batch must use the same model."
                errors.append(error("mismatched_model", message, number))
            seen.add(request.custom_id)
            requests.append(request)
        if len(requests) > max_requests:
            message = f"A batch can have up to {max_requests} requests."
            return [], [error("too_many_requests", message)]
        if len(errors) >= MAX_ERRORS:
            break
    if not requests and not errors:
        errors.append(error("empty_file", "The file has no requests."))
    return ([], errors) if errors else (requests, [])
