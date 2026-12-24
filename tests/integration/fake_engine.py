"""An engine that answers with the request that it receives, as JSON.

The first time, it answers with an error to a text that starts with `fail once`.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Texts that have already been answered with an error.
failed: set[str] = set()


class Engine(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = body["messages"][-1]["content"]
        if text.startswith("fail once") and text not in failed:
            failed.add(text)
            self.send_error(503)
            return
        message = {"role": "assistant", "content": json.dumps(body)}
        answer = {
            "id": "answer",
            "object": "chat.completion",
            "created": 1,
            "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
        }
        content = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_: object) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Engine).serve_forever()
