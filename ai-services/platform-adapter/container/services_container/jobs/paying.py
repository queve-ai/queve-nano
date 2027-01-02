"""The models, asked for a job: with the key of who ordered it, in the project that they chose, whether they are here or not
(payers.py). At most so many requests at once for all the jobs (`limit`), so that what a person waits for finds room; and, where the
platform has it, as those that give way (service_tier of queve-nano: half its price, and only when there is room)."""

from __future__ import annotations

import contextlib
import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import httpx
from queve_common.marking import label
from queve_common.texts import Texts
from queve_service.errors import QueveError

import adapter as adapters

from .. import texts
from ..payers import Payers

t = Texts(Path(__file__).resolve().parents[1])

# How long whoever has been checked is taken as good, within the same part: a long job does not ask for its project in each request.
CHECKED = 60
TIMEOUT = httpx.Timeout(1800, connect=10)
CHATS = ("chat/completions", "completions")
IMAGES, SPEECH = "images/generations", "audio/speech"


def with_options(body: dict, options: Mapping[str, Any], text: str) -> dict:
    """A request with what its model needs besides (SERVICES_MODEL_OPTIONS), which wins; «$input» there is the text of the request."""
    found = dict(body)
    for name, value in options.items():
        found[name] = with_options(found.get(name) or {}, value, text) if isinstance(value, Mapping) else text if value == "$input" else value
    return found


def made_body(path: str, body: dict) -> dict:
    """A request of images or of voice as its model takes it: without the fields of queve, and with the notice that one of them asks for."""
    found = {name: value for name, value in body.items() if name not in ("stream", "service_tier", label.FIELD)}
    return label.speech(found) if path == SPEECH and body.get(label.FIELD) is True else found


class Ended(Exception):
    """The job cannot go on, for this reason, which its person reads."""

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.message, self.code = message, code


class Later(Exception):
    """What is behind does not answer now: again, in so many seconds. With `error`, it did answer: a step that failed, which may be
    of the moment, and which is tried only a few times."""

    def __init__(self, seconds: float = 0, busy: bool = False, error: str = ""):
        super().__init__("later")
        self.seconds, self.busy, self.error = seconds, busy, error


class Payer:
    """Who pays the requests of a job."""

    def __init__(self, job, key: str, payers: Payers):
        self._job, self._own, self._payers = job, key, payers
        self._lock, self._key, self._until, self._dead = threading.Lock(), "", 0.0, ""

    @property
    def of_a_service(self) -> bool:
        """Whether a service asks. What somebody orders directly to the models has none."""
        return bool(self._job.service)

    def key(self) -> str:
        """Its key now; Ended if there is none that counts."""
        if self._job.via == "key":
            if self._dead:
                raise Ended(texts.WORK_WITHOUT_KEY, "key_ended")
            return self._own
        with self._lock:
            if time.monotonic() > self._until:
                try:
                    self._key = self._payers.for_work(self._job.subject, self._job.project, self._dead).key
                except QueveError as e:
                    if e.status >= 500:
                        raise Later from None
                    raise Ended(e.message, e.code) from None
                except httpx.HTTPError:
                    raise Later from None
                self._until = time.monotonic() + CHECKED
            return self._key

    def refused(self, key: str) -> None:
        """The platform does not take that key any more."""
        with self._lock:
            if key == self._key or self._job.via == "key":
                self._dead, self._until = key, 0.0


