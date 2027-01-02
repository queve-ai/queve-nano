"""The calls to the models and to the services, one or many (docs/design/custom-services.md, 2; docs/backlog/
deferred-in-core.md, 6.1): the lines of a batch of the Batch API of the core (batch.run to a model, batch.service to a
service; portal/jobs/calls/batches), and the deferred calls (call.model, call.service; portal/jobs/calls/deferred.py and
deferred_service.py)."""

from __future__ import annotations

import base64
import json
import secrets
import time
from pathlib import Path

import httpx
from queve_common import figures, images, peek, priority
from queve_common.marking import label
from queve_common.spool import OnDisk, edited

from ..base import Context, Permanent, handler


# A batch (portal/jobs/calls/batches): each line of the part goes to the model server (or to the service), one after the
# other, with low priority on vLLM. A line the server rejects (4xx), or whose answer is larger than the limit of the
# part, is an error of that line; server or network errors are retried, and if they persist the part fails and the
# queue retries it. Any route of the models: JSON, a form with the audio after the line (a transcription), and an
# answer that is not JSON (the audio of a speech, in base64 in the body of its line, as OpenAI gives the images).
#
# The limit of an answer is that of a file, 2 GB, as at once (docs/design/custom-services.md, 2.13): the files of a request are read
# while they are sent, and an answer is written on disk as it comes, in the folder of the part, and read whole only up to SMALL;
# of a larger one, its first level (queve_common.peek), and it goes to the output by blocks. Whole, too, what is marked as
# generated with AI here (an image, an audio), which the signature needs so.

LINE_RETRIES = 2
SMALL = 10 * 1024 * 1024
# What is marked as generated with AI, an image, an audio or a clip, is read whole (C2PA needs it so): never more than this,
# though a file of queve may be larger; its images are in base64, which takes up to twice as much.
SIGNED_MAX = 200 * 1024 * 1024
# Without a limit in the part (the portal always says it).
RESPONSE_MAX = 2048 * 1024 * 1024
RESPONSE_TOO_LARGE = "response_too_large"
# The format of the audio of a speech, by its type.
AUDIO_FORMATS = {"audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav", "audio/x-wav": "wav",
                 "audio/ogg": "opus", "audio/opus": "opus", "audio/flac": "flac", "audio/aac": "aac",
                 "audio/pcm": "pcm", "audio/L16": "pcm"}


class TooLarge(Exception):
    """An answer of a line larger than the limit of its part: the error of that line."""


def _lines(path):
    """The lines of the input of a part, with their files: (n, line, files), each file read while it is sent. A JSONL, or each
    line followed by the bytes of its files (portal/jobs/calls/batches, _part_input)."""
    with path.open("rb") as src, OnDisk(path) as source:
        n = 0
        while raw := src.readline():
            n += 1
            if not raw.strip():
                continue
            line = json.loads(raw)
            files, at = _files(source, line.get("files"), src.tell())
            src.seek(at)
            yield n, line, files


def _files(source: OnDisk, said: list | None, at: int) -> tuple[list, int]:
    """The files that follow a line, as httpx sends them, and where they end."""
    found = []
    for f in said or []:
        found.append((f["field"], (f["name"], source.section(at, at + int(f["size"])), f["content_type"])))
        at += int(f["size"])
    return found, at


def _added(ctx: Context, route: str) -> dict:
    """What the service adds to the body (ctx.extra_body): only to a request to an LLM. The priority that whoever asked put in
    it is taken out before (queve_common.priority): only queve says it."""
    return ctx.extra_body if route in ("chat/completions", "completions") else {}


