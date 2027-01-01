"""Which of the models of the services can answer now, as queve-nano says it (GET /api/v1/availability), and what it means for each
service. A model may be:

    here       some machine has it, or nobody says how it is: another platform, or an older queve-nano
    stopped    it is installed, and no machine has it now: they are off, or lent
    missing    it is not installed: no model for that use, or its name is not in the platform

A service without one that it needs is not offered. If it is stopped, what may wait is ordered all the same, and is done when there is a
machine (CAN_WAIT; runner.py does not start it before); the rest says it, and answers when it can. Without one of those that it can do
without, it is offered, and says to who manages the project what is worse (WORSE)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx

import adapter as adapters
import sources

from . import texts

log = logging.getLogger("queve.services")

HERE, STOPPED, MISSING = "here", "stopped", "missing"
# What is ordered and goes on without its person: a queue, or a batch of the platform.
CAN_WAIT = ("documents", "image", "speech", "transcription", "music", "video")
# A machine that starts again takes less: nobody is told.
NOTICED = 120
KEPT = 10                       # seconds that an answer is good
OLD = 120                       # and how long the last one is, if nobody answers
TIMEOUT = httpx.Timeout(5)
# What is worse without each model that a service can do without.
WORSE = {"embedding": "WORSE_EMBEDDING", "rerank": "WORSE_RERANK", "tts": "WORSE_TTS", "music": "WORSE_MUSIC", "reasoning": "WORSE_REASONING",
         "stt": "WORSE_STT"}
# The manifest of the chat names everything that it may use, and only needs this one.
NEEDED = {"chat": ("chat",)}


@dataclass(frozen=True)
class State:
    """`state`: how a service is. `notice`: what whoever opens it reads. `worse`: what its managers do."""

    state: str = HERE
    notice: str = ""
    worse: tuple[str, ...] = ()
    lacking: tuple[str, ...] = field(default=())        # the uses without a model, for the administrator


class Availability:
    def __init__(self, client: httpx.Client, config: adapters.Config, clock: Callable[[], float] = time.monotonic):
        self._client, self._config, self._clock = client, config, clock
        self._url = f"{sources.own_api(config.openai_url)}/availability"
        self._lock = threading.Lock()
        self._known: dict[str, dict] | None = None
        self._asked = self._answered = float("-inf")

    def known(self) -> dict[str, dict] | None:
        """What is said of each model, by its name. None: nobody says it."""
        if not self._config.service_token:
            return None
        with self._lock:
            now = self._clock()
            if now - self._asked >= KEPT:
                self._asked = now
                try:
                    found = self._client.get(self._url, headers=self._config.as_a_service(), timeout=TIMEOUT)
                    found.raise_for_status()
                    self._known, self._answered = {str(model["id"]): model for model in found.json()["data"]}, now
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                    log.warning("the platform does not say which models answer: %s", type(e).__name__)
            return self._known if now - self._answered < OLD else None

    def of(self, model: str, noticed: bool = False) -> str:
        """How a model is. `noticed`: as people are told, who do not read what lasts a moment."""
        known = self.known()
        if known is None:
            return HERE
        said = known.get(model)
        if said is None:
            return MISSING
        return STOPPED if said.get("available") is False and (not noticed or (said.get("seconds") or 0) >= NOTICED) else HERE

    def stopped(self, resources: Iterable[str]) -> set[str]:
        """Those of some resources of parts, by the name of their use or of their model, that nobody can do now."""
        if self.known() is None:
            return set()
        return {name for name in resources if self.of(self._config.models.get(name, name)) == STOPPED}

    def _use(self, use: str, noticed: bool) -> str:
        """How a use is: by the best of the models that serve it."""
        states = {self.of(model, noticed) for model in adapters.serving(use, self._config.models)}
        return next((state for state in (HERE, STOPPED) if state in states), MISSING)

    def service(self, said: Mapping[str, Any], noticed: bool = True) -> State:
        """How a [[service]] of a manifest is."""
        name = str(said["id"])
        uses = [use for use in said.get("uses", ()) if adapters.of_a_model(use) and use != "agent"]
        needed = NEEDED.get(name) or [use for use in uses if use not in said.get("optional_uses", ())]
        states = {use: self._use(use, noticed) for use in uses}
        worst = next((state for state in (MISSING, STOPPED) if state in {states.get(use) for use in needed}), HERE)
        lacking = tuple(use for use, state in states.items() if state != HERE)
        if worst == MISSING:
            return State(MISSING, texts.NOT_INSTALLED, lacking=lacking)
        notice = "" if worst == HERE else texts.DONE_LATER if name in CAN_WAIT else texts.STOPPED_NOW
        worse = [getattr(texts, WORSE[use.removeprefix("model:")]) for use in lacking if use not in needed and use.removeprefix("model:") in WORSE]
        return State(worst, notice, tuple(worse), lacking)
