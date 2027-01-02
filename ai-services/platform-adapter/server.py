"""The adapter as a service apart, by HTTP: what a request of WSGI brings, to adapter.py, and its answer back.

    gunicorn "server:make()" --worker-class gthread      (Dockerfile)

One process: the audit and the token of Keycloak are of it."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from http import HTTPStatus
from urllib.parse import quote

import httpx

import adapter

MAX_BODY = 64 * 1024 * 1024


def application(platform: adapter.Adapter):
    def answer(environ, start_response):
        # Without a length, what comes in pieces: gunicorn says where it ends.
        size = int(environ.get("CONTENT_LENGTH") or MAX_BODY + 1)
        body = environ["wsgi.input"].read(size) if size <= MAX_BODY or not environ.get("CONTENT_LENGTH") else None
        if body is None or len(body) > MAX_BODY:
            start_response("413 Content Too Large", [("Content-Length", "0"), ("Connection", "close")])
            return []
        headers = {name[5:].replace("_", "-"): value for name, value in environ.items() if name.startswith("HTTP_")}
        if environ.get("CONTENT_TYPE"):
            headers["Content-Type"] = environ["CONTENT_TYPE"]
        path = quote(environ["PATH_INFO"].encode("latin-1"))
        # As bytes: a header may have what is not ASCII, which no credential has.
        request = httpx.Request(environ["REQUEST_METHOD"], f"http://adapter{path}", content=body,
                                headers=[(k.encode(), v.encode("latin-1")) for k, v in headers.items() if k != "CONTENT-LENGTH"])
        found = platform.handle(request)
        start_response(f"{found.status_code} {HTTPStatus(found.status_code).phrase}",
                       [(k, v) for k, v in found.headers.items() if k != "transfer-encoding"])
        return found.stream         # closed by the server; what fails while it is read cuts the connection
    return answer


def make(environ: Mapping[str, str] = os.environ):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config, client = adapter.load(environ), adapter.client_of_the_platform()
    return application(adapter.Adapter(config, adapter.source_of(environ, config, client), client))