def _post(client: httpx.Client, url: str, kwargs: dict, headers: dict, timeout: float, limit: int,
          answer: Path) -> tuple[int, httpx.Headers]:
    """A line, with its retries: its status and its headers, and its answer in `answer`. TooLarge past `limit`; a 5xx or a
    network error, after the retries, is raised for the queue to retry the part."""
    last: Exception | None = None
    for attempt in range(LINE_RETRIES + 1):
        try:
            with client.stream("POST", url, headers=headers, timeout=timeout, **kwargs) as r:
                if r.status_code >= 500:
                    r.read()
                    last = RuntimeError(f"the server answered {r.status_code}")
                else:
                    size = 0
                    with answer.open("wb") as dst:
                        for chunk in r.iter_bytes():
                            size += len(chunk)
                            if size > limit:
                                raise TooLarge(f"the answer is larger than {max(limit // (1024 * 1024), 1)} MB")
                            dst.write(chunk)
                    return r.status_code, r.headers
        except httpx.TransportError as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise last  # retryable: the part goes back to the queue


def _first_level(answer: Path) -> tuple[dict, tuple[int, int] | None]:
    """What the JSON of an answer says at its first level (queve_common.peek), and where its model is; {} if it is not one."""
    with OnDisk(answer) as source:
        found = peek.summary(source)
    return found.data, found.model


def _generates(route: str, content_type: str) -> bool:
    """Whether an answer brings what is marked as generated with AI: only then is it read whole for it (_marked)."""
    kind = content_type.split(";")[0].strip().lower()
    return route == "images/generations" or kind.startswith(("audio/", "image/", "video/"))


def _answer_body(route: str, content_type: str, data: bytes):
    """The body of the answer of a line, as JSON: its JSON; the audio of a speech in base64 with its format; a text,
    as {"text"}; anything else, in base64 with its type."""
    kind = content_type.split(";")[0].strip().lower()
    if kind.endswith("json") or (not kind and data[:1] in (b"{", b"[")):
        try:
            return json.loads(data or b"null")
        except ValueError:
            return {"error": {"message": data.decode(errors="replace")[:500]}}
    if route == "audio/speech" or kind.startswith("audio/"):
        return {"audio": {"data": base64.b64encode(data).decode(), "format": AUDIO_FORMATS.get(kind, kind[6:] or "mp3")}}
    if kind.startswith("text/"):
        return {"text": data.decode(errors="replace")}
    return {"data": base64.b64encode(data).decode(), "content_type": kind}


def _says_model(ctx: Context, body):
    """The answer of a model with its exact name in `model`, as the door gives it at once (docs/design/model-names.md,
    6): the one that the portal gives with the part (`exact`); the engine says the name that
    it serves. As it came, if the answer does not say a model."""
    exact = ctx.part.get("exact")
    if exact and isinstance(body, dict) and isinstance(body.get("model"), str):
        body["model"] = exact
    return body


def _record(ctx: Context, n: int, line: dict, status: int | None, body, usage: dict, error: dict | None = None) -> dict:
    """A line of the output of a part: its answer, or its error (a 4xx, or one of its own: TooLarge)."""
    record = {"id": f"batch_req_{ctx.part['id']}_{n}", "custom_id": line["custom_id"]}
    if status is None:
        usage["failed"] += 1
        return {**record, "response": None, "error": error}
    response = {"status_code": status, "request_id": f"req_{ctx.part['id']}_{n}", "body": body}
    if status < 400:
        usage["completed"] += 1
        return {**record, "response": response, "error": None}
    usage["failed"] += 1
    message = (body.get("error") or {}).get("message") if isinstance(body, dict) and isinstance(
        body.get("error"), dict) else None
    return {**record, "response": response, "error": {"code": "request_failed",
                                                       "message": message or f"HTTP {status}"}}


