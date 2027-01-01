"""The marking proxy of a GPU service (docs/design/content-marking.md, 2.1): a small HTTP server in front of its engine
(LocalAI, Speaches), in its own Compose service (image-marking, speech-marking), that passes every request on as it
comes and marks what the engine generates on its way back, so that it leaves the GPU service marked whatever its path
(the chat, the API at once or deferred, the batches, the jobs). The door and the gateway do not change.

- POST .../images/generations with a JSON answer: each image of `data` in base64 (b64_json), marked;
- POST .../audio/speech, with the watermark on: the engine is asked for its samples (PCM at 24 kHz), which it gives as it
  says each sentence, and this proxy watermarks them as they come and writes the format that was asked for, so that it is
  encoded once. PCM, Opus and AAC go out as they are made; MP3, FLAC and WAV, which are signed, whole;
- an answer whose type is that of an image or an audio that C2PA marks (PNG, JPEG, WebP, MP3, FLAC, WAV): read
  whole, marked, and sent with its new length (an image by its address; the speech, without the watermark);
- the field visible_label of those two routes, that of queve for the visible label (label.py): out of the request, which
  brings its notice instead if it is a speech; and «IA» drawn in each image, before its marks;
- the text of a speech in Spanish, with what the engine misreads (the comma of a decimal, some symbols) rewritten for it
  (queve_common.figures);
- the request of an image, with what queve offers of it and within its limits (queve_common.images);
- GET /metrics/marking: what it counts of its signatures and their time stamps, for Prometheus (stamps.py);
- anything else (the transcriptions, the models, the health), passed on as it comes, in pieces; so is the body of a form.

The model of the manifest is that of the request (its field `model`), or MARKING_MODEL. The header X-Content-Marking says
the marks of an answer: c2pa, watermark or both, and label if it was asked for. If marking fails, the answer is a 502 in the shape of OpenAI, or is cut
if it had begun: nothing generated leaves unmarked. With marking on and without a signer, or without the tools of the
watermark if it is on, it does not start.

    python -m queve_common.marking proxy        (MARKING_UPSTREAM, MARKING_PORT: 8000, MARKING_MODEL)

Standard library and queve_common.marking (c2pa-python and the tools of the watermark): a thread per request, as the
simulated engines.
"""

from __future__ import annotations

import base64
import http.client
import json
import logging
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import NamedTuple
from urllib.parse import urlsplit

from .. import figures
from .. import images as image_requests
from . import (FORMATS, MarkingUnavailable, Origin, enabled, label, mark, markable, metrics, normal, ready, signer,
               stamps, watermark)

log = logging.getLogger("marking.proxy")

# The headers of one hop (RFC 9110, 7.6.1), which a proxy does not pass on; and the length, which it writes itself.
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding",
       "upgrade", "content-length", "host"}
PIECE = 64 * 1024
FIRST = 4800            # of a speech in a stream, 0.1 s: what is heard first does not wait for the watermark of the rest
# What a generation may take: the images of a V100S, a long speech.
TIMEOUT = float(os.environ.get("MARKING_UPSTREAM_TIMEOUT", "600"))


# The formats of a speech (response_format), by its type; without saying one, MP3, as OpenAI.
SPEECHES = {"mp3": "audio/mpeg", "flac": "audio/flac", "wav": "audio/wav", "pcm": "audio/pcm", "opus": "audio/ogg",
            "aac": "audio/aac"}


def _said() -> str:
    """The marks of what is signed here, for X-Content-Marking."""
    return "c2pa, watermark" if watermark.enabled() else "c2pa"


def _labelled(route: str, body: bytes) -> tuple[bool, bytes]:
    """Whether a request wants the visible label, and the request for the engine: as it came, to the byte, if it does not
    name it. label.NotValid if it asks for it badly."""
    if label.FIELD.encode() not in body:
        return False, body
    try:
        asked = json.loads(body)
    except ValueError:
        return False, body
    if not isinstance(asked, dict) or label.FIELD not in asked:
        return False, body
    wanted = label.taken(route, asked)
    if wanted and route == label.SPEECH:
        asked = label.speech(asked)
    return wanted, json.dumps(asked).encode()