class Models:
    def __init__(self, adapter: adapters.Adapter, limit: int, gives_way: bool, options: Mapping[str, Mapping[str, Any]] | None = None):
        self._adapter, self._room, self._gives_way = adapter, threading.BoundedSemaphore(limit), gives_way
        self._options = options or {}

    @contextlib.contextmanager
    def turn(self, go_on: Callable[[], None]) -> Iterator[None]:
        """One of the requests at once. `go_on` raises if there is nothing to wait for any more."""
        while not self._room.acquire(timeout=1):
            go_on()
        try:
            go_on()
            yield
        finally:
            self._room.release()

    def body(self, path: str, body: dict, now: bool) -> dict:
        """A request as it goes on: whole at once, and giving way unless somebody waits for it."""
        body = {name: value for name, value in body.items() if name not in ("stream", "stream_options", "priority", "service_tier")}
        if self._gives_way and not now and path in CHATS:
            body["service_tier"] = "flex"
        if path in (IMAGES, SPEECH):
            body = made_body(path, body)
            body = with_options(body, self._options.get(str(body.get("model")), {}), body.get("input", body.get("prompt", "")))
        return body

    def form(self, path: str, content_type: str, content: bytes, now: bool) -> bytes:
        """The same of a form, that of a recording to transcribe: another field, before the others."""
        boundary = re.search(r'boundary="?([^";]+)', content_type)
        if not self._gives_way or now or path != "audio/transcriptions" or not boundary:
            return content
        return f'--{boundary[1]}\r\nContent-Disposition: form-data; name="service_tier"\r\n\r\nflex\r\n'.encode() + content

    @staticmethod
    def untimed(content_type: str, content: bytes, found: httpx.Response) -> bytes:
        """The form of a recording for a model that has refused to say when each phrase is said (some of vLLM): without asking it. Empty,
        if that was not why it refused."""
        boundary = re.search(r'boundary="?([^";]+)', content_type)
        if found.status_code != 400 or b"verbose_json" not in found.content or not boundary:
            return b""
        head, file, rest = content.partition(b"filename=")
        asks = rb'\r\n\r\nverbose_json\r\n'
        if not re.search(asks, head):
            return b""
        without = re.sub(b"--" + re.escape(boundary[1].encode()) + rb'\r\n[^\r]*name="timestamp_granularities\[\]"\r\n\r\n[^\r]*\r\n', b"", head)
        return re.sub(asks, b"\r\n\r\njson\r\n", without) + file + rest

    @contextlib.contextmanager
    def ask(self, payer: Payer, path: str, **sent) -> Iterator[httpx.Response]:
        """The answer of a model, its content still to be read: an answer, or an error that is of this request alone. What is of the
        key, or of nobody answering, is Ended or Later."""
        if ("POST", path) not in adapters.MODELS:
            raise Ended(t("This platform does not have the route «{0}» of the models.", path[:60]), "not_implemented")
        for again in (True, False):
            key = payer.key()
            used = key or self._adapter.config.openai_key
            sent["headers"] = {**sent.get("headers", {}), **({"Authorization": f"Bearer {used}"} if used else {}),
                               **(self._adapter.config.as_a_service() if payer.of_a_service else {})}
            try:
                with self._adapter.client.stream("POST", f"{self._adapter.config.openai_url}/{path}", timeout=TIMEOUT, **sent) as found:
                    if found.status_code == 401 and key and again:
                        payer.refused(key)
                        continue
                    self._check(found, key)
                    yield found
                    return
            except httpx.TransportError as e:
                raise Later from e

    def _check(self, found: httpx.Response, key: str) -> None:
        status = found.status_code
        if status == 401:
            raise Ended(texts.WORK_WITHOUT_KEY, "key_ended") if key else Later
        if status == 429 or status >= 500:
            said = found.headers.get("Retry-After", "")
            raise Later(float(said) if said.isdigit() else 0, busy=status == 429)
        if status in (400, 402, 403, 422):
            found.read()
            self._refused(status, found.text, key)

    def _refused(self, status: int, said: str, key: str) -> None:
        """What a refusal means for the job, by its text; the others are of this request alone."""
        if status != 403:
            if adapters.spent(said):
                raise Ended(self._adapter.ended(key, adapters.over(said)), "quota_exceeded")
        elif adapters.withdrawn(said) or not key:
            raise Later
        else:
            raise Ended(texts.WORK_REFUSED, "model_refused")