def _write(ctx: Context, dst, n: int, line: dict, route: str, status: int, content_type: str, answer: Path, usage: dict) -> None:
    """The line of the output of an answer: whole if it is small; if not, by blocks, in its place in the record."""
    if answer.stat().st_size <= SMALL:
        body = _answer_body(route, content_type, answer.read_bytes())
        if status < 400:
            _says_model(ctx, body)
        dst.write(json.dumps(_record(ctx, n, line, status, body, usage), ensure_ascii=False).encode() + b"\n")
        return
    kind, here = content_type.split(";")[0].strip().lower(), secrets.token_hex(16)
    data, model = _first_level(answer) if kind.endswith("json") else ({}, None)
    if kind.endswith("json"):
        if not data:            # cut, or not an object: what the model says cannot be in a line
            body = _answer_body(route, content_type, answer.open("rb").read(500))
        else:
            body = here
    elif route == "audio/speech" or kind.startswith("audio/"):
        body = {"audio": {"data": here, "format": AUDIO_FORMATS.get(kind, kind[6:] or "mp3")}}
    elif kind.startswith("text/"):
        body = {"text": here}
    else:
        body = {"data": here, "content_type": kind}
    record = json.dumps(_record(ctx, n, line, status, body, usage), ensure_ascii=False).encode()
    before, found, after = record.partition(f'"{here}"'.encode())
    dst.write(before)
    if found and body is here:
        exact = ctx.part.get("exact")
        with OnDisk(answer) as source:
            changes = [(*model, json.dumps(exact).encode())] if exact and model and status < 400 else []
            for block in edited(source, changes).blocks():
                # A JSON of several lines, in one: a line end is only between its pieces, never inside a text.
                dst.write(block.replace(b"\n", b" ").replace(b"\r", b" "))
    elif found:
        dst.write(b'"')
        if kind.startswith("text/"):
            with answer.open(encoding="utf-8", errors="replace", newline="") as text:
                while block := text.read(256 * 1024):
                    dst.write(json.dumps(block, ensure_ascii=False)[1:-1].encode())
        else:
            with answer.open("rb") as src:
                while block := src.read(3 * 256 * 1024):        # a multiple of 3: without padding in the middle
                    dst.write(base64.b64encode(block))
        dst.write(b'"')
    dst.write(after + b"\n")


def _prepared(ctx: Context, route: str, asked: dict) -> tuple[dict, bool, dict | None]:
    """The request for the engine: a speech with its figures as the engine has to read them (queve_common.figures) and an image
    within its limits (queve_common.images; not for a model of others, which has its own), since the engine of a node has no
    marking proxy to do it; and the visible label (_labelled). What is measured is what was asked for."""
    if route == label.SPEECH and isinstance(asked, dict):
        asked = figures.speech(asked)
    elif route == label.IMAGES and isinstance(asked, dict) and ctx.slot.get("server") != "registered":
        try:
            asked = images.prepared(asked)
        except label.NotValid as e:
            return asked, False, label.refusal(e)
    return _labelled(ctx, route, asked)


def _labelled(ctx: Context, route: str, asked: dict) -> tuple[dict, bool, dict | None]:
    """The visible label that a request asks for (queve_common.marking.label; docs/design/content-marking.md, 2.6): the
    request for the engine, whether its images have to come with the label, and the body of its 400 if it asks badly.

    The notice of a speech goes in its text here, whoever answers. The label of an image is put by the marking proxy, which
    says so in its answer (_label); the engine of a node without the key and a model of others have none and do not know the
    field."""
    if not isinstance(asked, dict) or label.FIELD not in asked or route not in (label.IMAGES, label.SPEECH):
        return asked, False, None
    sent = dict(asked)
    try:
        wanted = label.taken(route, sent)
    except label.NotValid as e:
        return asked, False, label.refusal(e)
    if wanted and route == label.SPEECH:
        return label.speech(sent), False, None
    if wanted and not ctx.unsigned and not ctx.slot.get("server") == "registered":
        sent[label.FIELD] = True
    return sent, wanted, None


def _label(answer: Path, headers: httpx.Headers) -> None:
    """The label in the images of an answer on disk, before their marks, unless the marking proxy says that it put it."""
    if "label" in [said.strip() for said in headers.get("X-Content-Marking", "").split(",")]:
        return
    if answer.stat().st_size > 2 * SIGNED_MAX:
        raise Permanent(f"{RESPONSE_TOO_LARGE}: what the model generated is larger than what is labelled")
    try:
        answer.write_bytes(label.images(answer.read_bytes()))
    except ValueError as e:
        raise Permanent(f"the visible label could not be put: {e}") from e