def _readable(body: bytes) -> bytes:
    """The request of a speech with its figures as the engine has to read them (queve_common.figures); as it came, to the byte, if
    nothing changes in it."""
    try:
        asked = json.loads(body)
    except ValueError:
        return body
    said = figures.speech(asked) if isinstance(asked, dict) else asked
    return body if said is asked else json.dumps(said).encode()


def _image(body: bytes) -> bytes:
    """The request of an image as its engine has to get it (queve_common.images); as it came, to the byte, if nothing changes in
    it. label.NotValid if that image is not made."""
    try:
        asked = json.loads(body)
    except ValueError:
        return body
    made = image_requests.prepared(asked) if isinstance(asked, dict) else asked
    return body if made is asked else json.dumps(made).encode()


def _prepared(route: str, body: bytes) -> tuple[bool, bytes]:
    """Whether a request wants the visible label, and the request for the engine. label.NotValid if it asks badly."""
    wanted, body = _labelled(route, body)
    return wanted, _readable(body) if route == label.SPEECH else _image(body)


def _error(message: str) -> bytes:
    return json.dumps({"error": {"message": message, "type": "server_error", "code": 502}}).encode()


def _model(body: bytes, default: str) -> str:
    try:
        model = json.loads(body).get("model")
    except (ValueError, AttributeError):
        return default
    return model if isinstance(model, str) and model else default


def mark_images(answer: bytes, origin: Origin) -> tuple[bytes, int]:
    """The JSON of OpenAI for images with each image in base64 marked: (JSON, how many)."""
    data = json.loads(answer)
    marked = 0
    for item in data.get("data") or []:
        if isinstance(item, dict) and isinstance(item.get("b64_json"), str):
            raw = base64.b64decode(item["b64_json"])
            new = mark(raw, origin)
            if new is not raw:
                item["b64_json"] = base64.b64encode(new).decode()
                marked += 1
    return json.dumps(data).encode(), marked


class Asked(NamedTuple):
    """The speech that was asked for: its model, its type and its rate (None: that of the engine)."""
    model: str
    mime: str
    rate: int | None


def _speech(body: bytes) -> tuple[Asked | None, bytes]:
    """The speech that a request asks for and the request for its samples; None and the request as it came if the engine
    is not going to take it (it says why)."""
    try:
        request = json.loads(body)
        mime = SPEECHES[request.get("response_format") or "mp3"]
        rate = request.get("sample_rate")
        if rate is not None and not (type(rate) is int and 8000 <= rate <= 48000):
            return None, body
    except (ValueError, AttributeError, KeyError, TypeError):
        return None, body
    asked = Asked(request["model"] if isinstance(request.get("model"), str) else "", mime, rate)
    return asked, json.dumps({**request, "response_format": "pcm", "sample_rate": watermark.RATE}).encode()


class _Incoming:
    """The body of a form as it arrives, read by pieces while it goes to the engine: a transcription brings an audio of up to
    2 GB (docs/design/software-architecture.md, 2.3), and nothing of a form is needed here."""

    def __init__(self, source, length: int):
        self.source, self.left = source, length

    def read(self, n: int = -1) -> bytes:
        piece = self.source.read(self.left if n is None or n < 0 else min(n, self.left))
        self.left -= len(piece)
        return piece


