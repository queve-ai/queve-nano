"""The side of the executor (queve_common.executors): a request to the engine of the slot of a part, its wait and its
file (docs/design/video-audio.md, 4). The parts of an engine last minutes: the step polls the engine, and if the
service stops lending the part (the job was cancelled) it cancels the request in the engine, which ends its model
process at once."""

from __future__ import annotations

import logging
import os
import time

import httpx

from ..executors import Cancelled, Context, Permanent

log = logging.getLogger("executors.engine")

POLL_SECONDS = float(os.environ.get("WORKER_ENGINE_POLL_SECONDS", "5"))


def _failure(job: dict) -> Exception:
    """What a request that its engine did not finish is for its part."""
    kind, error = job.get("error_kind") or "", job.get("error") or job["status"]
    if kind in ("invalid", "nan"):
        return Permanent(f"the engine could not make it ({kind}): {error}")
    if kind == "load":
        # As a server that is down: the slot asks for no more parts until its engine is healthy again.
        return httpx.ConnectError(f"the engine has no model: {error}")
    return RuntimeError(f"the engine failed ({kind}): {error}")   # retryable: oom, crash


def engine_request(ctx: Context, payload: dict, name: str):
    """Send a request to the engine of the slot, wait for it and download its file."""
    base = ctx.slot["url"].rstrip("/")
    r = ctx.models.post(f"{base}/v1/jobs", json=payload)
    if r.status_code == 409:
        # Only this worker uses the engine, one part at a time: what is still running there was
        # left by an attempt of a part that the service has given back to the queue.
        current = (r.json().get("error") or {}).get("current")
        log.warning("engine %s busy with %s, left by an earlier attempt: cancelling it", base, current)
        if current:
            ctx.models.delete(f"{base}/v1/jobs/{current}")
        r = ctx.models.post(f"{base}/v1/jobs", json=payload)
    if r.status_code == 400:
        raise Permanent(f"the engine refused the request: {(r.json().get('error') or {}).get('message')}")
    r.raise_for_status()
    job_id = r.json()["id"]
    try:
        while True:
            if ctx.cancelled():
                raise Cancelled()
            state = ctx.models.get(f"{base}/v1/jobs/{job_id}")
            if state.status_code == 404:
                raise RuntimeError("the engine forgot the request (restarted?)")
            state.raise_for_status()
            job = state.json()
            if job["status"] == "done":
                break
            if job["status"] in ("failed", "cancelled"):
                raise _failure(job)
            time.sleep(POLL_SECONDS)
        out = ctx.output(name)
        with ctx.models.stream("GET", f"{base}/v1/jobs/{job_id}/result") as result:
            result.raise_for_status()
            with out.open("wb") as f:
                for chunk in result.iter_bytes():
                    f.write(chunk)
        return out, job.get("info") or {}
    finally:
        # Done: the engine forgets it and its file. Cancelled, failed or interrupted: the engine
        # must not go on with it (it ends its model process).
        try:
            ctx.models.delete(f"{base}/v1/jobs/{job_id}")
        except httpx.HTTPError:
            pass