def _marked(ctx: Context, route: str, content_type: str, data: bytes, asked: dict) -> bytes:
    """What a model generated, marked as generated with AI (docs/design/content-marking.md, 2.4): what the services VM
    asks comes marked already by the marking proxy of its GPU service (and stays as it is); what a node asks its own
    engine (a classroom) does not. For a node without the key, queve signs it when the part is handed in (ctx.unsigned; content.mark): as it is.
    Without the key and without that, MarkingUnavailable, which the queue retries: it never leaves unmarked. A text or a
    chat, as it is, without the package of C2PA."""
    if ctx.unsigned:
        return data
    from queve_common import marking

    try:
        rate = asked.get("sample_rate")             # that of a PCM, which does not say it
        # Without «@own», its route to the replicas of queve alone (docs/design/custom-services.md, 1.5): not a name of a model.
        origin = marking.Origin((asked["model"] or "").removesuffix("@own") or "IA")
        return marking.mark_answer(route, content_type, data, origin,
                                   rate if type(rate) is int else marking.watermark.RATE)
    except marking.MarkingUnavailable:
        raise
    except Exception as e:                    # noqa: BLE001
        raise Permanent(f"what the model generated could not be marked as generated with AI: {e}") from e


@handler("batch.run", generates=True)
def batch_run(ctx: Context):
    out, answer = ctx.output(), ctx.work / "answer"
    usage: dict = {"input_tokens": 0, "output_tokens": 0, "completed": 0, "failed": 0}
    timeout = float(ctx.params.get("timeout") or 1800)
    limit = int(ctx.params.get("max_response_bytes") or RESPONSE_MAX)
    with out.open("wb") as dst:
        for n, line, files in _lines(ctx.input):
            route = line["url"][len("/v1/"):] if line["url"].startswith("/v1/") else line["url"].lstrip("/")
            asked = dict(line["body"])
            asked["model"] = ctx.model(ctx.slot.get("model") or asked.get("model"))
            asked, to_label, refused = _prepared(ctx, route, asked)
            if refused is not None:
                dst.write(json.dumps(_record(ctx, n, line, 400, refused, usage), ensure_ascii=False).encode() + b"\n")
                continue
            priority.drop(asked)
            if files:
                kwargs = {"data": {k: _form_value(v) for k, v in asked.items()}, "files": files}
            else:
                if ctx.slot.get("server") == "vllm":
                    asked["priority"] = ctx.vllm_priority
                kwargs = {"json": {**asked, **_added(ctx, route)}}
            try:
                status, reply = _post(ctx.models, f"{ctx.model_url}/{route}", kwargs, ctx.queue_headers, timeout, limit,
                                      answer)
            except TooLarge as e:
                _write_error(ctx, dst, n, line, usage, e)
                continue
            content_type = reply.get("content-type", "")
            if status < 400:
                if to_label:
                    _label(answer, reply)
                # What the answer consumed, as the door measures the same call at once: of what was asked for.
                consumed = measured(route, line["body"], line.get("estimated") or {}, _said(route, answer))
                for concept, value in consumed.items():
                    usage[concept] = usage.get(concept, 0) + value
                _mark(ctx, route, content_type, answer, asked)
            _write(ctx, dst, n, line, route, status, content_type, answer, usage)
    answer.unlink(missing_ok=True)
    return out, usage


def _write_error(ctx: Context, dst, n: int, line: dict, usage: dict, error: TooLarge) -> None:
    dst.write(json.dumps(_record(ctx, n, line, None, None, usage, {"code": RESPONSE_TOO_LARGE, "message": str(error)}),
                         ensure_ascii=False).encode() + b"\n")


def _said(route: str, answer: Path) -> dict:
    """What is measured of an answer; of the audio of a speech, nothing: its characters are those asked for."""
    return {} if route == "audio/speech" else _first_level(answer)[0]


