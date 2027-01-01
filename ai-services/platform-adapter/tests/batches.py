"""The files and the batches of queve-nano (its container `batches`, /v1/files and /v1/batches), as its version 0.9.0 answers them: whose
each one is, what it refuses and with which words, the two files of the results, and what happens to a batch whose key ends, whose money
runs out or whose time passes. What the models make is small and real: ffmpeg, and whoever opens a file, read it."""

from __future__ import annotations

import io
import json
import math
import re
import secrets
import struct
import subprocess
import tempfile
import threading
import time
import wave
import zlib
from email.parser import BytesParser
from functools import cache
from pathlib import Path

import httpx

ENDPOINTS = ("/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/v1/rerank", "/v1/images/generations", "/v1/images/edits",
             "/v1/audio/speech", "/v1/audio/transcriptions", "/v1/videos")
OUTPUT, ERRORS = "file-output-", "file-errors-"
ENDED = ("completed", "failed", "expired", "cancelled")


# -- What the models make --------------------------------------------------------------------------------------------------------

def png(width: int = 64, height: int = 64) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"".join(bytes((x * 4 % 256, y * 4 % 256, 120)) for x in range(width)) for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) \
        + chunk(b"IEND", b"")


def wav(seconds: float = 1.0, hertz: int = 440) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * hertz * n / 24000))) for n in range(int(24000 * seconds))))
    return out.getvalue()


