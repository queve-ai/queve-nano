"""The parts that this process does not run itself (to cut an audio, to read a PDF…): a container of queve_common.executors does, by its
API of HTTP (GET /v1/steps, POST /v1/steps/<step>, DELETE /v1/parts/<id>). SERVICES_EXECUTORS says where they are, and SERVICES_TOOLS, the
other things that their steps use, by the name of their resource.

An executor gets no key and reaches nothing by itself: it reads its input, leaves its output and asks the models at addresses of this
process (SERVICES_INTERNAL_URL, by the network of Docker), each with the token of that part, which stops counting when the part ends."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import httpx
from queve_common.texts import Texts
from queve_service.errors import QueveError

from vault import PART, Vault

from .models import Part
from .paying import Ended, Later
from .store import Store

t = Texts(Path(__file__).resolve().parents[1])

log = logging.getLogger("queve.services")

STEPS_SECONDS = 60
RUNS = httpx.Timeout(4 * 3600, connect=10)
TOKEN_SECONDS = 24 * 3600


class Executors:
    def __init__(self, urls: list[str], tools: Mapping[str, str], here: str, vault: Vault, store: Store,
                 models: Mapping[str, str]):
        self._urls, self._tools, self._here, self._vault, self._store = urls, tools, here, vault, store
        self._models = models                   # {use: model}: a part says «stt», and its server knows it by its name
        self._client = httpx.Client(timeout=10, trust_env=False)
        self._steps: dict[str, tuple[float, frozenset[str]]] = {}
        self._marks: dict[str, bool] = {}
        self.unanswered: dict[int, float] = {}          # the parts for which a model did not answer now, and when it said to ask again

    def close(self) -> None:
        self._client.close()

    def runs(self, kind: str) -> str:
        """The executor of a step, "" if none has it. One that does not answer is Later: maybe it is its own."""
        away = False
        for url in self._urls:
            try:
                if kind in self._steps_of(url):
                    return url
            except (httpx.HTTPError, ValueError, KeyError):
                away = True
        if away:
            raise Later
        return ""

    def _steps_of(self, url: str) -> frozenset[str]:
        until, steps = self._steps.get(url, (0.0, frozenset()))
        if time.monotonic() > until:
            found = self._client.get(f"{url}/v1/steps")
            found.raise_for_status()
            steps, self._marks[url] = frozenset(found.json()["steps"]), found.json().get("marks") is True
            self._steps[url] = time.monotonic() + STEPS_SECONDS, steps
        return steps

    def marks(self) -> bool:
        """Whether the marks of what is generated with AI are put here: those of the answers of the models (content.mark), and in each
        executor. One that does not answer now is as it was the last time."""
        there = False
        for url in self._urls:
            try:
                there = "content.mark" in self._steps_of(url) or there
            except (httpx.HTTPError, ValueError, KeyError):
                there = "content.mark" in self._steps.get(url, (0.0, frozenset()))[1] or there
        return there and all(self._marks.get(url) for url in self._urls)

    def _address(self, part: Part, what: str) -> str:
        token, _ = self._vault.token({"part": part.pk}, PART, TOKEN_SECONDS)
        return f"{self._here}/work/{token}/{what}"

    def _slots(self, part: Part) -> tuple[dict, dict]:
        """Where the step finds what does its part, a tool or a model, and the other tools."""
        tools = {resource: {"url": address} for resource, address in self._tools.items()}
        if part.resource in tools:
            tools[part.resource]["server"] = part.resource      # its kind: a step that more than one can do looks at it
        slot = tools.get(part.resource) or ({} if part.resource == "cpu" else {"url": self._address(part, "v1"),
                                                                                         "model": self._models.get(part.resource, part.resource)})
        # What describes the figures of a document, and what reads its scanned pages: its step looks for them among the slots.
        for seeing in {part.params.get("figures_model"), part.params.get("pages_model")} - {None, ""}:
            tools[seeing] = {"resource": seeing, "url": self._address(part, "v1")}
        return slot, tools

    def run(self, part: Part, stopped: Callable[[], bool]) -> tuple[str, dict]:
        """The output of a part and what it used; Ended, if it cannot be done."""
        url = self.runs(part.kind)
        if not url:
            raise Ended(nobody(part.kind), "step_absent")
        name = f"parts/{part.seq:05d}.out"
        slot, tools = self._slots(part)
        body = {"part": {"id": part.pk, "seq": part.seq, "kind": part.kind, "resource": part.resource, "params": part.params, "units": part.units},
                "input_url": self._address(part, "input") if part.input else None, "output_url": self._address(part, "output"),
                "slot": slot, "slots": tools, "models_key": "", "vllm_priority": 10}
        self.unanswered.pop(part.pk, None)
        try:
            found = self._client.post(f"{url}/v1/steps/{part.kind}", json=body, timeout=RUNS)
            said = found.json()
        except (httpx.TransportError, ValueError):
            raise Later from None
        if found.status_code == 200:
            return (name if said.get("output") else ""), dict(said.get("usage") or {})
        if (seconds := self.unanswered.pop(part.pk, None)) is not None and said.get("retryable"):
            raise Later(seconds)            # the step only knows that a request failed: it is not its own
        raise self._refused(part, found.status_code, said)

    @staticmethod
    def _refused(part: Part, status: int, said: dict) -> Exception:
        """What an executor answers that is not an output: Later, if it is worth trying again, or Ended."""
        if status == 503 or said.get("retryable"):
            log.warning("a part of %s is tried again: its executor answers %s", part.kind, status)
            own = "" if status == 503 or said.get("unreachable") else _shown(said.get("error") or "error")
            return Later(float(said.get("back_off") or 0), busy=status == 503, error=own)
        return Ended(_shown(said.get("error") or "") or t("The step «{0}» has failed.", part.kind), "")

    def cancel(self, part_id: int | None = None) -> None:
        """What runs of a part, or, when this process starts, what the former one left running."""
        for url in self._urls:
            try:
                self._client.delete(f"{url}/v1/parts" + (f"/{part_id}" if part_id is not None else ""))
            except httpx.HTTPError:
                log.info("an executor does not answer")

    def part_of(self, token: str) -> Part:
        """The part of an address that an executor asks, while it runs."""
        claims = self._vault.claims(token, PART)
        part = Part.objects.select_related("job").filter(pk=claims["part"], status=Part.Status.LEASED).first() if claims else None
        if part is None or not part.job.is_active:
            raise QueveError(404, t("It does not exist."), "not_found")
        return part


def _shown(error) -> str:
    """What a step says of why it failed, without the addresses: they carry the token of the part."""
    return re.sub(r"https?://[^\s'\"]+", "…", str(error))[:500]


def nobody(kind: str) -> str:
    return t("There is nothing here that does «{0}»: its executor is missing, which whoever administers this place adds.", kind)