def _mark(ctx: Context, route: str, content_type: str, answer: Path, asked: dict) -> None:
    """The answer on disk, marked (_marked) if it brings what is generated."""
    if ctx.unsigned or not _generates(route, content_type):
        return
    if answer.stat().st_size > 2 * SIGNED_MAX:
        raise Permanent(f"{RESPONSE_TOO_LARGE}: what the model generated is larger than what is signed ({SIGNED_MAX >> 20} MB)")
    data = answer.read_bytes()
    found = _marked(ctx, route, content_type, data, asked)
    if found is not data:
        answer.write_bytes(found)


def _service_client(timeout: float) -> httpx.Client:
    """The client of the requests to a service: its own (never that of the model servers, with their key), closed to
    cut a line when the job is cancelled."""
    return httpx.Client(timeout=httpx.Timeout(timeout, connect=10))


@handler("batch.service")
def batch_service(ctx: Context):
    """The lines of a batch to a route of a service (portal/jobs/calls/deferred_service.py): each one as a deferred call to
    it, to where it answers, with the token of the execution and the headers of the part, and Idempotency-Key
    <job>:<custom_id> (what the service has done is not done again if the part is repeated)."""
    target = ctx.part.get("call") or {}
    if not target.get("url"):
        raise Permanent(f"{NOT_ALLOWED}: the person can no longer ask for the service")
    given = dict(target.get("headers") or {})
    job = given.get("Idempotency-Key", "")
    timeout = float(ctx.params.get("timeout") or 1800)
    limit = int(ctx.params.get("max_response_bytes") or RESPONSE_MAX)
    usage = {"completed": 0, "failed": 0}
    out, answer = ctx.output(), ctx.work / "answer"
    with out.open("wb") as dst:
        for n, line, _ in _lines(ctx.input):
            if ctx.cancelled():
                raise Permanent("cancelled: the job was cancelled while its service answered")
            headers = {**given, "Idempotency-Key": f"{job}:{line['custom_id']}"}
            client = _service_client(timeout)
            try:
                status, reply = _wait_with(
                    ctx, client, lambda: _post(client, target["url"], {"json": line.get("body")}, headers, timeout,  # noqa: B023 - over before the next line
                                               limit, answer))
            except TooLarge as e:
                _write_error(ctx, dst, n, line, usage, e)
                continue
            finally:
                client.close()
            _write(ctx, dst, n, line, "", status, reply.get("content-type", ""), answer, usage)
    answer.unlink(missing_ok=True)
    return out, usage


# The deferred call (portal/jobs/calls/deferred.py; docs/design/custom-services.md, 2.15): one request to a model, as it
# came, run as a line of a batch, with its whole answer kept as it went out (JSON, an audio, a form with a file in the
# request: a transcription). A 4xx is the answer (what the person would have had at once); a 5xx or no answer is
# retried here and then by the queue, and at the end the job fails with the last error.

def _read_request(source: OnDisk) -> tuple[dict, list, int]:
    """The request of the part: its first line (method, path, headers, and `json` or `form` with `files`), the files, which are
    the bytes that follow it, in order, read while they are sent; and where they start."""
    with open(source.file.name, "rb") as src:
        head = json.loads(src.readline())
        start = src.tell()
    return head, _files(source, head.get("files"), start)[0], start


def _form_value(value):
    """A field of a form as it goes in multipart: text, or a list of texts (timestamp_granularities[])."""
    if isinstance(value, list):
        return [_form_value(v) for v in value]
    if isinstance(value, bool):
        return "true" if value else "false"
    return value if isinstance(value, str) else json.dumps(value)


def _non_space(text) -> int:
    return sum(1 for c in text if not c.isspace()) if isinstance(text, str) else 0


