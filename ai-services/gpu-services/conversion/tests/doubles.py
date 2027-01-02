"""The doubles of the three engines of «conversion» for its tests on the host (scripts/test.sh quick gpu): one small
HTTP server that answers the routes of docling-serve, GROBID and Gotenberg that the executor uses, as their contract
says (api.yaml). Not an engine: no reading, only answers of the right shape, with the text of the PDF when it has
a text layer that is easy to find (the documents of documents.py)."""

from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE_BREAK = "<!-- page-break -->"
TEI = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title level="a" type="main">{title}</title>
</titleStmt></fileDesc></teiHeader><text><back><div type="references"><listBibl/></div></back></text></TEI>"""
PDF = b"%PDF-1.4\n% a PDF of the double\n%%EOF\n"


def texts_of(pdf: bytes) -> list[str]:
    """The text of each page of a PDF of documents.py: its strings between ( and ) Tj, page by page."""
    pages = re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S)
    return [" ".join(s.decode("latin-1") for s in re.findall(rb"\((.*?)\) Tj", page)) for page in pages]


def fields(body: bytes, name: str) -> list[bytes]:
    """The contents of the fields `name` of a multipart body (a list may repeat its name: to_formats)."""
    return re.findall(rb'name="' + re.escape(name.encode()) + rb'"[^\r\n]*\r\n(?:[^\r\n]+\r\n)*\r\n(.*?)\r\n--',
                      body, re.S)


def field(body: bytes, name: str) -> bytes | None:
    """The content of the field `name` of a multipart body, or None."""
    found = fields(body, name)
    return found[0] if found else None


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes = b"", content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode())

    def do_GET(self):  # noqa: N802
        if self.path == "/health":
            self._json(200, {"status": "ok"})
        elif self.path == "/api/isalive":
            self._send(200, b"true", "text/plain")
        else:
            self._json(404, {"detail": "Not Found"})

    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
        if not self.headers.get("Content-Type", "").startswith("multipart/form-data"):
            self._json(422, {"detail": "a form"})
        elif self.path == "/v1/convert/file":
            self.convert(body)
        elif self.path == "/api/processFulltextDocument":
            document = field(body, "input")
            if not document or not document.startswith(b"%PDF"):
                self._send(400, b"[BAD_INPUT_DATA] not a PDF", "text/plain")
                return
            title = (texts_of(document) or [""])[0].split("  ")[0][:80]
            self._send(200, TEI.format(title=title).encode(), "application/xml")
        elif self.path in ("/forms/chromium/convert/html", "/forms/libreoffice/convert"):
            if field(body, "files") is None:
                self._send(400, b"no files", "text/plain")
            else:
                self._send(200, PDF, "application/pdf")
        else:
            self._json(404, {"detail": "Not Found"})

    def convert(self, body: bytes) -> None:
        document = field(body, "files")
        if document is None:
            self._json(422, {"detail": "files is required"})
            return
        pages = texts_of(document) if document.startswith(b"%PDF") else [document.decode("utf-8", "replace")]
        if not any(p.strip() for p in pages):
            self._json(200, {"document": {"md_content": "", "json_content": None}, "status": "failure",
                             "errors": ["nothing to read"], "processing_time": 0.01})
            return
        placeholder = (field(body, "md_page_break_placeholder") or b"").decode() or "\n\n"
        md = placeholder.join(p for p in pages)
        structured = {"pages": {str(n): {"size": {"width": 595.0, "height": 842.0}, "page_no": n}
                                for n in range(1, len(pages) + 1)},
                      "texts": [{"self_ref": f"#/texts/{n - 1}", "label": "text", "text": text,
                                 "prov": [{"page_no": n, "bbox": {"l": 56, "t": 790, "r": 539, "b": 770,
                                                                  "coord_origin": "BOTTOMLEFT"}}]}
                                for n, text in enumerate(pages, start=1) if text.strip()],
                      "tables": [], "pictures": []}
        wants_json = b"json" in fields(body, "to_formats")
        self._json(200, {"document": {"md_content": md, "json_content": structured if wants_json else None},
                         "status": "success", "errors": [], "processing_time": 0.01})

    def log_message(self, *args):
        pass


def start() -> tuple[str, ThreadingHTTPServer]:
    """The double on a free port: (its address, its server)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}", server
