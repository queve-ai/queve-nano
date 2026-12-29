"""An engine that answers with the request that it receives, as JSON.

The first time, it answers with an error to a text that starts with `fail once` or `busy`. It
always rejects one that starts with `wrong`, and takes 3 seconds with `slow`.

The images, the speech, the videos and the transcriptions that it makes are also the request that
it receives.
"""

import base64
import io
import json
import time
import wave
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

# Texts that have already been answered with an error.
failed: set[str] = set()
SECONDS = 6  # of any recording, and of any video
videos: dict[str, dict[str, Any]] = {}
lost: dict[str, str] = {}  # the first video of the text `lost`, which disappears


def video(name: str, state: str) -> dict[str, Any]:
    about = {"object": "video", "created_at": 1, "model": "a", "seconds": str(SECONDS)}
    return {"id": name, "status": state, **about}


def embedding(body: dict[str, Any]) -> dict[str, Any]:
    data = [{"object": "embedding", "index": 0, "embedding": [float(body.get("priority", 0))]}]
    usage = {"prompt_tokens": 20, "total_tokens": 20}
    return {"object": "list", "model": body["model"], "data": data, "usage": usage}


def rerank(body: dict[str, Any]) -> dict[str, Any]:
    """The longest one first."""
    order = sorted(enumerate(body["documents"]), key=lambda item: -len(item[1]))
    results = [
        {"index": index, "document": {"text": text}, "relevance_score": len(text) / 100}
        for index, text in order[: body.get("top_n") or len(order)]
    ]
    return {"id": "a", "model": body["model"], "results": results, "usage": {"total_tokens": 20}}


def classify(body: dict[str, Any]) -> dict[str, Any]:
    """The first class of each question."""
    answers = {}
    for name, question in body["questions"].items():
        first, *others = question["criteria"]
        chances = {first: 0.9, **dict.fromkeys(others, 0.1 / max(len(others), 1))}
        answer = {"type": "choice", "choice": first, "confidence": 0.9, "probabilities": chances}
        answers[name] = answer
    usage = {"input_tokens": 20, "output_tokens": 0, "total_tokens": 20}
    return {"id": "a", "model": body["model"], "answers": answers, "usage": usage}


def read_form(kind: str, content: bytes) -> dict[str, Any]:
    message = BytesParser().parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + content)
    body: dict[str, Any] = {}
    for part in message.get_payload():
        assert not isinstance(part, str)
        name = str(part.get_param("name", header="content-disposition"))
        body.setdefault(name, []).append(
            part.get_payload(decode=True).decode(errors="replace").strip()
        )
    return body


def media(path: str, body: dict[str, Any]) -> dict[str, Any]:
    if path.endswith("/videos"):
        name = f"video_{len(videos)}"
        videos[name] = {"request": body, "asked": 0}
        if body["prompt"] == ["lost"]:
            lost.setdefault("first", name)
        return video(name, "queued")
    text = json.dumps(body)
    if path.endswith("/audio/transcriptions"):
        return {"text": text, "usage": {"type": "duration", "seconds": SECONDS}}
    image = {"b64_json": base64.b64encode(text.encode()).decode()}
    number = body.get("n", 1)
    return {"created": 1, "data": [image] * (number if isinstance(number, int) else 1)}


def song(request: bytes) -> bytes:
    """Two seconds of a recording, with the request as its sound."""
    file = io.BytesIO()
    with wave.open(file, "wb") as recording:
        recording.setparams((1, 1, 8000, 0, "NONE", ""))
        recording.writeframes(request.ljust(16000))
    return file.getvalue()


class Engine(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        """A video: it is ready the second time that somebody asks."""
        path = self.path.partition("?")[0]
        name = path.removesuffix("/content").rpartition("/")[2]
        if name not in videos or name == lost.get("first"):
            self.send_error(404)
        elif path.endswith("/content"):
            self.send(json.dumps(videos[name]["request"]).encode(), "video/mp4")
        else:
            videos[name]["asked"] += 1
            state = "completed" if videos[name]["asked"] > 1 else "in_progress"
            state = "failed" if videos[name]["request"]["prompt"] == ["wrong"] else state
            self.answer(video(name, state))

    def do_POST(self) -> None:
        content = self.rfile.read(int(self.headers["Content-Length"]))
        kind = self.headers["Content-Type"]
        body = read_form(kind, content) if kind.startswith("multipart/") else json.loads(content)
        if str(body.get("input")).startswith("slow"):
            time.sleep(3)
        if self.path.endswith("/audio/speech"):
            content = json.dumps(body).encode()
            self.send(song(content) if "options" in body else content, "audio/wav")
            return
        if "/images/" in self.path or self.path.endswith(("/audio/transcriptions", "/videos")):
            self.answer(media(self.path, body))
            return
        for field, make in (("questions", classify), ("documents", rerank), ("input", embedding)):
            if field in body:
                self.answer(make(body))
                return
        text = body["messages"][-1]["content"] if "messages" in body else body["prompt"]
        if text.startswith("slow"):
            time.sleep(3)
        # An engine of another type does not have this address.
        if text.startswith(("wrong", "nowhere")):
            self.send_error(400 if text.startswith("wrong") else 404)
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
