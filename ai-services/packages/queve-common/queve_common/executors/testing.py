"""A step run alone, without the agent nor the HTTP of the files (the tests of an executor:
gpu-services/<name>/tests/). The same context as the server gives it."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx

from .base import HANDLERS, Context


@dataclass
class Outcome:
    output: bytes | None
    usage: dict


def run_step(step: str, data: bytes | None = None, *, params: dict | None = None, slot: dict | None = None,
             slots: dict | None = None, models_key: str = "", transport: httpx.BaseTransport | None = None,
             cancelled=None, part_id: int = 1) -> Outcome:
    """Runs the step `step` (it must be registered: import its module first) on `data`, with the server of its slot
    at slot["url"]; `transport`, the model servers in memory (httpx.MockTransport). Its errors (Permanent, Cancelled,
    any other), as they are."""
    fn = HANDLERS[step]
    work = Path(tempfile.mkdtemp(prefix=f"part-{part_id}-"))
    models = httpx.Client(headers={"Authorization": f"Bearer {models_key}"} if models_key else {},
                          timeout=httpx.Timeout(30, read=600), transport=transport)
    try:
        source = None
        if data is not None:
            source = work / "input"
            source.write_bytes(data)
        ctx = Context(part={"id": part_id, "kind": step, "params": params or {}}, input=source, slot=slot or {},
                      work=work, models=models, slots=slots or {}, models_key=models_key,
                      **({"cancelled": cancelled} if cancelled else {}))
        result, usage = fn(ctx)
        return Outcome(result.read_bytes() if result is not None else None, usage)
    finally:
        models.close()
        shutil.rmtree(work, ignore_errors=True)