def _ffmpeg(name: str, *args: str, data: bytes | None = None) -> bytes:
    """Written to a file and not to a pipe, where a format cannot say at its beginning how long it lasts."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / name
        subprocess.run(["ffmpeg", "-v", "error", *args, str(out)], input=data, stdin=subprocess.DEVNULL if data is None else None, check=True)
        return out.read_bytes()


@cache
def mp4(size: str = "832x480", frames: int = 24, fps: int = 24) -> bytes:
    return _ffmpeg("clip.mp4", "-f", "lavfi", "-i", f"testsrc=size={size}:rate={fps}", "-frames:v", str(frames), "-c:v", "libx264", "-preset",
                   "ultrafast", "-pix_fmt", "yuv420p")


@cache
def voice(kind: str) -> bytes:
    formats = {"flac": ("-f", "flac"), "mp3": ("-f", "mp3"), "opus": ("-c:a", "libopus", "-f", "ogg")}
    return wav() if kind == "wav" else _ffmpeg(f"voice.{kind}", "-i", "pipe:0", *formats[kind], data=wav())


KINDS = {"flac": "audio/flac", "mp3": "audio/mpeg", "opus": "audio/ogg", "wav": "audio/wav"}


# -- The service -------------------------------------------------------------------------------------------------------------------

def refuses(status: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "type": "invalid_request_error" if status < 500 else "server_error",
                                                  "param": None, "code": None}})


def _form(request: httpx.Request) -> dict[str, tuple[str, bytes]]:
    message = BytesParser().parsebytes(b"Content-Type: " + request.headers["Content-Type"].encode() + b"\r\n\r\n" + request.content)
    parts = message.get_payload()
    assert isinstance(parts, list)
    found = {}
    for part in parts:
        name = str(part.get_param("name", header="content-disposition"))
        data = part.get_payload(decode=True)
        assert isinstance(data, bytes)
        found[name] = (part.get_filename() or "", data)
    return found


class Batches:
    """`keys`, those of the platform: {key: {user_id, …}}, which a test changes. A batch takes `takes` seconds from its first look on."""

    def __init__(self, keys):
        self._keys = keys
        self._lock = threading.RLock()
        self.files: dict[str, dict] = {}
        self.batches: dict[str, dict] = {}
        self.takes = 0.0
        self.down = False
        # The key of whoever has nothing left: its batches wait, and nobody says why.
        self.spent: set[str] = set()
        # What the engines refuse, once each: (status, body); and what ends a batch before its time, once: "expired" or "failed".
        self.refuses: list[tuple[int, dict]] = []
        self.ends: list[str] = []
        self.made: list[tuple[str, str, dict]] = []         # (key, endpoint, body) of each request that an engine has answered
        self.said: list[str] = []                       # with what each batch said that a service ordered it
        self.keeps = 0                                  # so many deletions of a file fail
        self.loses_an_answer = False                    # that of the next batch that is created: it is made, and nobody is told

    def __call__(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            return self._answer(request)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            return refuses(503, "The gateway does not answer.")
        key = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if not key:
            return refuses(401, "A key is needed: `Authorization: Bearer sk-...`")
        if key not in self._keys():
            return refuses(401, "The key is not valid, or it has expired.")
        owner = self._keys()[key].get("user_id") or key
        what, _, rest = request.url.path.removeprefix("/v1/").partition("/")
        name, _, more = rest.partition("/")
        found = getattr(self, f"_{request.method.lower()}_{what}{'_' + more if more else '_one' if name else ''}", None)
        return found(request, key, owner, name) if found else httpx.Response(404, text="Not Found")

    # -- The files ---------------------------------------------------------------------------------------------------------------

    @staticmethod
    def _shown(file: dict) -> dict:
        return {"id": file["id"], "object": "file", "bytes": len(file["content"]), "created_at": int(file["at"]), "expires_at": int(file["at"]) + 7 * 86400,
                "filename": file["name"], "purpose": file["purpose"], "status": "processed"}

    def _post_files(self, request, key, owner, name) -> httpx.Response:
        if not request.headers.get("Content-Length", "").isdigit():
            return refuses(411, "The size of the request is needed.")
        form = _form(request)
        if "file" not in form:
            return refuses(400, "The field `file` is needed.")
        purpose = form.get("purpose", ("", b""))[1].decode()
        if purpose not in ("batch", "user_data"):
            return refuses(400, "`purpose` can be `batch`, or `user_data` for what its requests use.")
        return httpx.Response(200, json=self._shown(self._keep(f"file-{secrets.token_hex(16)}", owner, purpose, form["file"][0], form["file"][1])))

    def _keep(self, name: str, owner: str, purpose: str, filename: str, content: bytes, kind: str = "", batch: str = "") -> dict:
        self.files[name] = {"id": name, "owner": owner, "purpose": purpose, "name": filename, "content": content, "at": time.time(), "kind": kind,
                            "batch": batch}
        return self.files[name]

    def _file(self, owner: str, name: str) -> dict | None:
        for prefix, well in ((OUTPUT, True), (ERRORS, False)):
            batch = self.batches.get(f"batch_{name.removeprefix(prefix)}") if name.startswith(prefix) else None
            if batch and batch["owner"] == owner and batch["status"] in ENDED:
                lines = [json.dumps(line) + "\n" for ok, line in batch["results"].values() if ok is well]
                return {"id": name, "content": "".join(lines).encode(), "at": time.time(), "name": f"{batch['id']}.jsonl", "purpose": "batch_output",
                        "kind": ""} if lines else None
        found = self.files.get(name)
        return found if found and found["owner"] == owner else None

    def _get_files_one(self, request, key, owner, name) -> httpx.Response:
        found = self._file(owner, name)
        return httpx.Response(200, json=self._shown(found)) if found else refuses(404, "There is no such file.")

    def _get_files_content(self, request, key, owner, name) -> httpx.Response:
        found = self._file(owner, name)
        return httpx.Response(200, content=found["content"], headers={"Content-Type": found["kind"] or "application/octet-stream"}) if found \
            else refuses(404, "There is no such file.")

    def _delete_files_one(self, request, key, owner, name) -> httpx.Response:
        if self.keeps:
            self.keeps -= 1
            return refuses(503, "The gateway does not answer.")
        if name not in self.files or self.files[name]["owner"] != owner:
            return refuses(404, "There is no such file.")
        del self.files[name]
        return httpx.Response(200, json={"id": name, "object": "file", "deleted": True})

    # -- The batches ---------------------------------------------------------------------------------------------------------------

    def _post_batches(self, request, key, owner, name) -> httpx.Response:
        self.said.append(request.headers.get("x-nano-service", ""))
        body = json.loads(request.content)
        if body.get("endpoint") not in ENDPOINTS:
            return refuses(400, f"`endpoint` must be one of: {', '.join(ENDPOINTS)}")
        if not re.fullmatch(r"(2[4-9]|[3-9]\d|1[0-5]\d|16[0-8])h|[1-7]d", str(body.get("completion_window"))):
            return refuses(400, "`completion_window` must be from `24h` to `7d`.")
        source = self.files.get(str(body.get("input_file_id")))
        if source is None or source["owner"] != owner or source["purpose"] != "batch":
            return refuses(400, "`input_file_id` is not one of your files with `purpose` `batch`.")
        batch = {"id": f"batch_{secrets.token_hex(16)}", "owner": owner, "key": key, "endpoint": body["endpoint"], "input": source["id"],
                 "window": body["completion_window"], "metadata": body.get("metadata"), "at": time.time(), "status": "validating", "errors": None,
                 "lines": [], "results": {}, "started": 0.0}
        self.batches[batch["id"]] = batch
        if self.loses_an_answer:
            self.loses_an_answer = False
            return refuses(503, "The gateway does not answer.")
        return httpx.Response(200, json=self._said(batch))

    def _batch(self, owner: str, name: str) -> dict | None:
        found = self.batches.get(name)
        if found and found["owner"] == owner:
            self._go_on(found)
            return found
        return None

    def _get_batches(self, request, key, owner, name) -> httpx.Response:
        limit, after = int(request.url.params.get("limit", "20")), request.url.params.get("after")
        mine = [b for b in reversed(self.batches.values()) if b["owner"] == owner]
        if after:
            mine = mine[[b["id"] for b in mine].index(after) + 1:]
        data = [self._said(b) for b in mine[:limit]]
        return httpx.Response(200, json={"object": "list", "data": data, "has_more": len(mine) > limit,
                                         **({"first_id": data[0]["id"], "last_id": data[-1]["id"]} if data else {})})

    def _get_batches_one(self, request, key, owner, name) -> httpx.Response:
        found = self._batch(owner, name)
        return httpx.Response(200, json=self._said(found)) if found else refuses(404, "There is no such batch.")

    def _post_batches_cancel(self, request, key, owner, name) -> httpx.Response:
        found = self._batch(owner, name)
        if not found:
            return refuses(404, "There is no such batch.")
        if found["status"] in ENDED:
            return refuses(409, "The batch has already ended.")
        found["status"] = "cancelling"
        said = self._said(found)
        self._end(found, "cancelled", "batch_cancelled")
        return httpx.Response(200, json=said)

    @staticmethod
    def _said(batch: dict) -> dict:
        ended = batch["status"] in ENDED
        well = sum(ok for ok, _ in batch["results"].values())
        suffix, badly = batch["id"].removeprefix("batch_"), len(batch["results"]) - well
        return {"id": batch["id"], "object": "batch", "endpoint": batch["endpoint"], "model": batch["lines"][0]["body"]["model"] if batch["lines"] else None,
                "errors": {"object": "list", "data": batch["errors"]} if batch["errors"] else None, "input_file_id": batch["input"],
                "completion_window": batch["window"], "status": batch["status"], "output_file_id": OUTPUT + suffix if ended and well else None,
                "error_file_id": ERRORS + suffix if ended and badly else None, "created_at": int(batch["at"]),
                "request_counts": {"total": len(batch["lines"]), "completed": well, "failed": badly}, "metadata": batch["metadata"]}

    def _end(self, batch: dict, status: str, code: str = "", errors: list | None = None) -> None:
        batch.update(status=status, errors=errors)
        for n, line in enumerate(batch["lines"], 1):
            batch["results"].setdefault(n, (False, self._line(batch, n, line, None, {"code": code, "message": "The batch has ended."})))

    @staticmethod
    def _line(batch: dict, n: int, line: dict, response: dict | None, error: dict | None = None) -> dict:
        return {"id": f"batch_req_{batch['id'].removeprefix('batch_')}_{n}", "custom_id": line["custom_id"], "response": response, "error": error}

    def _go_on(self, batch: dict) -> None:
        """What its worker has done meanwhile, seen when somebody looks."""
        if batch["status"] in ENDED:
            return
        if batch["status"] == "validating":
            source = self.files.get(batch["input"])
            if source is None:
                self._end(batch, "failed", errors=[{"code": "missing_file", "message": "The file was deleted.", "param": None, "line": None}])
                return
            batch.update(status="in_progress", started=time.time(), lines=[json.loads(line) for line in source["content"].splitlines() if line.strip()])
            assert len({line["custom_id"] for line in batch["lines"]}) == len(batch["lines"])
            assert len({line["body"]["model"] for line in batch["lines"]}) == 1 and {line["url"] for line in batch["lines"]} == {batch["endpoint"]}
            assert not any("stream" in line["body"] for line in batch["lines"])
        if batch["key"] not in self._keys():
            self._end(batch, "failed", "batch_failed", [{"code": "invalid_key", "message": "The key that created the batch is no longer valid.",
                                                         "param": None, "line": None}])
        elif self.ends:
            status = self.ends.pop(0)
            self._end(batch, status, f"batch_{status}")
        elif batch["key"] not in self.spent and time.time() - batch["started"] >= self.takes:
            for n, line in enumerate(batch["lines"], 1):
                if n not in batch["results"]:
                    batch["results"][n] = self._made(batch, n, line)
            batch["status"] = "completed"

    def _made(self, batch: dict, n: int, line: dict) -> tuple[bool, dict]:
        body, endpoint = line["body"], batch["endpoint"]
        self.made.append((batch["key"], endpoint, body))
        if self.refuses:
            status, error = self.refuses.pop(0)
            return False, self._line(batch, n, line, {"status_code": status, "request_id": "", "body": {"error": error}})
        reference = body.get("input_reference")
        if reference and (reference["file_id"] not in self.files):
            return False, self._line(batch, n, line, {"status_code": 404, "request_id": "", "body": {"error": {
                "message": f"There is no file {reference['file_id']}.", "type": "invalid_request_error", "param": None, "code": None}}})
        kept = []

        def keep(content: bytes, kind: str) -> dict:
            name = f"file-{batch['id'].removeprefix('batch_')}-{n}-{len(kept) + 1}"
            kept.append(self._keep(name, batch["owner"], "batch_output", name, content, kind, batch["id"]))
            return {"file_id": name, "content_type": kind, "bytes": len(content)}
        if endpoint == "/v1/images/generations":
            size = min(int(body.get("size", "64x64").split("x")[0]), 64)
            answer: dict = {"created": int(time.time()), "data": [keep(png(size), "image/png") for _ in range(body.get("n") or 1)]}
        elif endpoint == "/v1/videos":
            answer = keep(mp4(body["size"], body["num_frames"], body["fps"]), "video/mp4")
        elif endpoint == "/v1/audio/speech":
            seconds = (body.get("options") or {}).get("duration_seconds")
            assert seconds is None or isinstance(seconds, str)
            wanted = body.get("response_format", "wav")
            answer = keep(wav(float(seconds)), "audio/wav") if seconds else keep(voice(wanted), KINDS[wanted])
        else:
            answer = {"choices": [{"message": {"role": "assistant", "content": "Hola, Eva"}}]}
        return True, self._line(batch, n, line, {"status_code": 200, "request_id": "", "body": answer})