def _number(value) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def measured(route: str, asked: dict, estimated: dict, data: dict) -> dict:
    """What an answer that went well consumed, by its route, as the door measures the same call at once
    (door/measure.py): the tokens of the usage; the seconds of a transcription (its duration, or else those that were
    estimated from its audio), or its tokens if it says them; the characters of a speech; the images. `data`, the first level
    of the answer (_first_level), where a list is how long it is."""
    if route == "audio/speech":
        return {"characters": _non_space(asked.get("input"))}
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    tokens = {"input_tokens": int(_number(usage.get("prompt_tokens"))),
              "output_tokens": int(_number(usage.get("completion_tokens")))}
    if route in ("chat/completions", "embeddings"):
        return tokens
    if route == "images/generations":
        n = asked.get("n")
        return {"images": n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else data.get("data") or 1}
    if route == "audio/transcriptions":
        if tokens["input_tokens"] or tokens["output_tokens"]:
            return tokens
        return {"seconds": _number(data.get("duration")) or _number(estimated.get("seconds"))}
    if route == "rerank":
        billed = (data.get("meta") or {}).get("billed_units") if isinstance(data.get("meta"), dict) else None
        return {"input_tokens": int(_number((billed or {}).get("total_tokens")))}
    return {}


def _send_call(ctx: Context, url: str, kwargs: dict, headers: dict, timeout: float, limit: int,
               out) -> tuple[int, httpx.Headers]:
    """The request, with the retries of a line; its answer written to `out` (its status and its headers). An answer
    larger than `limit` is Permanent (response_too_large); a 5xx or a network error, after the retries, is raised for
    the queue to retry the part."""
    last: Exception | None = None
    for attempt in range(LINE_RETRIES + 1):
        try:
            with ctx.models.stream("POST", url, headers=headers, timeout=timeout, **kwargs) as r:
                if r.status_code >= 500:
                    r.read()
                    last = RuntimeError(f"model server answered {r.status_code}")
                else:
                    size = 0
                    with out.open("wb") as dst:
                        for chunk in r.iter_bytes():
                            size += len(chunk)
                            if size > limit:
                                raise Permanent(f"{RESPONSE_TOO_LARGE}: the answer is larger than "
                                                f"{limit // (1024 * 1024)} MB")
                            dst.write(chunk)
                    return r.status_code, r.headers
        except httpx.TransportError as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise last  # retryable: the part goes back to the queue


@handler("call.model", generates=True)
def call_model(ctx: Context):
    with OnDisk(ctx.input) as source:
        return _call_model(ctx, source)


def _call_model(ctx: Context, source: OnDisk):
    head, files, _ = _read_request(source)
    path = head["path"]
    route = path[len("/v1/"):]
    asked = dict(head.get("json") if "json" in head else head.get("form") or {})
    asked["model"] = ctx.model(ctx.slot.get("model") or asked.get("model"))
    headers = dict(head.get("headers") or {})
    out = ctx.output()
    wanted = asked
    asked, to_label, refused = _prepared(ctx, route, asked)
    if refused is not None:
        out.write_bytes(json.dumps(refused, ensure_ascii=False).encode())
        return out, {"response": {"status": 400, "content_type": "application/json"}}
    priority.drop(asked)
    if "json" in head:
        if ctx.slot.get("server") == "vllm":
            asked["priority"] = ctx.vllm_priority
        kwargs = {"json": {**asked, **_added(ctx, route)}}
    else:
        kwargs = {"data": {k: _form_value(v) for k, v in asked.items()}, "files": files}
    url = f"{ctx.model_url}/{route}"
    params = ctx.params
    status, reply = _send_call(ctx, url, kwargs, {**headers, **ctx.queue_headers},
                               float(params.get("timeout") or 1800), int(params.get("max_response_bytes") or RESPONSE_MAX),
                               out)
    content_type = reply.get("content-type", "application/octet-stream")
    usage = {}
    if status < 400:
        if to_label:
            _label(out, reply)
        _mark(ctx, route, content_type, out, asked)
        data, model = ({}, None) if route == "audio/speech" else _first_level(out)
        usage = measured(route, wanted, params.get("estimated") or {}, data)
        if (exact := ctx.part.get("exact")) and model is not None and data.get("model") != exact:
            # The exact name of the model, as the door gives it at once (_says_model), the rest as it came.
            said = ctx.work / "answer"
            with OnDisk(out) as given, said.open("wb") as dst:
                for block in edited(given, [(*model, json.dumps(exact).encode())]).blocks():
                    dst.write(block)
            said.replace(out)
    return out, {**usage, "response": {"status": status, "content_type": content_type}}


