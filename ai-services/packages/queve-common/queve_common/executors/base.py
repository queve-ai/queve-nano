"""What a step of a part gets and gives (docs/design/custom-services.md, 2.5): a handler gets the context of the part
and returns the path of its result (or None) and what it consumed.

Handlers raise Permanent for errors that a retry would not fix (an input that is not valid); any other exception lets
the service retry the part, on another worker if there is one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx


def _never() -> bool:
    return False


class Permanent(Exception):
    pass


class Busy(Exception):
    """What runs the part does not take it now, for a reason that is not of the part (a deployment that its owner lends only
    while idle): it goes back to the queue without spending an attempt, and that deployment rests (`seconds`, if it said
    for how long)."""

    def __init__(self, message: str, seconds: float = 0):
        super().__init__(message)
        self.seconds = seconds


class Cancelled(Exception):
    """The service no longer lends the part (its job was cancelled): a long part stops at once."""


@dataclass
class Context:
    """The part that a step runs. What any step needs: the part (its params), its input, the slot of its server
    (slot["url"], the address of the engine), its work folder and output, the client of the model servers with their
    key, and whether it was cancelled. What only the steps of the platform use (the admission queue of the door, the
    priority of vLLM and the other slots of the node) is at the end; a GPU service does not need it
    (docs/backlog/independent-services.md, 13.10)."""
    part: dict
    input: Path | None
    slot: dict
    work: Path
    models: httpx.Client          # client for the model servers (with MODEL_SERVERS_KEY)
    vllm_priority: int = 10
    # True once the service refuses to renew the lease: the job was cancelled, or the part was
    # lost. Long parts (video, music) look at it while they wait for their engine.
    cancelled: Callable[[], bool] = _never
    # Every slot of this worker, by name: where it reaches the server of another model than that of
    # its part (the figures of a conversion).
    slots: dict = field(default_factory=dict)
    # The key of the model servers, which the agent gives with each part (MODEL_SERVERS_KEY of the agent).
    models_key: str = ""

    @property
    def params(self) -> dict:
        return self.part.get("params") or {}

    def output(self, name: str = "result") -> Path:
        return self.work / name

    # The admission queue of the door: when the service has one in front of the model of the part, the part says
    # where it is, its ticket (the lane, the priority, the project and the person, which the worker never reads) and
    # the name of the model in the gateway, behind the door. Otherwise, straight to the server of the slot, with the
    # name that server knows (docs/design/custom-services.md, 4.10).

    @property
    def unsigned(self) -> bool:
        """Whether queve signs what this part generates once the node hands it in (docs/design/content-marking.md, 2.5):
        the step gives it back as its model made it, without marks. The service says it with the part; a step never
        decides it, and without it what cannot be marked here does not leave (marking.MarkingUnavailable)."""
        return self.part.get("unsigned") is True

    @property
    def model_url(self) -> str:
        return (self.part.get("queue") or {}).get("url") or self.slot["url"]

    @property
    def queue_headers(self) -> dict:
        return (self.part.get("queue") or {}).get("headers") or {}

    @property
    def extra_body(self) -> dict:
        """What the service adds to the body of a request to the model of the part (the priority for a vLLM of others)."""
        return (self.part.get("queue") or {}).get("body") or {}

    def model(self, served: str) -> str:
        """The model to ask for: its name in the gateway through the queue, or `served`, the one of its server."""
        return (self.part.get("queue") or {}).get("model") or served


def provider_model(model: str) -> str:
    """The model of a slot without the provider of LiteLLM (openai/…), with which the environments wrote the models of
    Speaches until 05/12/2026: the name that its server knows."""
    return model.split("/", 1)[1] if model.startswith("openai/") else model


Handler = Callable[[Context], tuple[Path | None, dict]]
# The steps of this process, by name ("<module>.<step>"): those of the modules imported.
HANDLERS: dict[str, Handler] = {}
# Those that make the final file of a job and mark it as generated with AI (queve_common.marking): a process without
# the signer does not offer them (Executor.steps), so a node without its key never takes them.
MARKING: set[str] = set()
# Those that give what a model generated: a process without the signer offers them and says so (Executor.unsigned), and
# queve signs their results on its servers before anyone gets them (docs/design/content-marking.md, 2.5).
GENERATING: set[str] = set()


def handler(kind: str, *, marks: bool = False, generates: bool = False):
    def register(fn):
        HANDLERS[kind] = fn
        if marks:
            MARKING.add(kind)
        if generates:
            GENERATING.add(kind)
        return fn
    return register