def make_server(address: tuple[str, int], upstream: str, model: str = "") -> ThreadingHTTPServer:
    target = urlsplit(upstream)
    secure = target.scheme == "https"
    base = target.path.rstrip("/")

    class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm = True      # or each answer in several writes waits 40 ms for an ACK
        protocol_version = "HTTP/1.1"

        def _body(self) -> bytes:
            if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                chunks = []
                while True:
                    size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                    if size == 0:
                        while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                            pass
                        return b"".join(chunks)
                    chunks.append(self.rfile.read(size))
                    self.rfile.readline()
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        def _send(self, status: int, headers: list[tuple[str, str]], body: bytes) -> None:
            self.send_response(status)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _forward(self) -> None:
            if self.command == "GET" and self.path == "/metrics/marking":
                self._send(200, [("Content-Type", "text/plain; version=0.0.4")], metrics().encode())
                return
            length = self.headers.get("Content-Length") or ""
            incoming = None
            if self.command == "POST" and length.isdigit() and normal(self.headers.get("Content-Type")) == "multipart/form-data":
                incoming, body = _Incoming(self.rfile, int(length)), b""
            else:
                body = self._body() if self.command in ("POST", "PUT", "PATCH") else b""
            route = next((r for r in (label.IMAGES, label.SPEECH) if self.command == "POST"
                          and self.path.split("?")[0].endswith(f"/{r}")), "")
            self.labelled, speech = False, None
            if route:
                try:
                    self.labelled, body = _prepared(route, body)
                except label.NotValid as e:
                    self._send(400, [("Content-Type", "application/json")],
                               json.dumps(label.refusal(e), ensure_ascii=False).encode())
                    return
            if route == label.SPEECH and watermark.enabled():
                speech, body = _speech(body)
            started = time.monotonic()
            kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
            conn = kind(target.hostname, target.port or (443 if secure else 80), timeout=TIMEOUT, blocksize=PIECE)
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            headers["Host"] = target.netloc
            if incoming is not None:
                headers["Content-Length"] = length
            try:
                conn.request(self.command, base + self.path, body=incoming or body or None, headers=headers)
                answer = conn.getresponse()
            except OSError as e:
                self.close_connection = self.close_connection or incoming is not None    # what is left of the body is there
                self._send(502, [("Content-Type", "application/json")], _error(f"the engine does not answer: {e}"))
                return
            try:
                if speech and answer.status == 200:
                    self._speech(answer, speech, started)
                else:
                    self._answer(answer, body, started)
            finally:
                conn.close()
                if incoming is not None and incoming.left:
                    self.close_connection = True

        def _said(self, marks: str = "") -> tuple[str, str]:
            """The header of the marks of an answer, with the visible label if it was asked for."""
            return "X-Content-Marking", ", ".join([marks] * bool(marks) + ["label"] * self.labelled)

        def _speech(self, answer: http.client.HTTPResponse, asked: Asked, started: float) -> None:
            """The speech that was asked for, made of the samples of the engine, which come as it says them."""
            from .watermark.stream import SpeechFile

            passed = [(k, v) for k, v in answer.getheaders() if k.lower() not in HOP | {"content-type"}]
            passed.append(("Content-Type", asked.mime))
            begun = False
            try:
                if (kind := normal(answer.getheader("Content-Type"))) != "audio/pcm":
                    raise ValueError(f"the engine gave {kind} instead of its samples")
                speech = SpeechFile(asked.mime, asked.rate)
                if markable(asked.mime):
                    while piece := answer.read1(PIECE):
                        speech.feed(piece)
                    content = mark(speech.close(), Origin(asked.model or model), asked.mime, watermarked=True)
                    self._send(200, [*passed, self._said(_said())], content)
                else:
                    piece = answer.read1(FIRST)
                    ready = speech.feed(piece)          # what fails before the first piece is still a 502
                    self.send_response(200)
                    for name, value in [*passed, self._said("watermark"), ("Transfer-Encoding", "chunked")]:
                        self.send_header(name, value)
                    self.end_headers()
                    begun = True
                    while piece:
                        self._chunk(ready)
                        piece = answer.read1(PIECE)
                        ready = speech.feed(piece) if piece else speech.close()
                    self._chunk(ready)
                    self.wfile.write(b"0\r\n\r\n")
            except (BrokenPipeError, ConnectionResetError):     # who asked is gone
                self.close_connection = True
            except Exception as e:      # noqa: BLE001  (nothing generated leaves unmarked)
                log.exception("marking failed on %s %s", self.command, self.path)
                if begun:               # without its last chunk: who asked sees that it was cut
                    self.close_connection = True
                else:
                    self._send(502, [("Content-Type", "application/json")], _error(f"content marking failed: {e}"))
                return
            log.info("%s %s: %s marked in %.0f ms", self.command, self.path, asked.mime,
                     (time.monotonic() - started) * 1000)

        def _chunk(self, data: bytes) -> None:
            if data:
                self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
                self.wfile.flush()

        def _answer(self, answer: http.client.HTTPResponse, request: bytes, started: float) -> None:
            passed = [(k, v) for k, v in answer.getheaders() if k.lower() not in HOP]
            mime = normal(answer.getheader("Content-Type"))
            route = self.command == "POST" and self.path.split("?")[0].endswith(f"/{label.IMAGES}")
            images = route and mime == "application/json"
            if self.labelled and route and not images and answer.status == 200:
                self._send(502, [("Content-Type", "application/json")],
                           _error(f"the visible label cannot be put: the engine gave {mime}"))
                return
            if answer.status == 200 and (images or markable(mime)):
                content = answer.read()
                origin = Origin(_model(request, model) if self.command == "POST" else model or "desconocido")
                try:
                    if images:
                        if self.labelled:
                            content = label.images(content)
                        content, count = mark_images(content, origin)
                    else:
                        new = mark(content, origin, mime)
                        count = int(new is not content)
                        content = new
                except Exception as e:      # noqa: BLE001  (nothing generated leaves unmarked)
                    log.exception("marking failed on %s %s", self.command, self.path)
                    self._send(502, [("Content-Type", "application/json")], _error(f"content marking failed: {e}"))
                    return
                if count or self.labelled:
                    passed.append(self._said(_said() if count else ""))
                log.info("%s %s: %s marked in %.0f ms", self.command, self.path, count,
                         (time.monotonic() - started) * 1000)
                self._send(answer.status, passed, content)
                return
            if self.labelled and answer.status == 200:      # a speech without marks (they are off, or it has no place for them)
                passed.append(self._said())
            # As it comes, in pieces: with its length if the engine gave it, or chunked.
            length = answer.getheader("Content-Length")
            self.send_response(answer.status)
            for name, value in passed:
                self.send_header(name, value)
            if length is not None:
                self.send_header("Content-Length", length)
            elif self.command != "HEAD" and answer.status not in (204, 304):
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            if self.command == "HEAD":
                return
            while piece := answer.read1(PIECE) if hasattr(answer, "read1") else answer.read(PIECE):
                self.wfile.write(piece if length is not None else b"%x\r\n%s\r\n" % (len(piece), piece))
                self.wfile.flush()
            if length is None and answer.status not in (204, 304):
                self.wfile.write(b"0\r\n\r\n")

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = _forward  # noqa: N815

        def log_message(self, fmt, *args):   # the marks, at INFO; not every request
            pass

    return ThreadingHTTPServer(address, Handler)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    upstream = os.environ.get("MARKING_UPSTREAM", "")
    if not upstream:
        sys.exit("MARKING_UPSTREAM is not set: the address of the engine")
    if not ready():
        sys.exit("content marking is on (CONTENT_MARKING_ENABLED) and there is no signer: CONTENT_SIGNING_CHAIN and "
                 "CONTENT_SIGNING_KEY; or the tools of the watermark (CONTENT_WATERMARK_ENABLED) are not in "
                 f"{watermark.folder()} (docs/design/content-marking.md)")
    if enabled():
        try:
            signer()
        except (MarkingUnavailable, Exception) as e:   # noqa: BLE001  (a key that does not load: it does not start)
            sys.exit(f"the signer of the content cannot be made: {e}")
    if watermark.enabled():             # the first request does not wait for them, and what does not load is seen now
        from .watermark import tools

        for tool in os.environ.get("WATERMARK_TOOLS", "").split():
            tools.session(tool)
    port = int(os.environ.get("MARKING_PORT", "8000"))
    log.info("marking proxy on port %s in front of %s (%s); it marks %s; time stamps: %s", port, upstream,
             "on" if enabled() else "off", ", ".join(sorted(FORMATS.values())),
             ", ".join(a.name for a in stamps.authorities()) or "none")
    make_server(("0.0.0.0", port), upstream, os.environ.get("MARKING_MODEL", "")).serve_forever()