# The deferred call to a route of a service (portal/jobs/calls/deferred_service.py; docs/design/custom-services.md, 2.15):
# the request as it came, to where the service answers (not by the proxy, whose timeouts are shorter), with the token of
# the execution and the headers that the portal gives with the part (`call`): Idempotency-Key and Queve-Deferred, the
# job. The answer, as it went out, whatever it is (also a stream of events, whole). A 4xx is the answer; a 5xx or no
# answer is retried by the queue. A cancelled job cuts the connection: its token no longer asks the models either.

NOT_ALLOWED = "no_longer_allowed"


def _body(head: dict, files: list, source: OnDisk, start: int) -> dict:
    """The body of the request of the part as httpx sends it: its JSON, its form with its files, or its bytes as they
    came (after the first line, `raw`), read while they are sent."""
    if "raw" in head:
        size = int(head["raw"]["size"])
        return {"content": source.section(start, start + size).blocks(),
                "headers": {"Content-Type": head["raw"]["content_type"], "Content-Length": str(size)}}
    if "form" in head:
        return {"data": {k: _form_value(v) for k, v in (head.get("form") or {}).items()}, "files": files}
    return {"json": head.get("json")}


def _wait_with(ctx: Context, client: httpx.Client, send):
    """send() in a thread, while the part is not cancelled: a cancelled job closes the connection of `client`
    (Permanent: the queue does not run it again)."""
    import threading

    found: dict = {}

    def run():
        try:
            found["value"] = send()
        except BaseException as e:  # noqa: BLE001 - given back to the caller
            found["error"] = e

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    while thread.is_alive():
        thread.join(1.0)
        if thread.is_alive() and ctx.cancelled():
            client.close()
            raise Permanent("cancelled: the job was cancelled while its service answered")
    if "error" in found:
        raise found["error"]
    return found["value"]


@handler("call.service")
def call_service(ctx: Context):
    target = ctx.part.get("call") or {}
    if not target.get("url"):
        raise Permanent(f"{NOT_ALLOWED}: the person can no longer ask for the service")
    with OnDisk(ctx.input) as source:
        return _call_service(ctx, target, source)


def _call_service(ctx: Context, target: dict, source: OnDisk):
    head, files, start = _read_request(source)
    kwargs = _body(head, files, source, start)
    headers = {**(head.get("headers") or {}), **kwargs.pop("headers", {}), **(target.get("headers") or {})}
    params = ctx.params
    timeout = float(params.get("timeout") or 1800)
    limit = int(params.get("max_response_bytes") or RESPONSE_MAX)
    out = ctx.output()
    client = httpx.Client(timeout=httpx.Timeout(timeout, connect=10))

    def send() -> tuple[int, str]:
        with client.stream(head.get("method") or "POST", target["url"], headers=headers, **kwargs) as r:
            if r.status_code >= 500:
                r.read()
                raise RuntimeError(f"the service answered {r.status_code}")     # retryable: back to the queue
            size = 0
            with out.open("wb") as dst:
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > limit:
                        raise Permanent(f"{RESPONSE_TOO_LARGE}: the answer is larger than {limit // (1024 * 1024)} MB")
                    dst.write(chunk)
            return r.status_code, r.headers.get("content-type", "application/octet-stream")

    try:
        status, content_type = _wait_with(ctx, client, send)
    finally:
        client.close()
    return out, {"response": {"status": status, "content_type": content_type}}
