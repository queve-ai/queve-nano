"""An engine that answers with the request that it receives, as JSON.

The first time, it answers with an error to a text that starts with `fail once` or `busy`. It
always rejects one that starts with `wrong`, and takes 3 seconds with `slow`.

The images, the speech and the transcriptions that it makes are also the request that it receives.
"""

import base64
import json
import time
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

# Texts that have already been answered with an error.
failed: set[str] = set()
SECONDS = 6  # of any recording


def embedding(body: dict[str, Any]) -> dict[str, Any]:
    data = [{"object": "embedding", "index": 0, "embedding": [float(body.get("priority", 0))]}]
    usage = {"prompt_tokens": 20, "total_tokens": 20}
    return {"object": "list", "model": body["model"], "data": data, "usage": usage}


def read_form(kind: str, content: bytes) -> dict[str, Any]:
    message = BytesParser().parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + content)
    body: dict[str, Any] = {}
    for part in message.get_payload():
        assert not isinstance(part, str)
        name = str(part.get_param("name", header="content-disposition"))
        body.setdefault(name, []).append(part.get_payload(decode=True).decode().strip())
    return body


def media(path: str, body: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(body)
    if path.endswith("/audio/transcriptions"):
        return {"text": text, "usage": {"type": "duration", "seconds": SECONDS}}
    image = {"b64_json": base64.b64encode(text.encode()).decode()}
    number = body.get("n", 1)
    return {"created": 1, "data": [image] * (number if isinstance(number, int) else 1)}


class Engine(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        content = self.rfile.read(int(self.headers["Content-Length"]))
        kind = self.headers["Content-Type"]
        body = read_form(kind, content) if kind.startswith("multipart/") else json.loads(content)
        if self.path.endswith("/audio/speech"):
            self.send(json.dumps(body).encode(), "audio/wav")
            return
        if "/images/" in self.path or self.path.endswith("/audio/transcriptions"):
            self.answer(media(self.path, body))
            return
        if "input" in body:
            self.answer(embedding(body))
            return
        text = body["messages"][-1]["content"] if "messages" in body else body["prompt"]
        if text.startswith("slow"):
            time.sleep(3)
        if text.startswith("wrong"):
            self.send_error(400)
            return
        if text.startswith("busy") and text not in failed:
            failed.add(text)
            self.send_error(429)
            return
        if text.startswith("fail once") and text not in failed:
            failed.add(text)
            self.send_error(503)
            return
        message = {"role": "assistant", "content": json.dumps(body)}
        choice = {"index": 0, "finish_reason": "stop", "message": message}
        if "prompt" in body:
            choice = {"index": 0, "finish_reason": "stop", "text": message["content"]}
        answer = {
            "id": "answer",
            "object": "chat.completion",
            "created": 1,
            "model": body["model"],
            "choices": [choice],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
        }
        self.answer(answer)

    def answer(self, answer: dict[str, Any]) -> None:
        self.send(json.dumps(answer).encode(), "application/json")

    def send(self, content: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_: object) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Engine).serve_forever()
