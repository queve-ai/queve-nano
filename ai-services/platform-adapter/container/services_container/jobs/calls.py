"""The two types of job that no service declares: a request to a model (`call`), and a batch of them (`batch`), which a page or a program
orders at the API of the models, as in queve (config/api/queve-v1.yaml):

    POST /api/openai/v1/images/generations, /audio/speech     202 and its job, with `Prefer: respond-async`; its answer, in
                                                              GET /api/queve/v1/jobs/{id}/response
    POST, GET /api/openai/v1/batches; GET …/{id}; POST …/{id}/cancel      with the requests in its body, or in a file

Here nobody waits for the answer in the same request, though it asks to (`wait=`). A few images or a short voice are asked to their model at
once (offers.at_once; batch.py), and tried again if it is cold or busy; the rest goes in a batch of the platform, if it has them (away.py). What was made is also a file of the job, which its page gives: an image, a voice, or a ZIP of several."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from queve_common import jobs as sdk

import adapter as adapters

from queve_common.texts import Texts

from .away import IMAGES, SPEECH
from .models import Job, Part
from .types import Type

if TYPE_CHECKING:
    from .work import Work

t = Texts(Path(__file__).resolve().parents[1])


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


CALL, BATCH = "call", "batch"
LABELS = {IMAGES: later("Images"), SPEECH: later("Voice")}
TYPES = {
    CALL: Type(CALL, "", pattern="single", label=later("Request to a model"), id_prefix="call_", max_active=20, noun=later("requests")),
    BATCH: Type(BATCH, "", pattern="single", label=later("Batch of requests"), id_prefix="batch_", in_jobs_api=False, max_active=20, noun=later("batches"))}
RUN, MARK = "batch.run", "content.mark"
# What a batch may ask: what goes to a model with a JSON.
ENDPOINTS = sorted(path for method, path in adapters.MODELS if method == "POST" and path != "audio/transcriptions")
MAX_LINES = 1000
IMAGE_TYPES = ("image/png", "image/jpg", "image/webp")
MIMES = {"mp3": "audio/mpeg", "opus": "audio/ogg", "wav": "audio/wav", "flac": "audio/flac", "aac": "audio/aac"}


def label(job: Job) -> str:
    return t(LABELS.get(job.params.get("path", "").removeprefix("/v1/"), TYPES[job.type].label))


def summary(job: Job) -> dict:
    """What `details` says of it: never what was asked, nor the answer."""
    p = job.params
    return {"call": {"method": "POST", "path": p.get("path"), "model": p.get("model"), "status": job.state.get("status")}} if job.type == CALL else {}


def part_of(path: str, model: str, count: int, input_path: str, at_once: bool) -> sdk.PartSpec:
    return sdk.PartSpec(kind=RUN, resource=model, params={"endpoint": path, "at_once": at_once}, input_path=input_path, units=count)


def extension(image: bytes) -> str:
    return "jpg" if image.startswith(b"\xff\xd8") else "webp" if image[8:12] == b"WEBP" else "png"


def made(record: dict) -> list[tuple[str, bytes]]:
    """What an answer brings: (extension, content) of each image, or of its voice."""
    body = record["response"]["body"]
    if not isinstance(body, dict) or record["error"]:
        return []
    if isinstance(audio := body.get("audio"), dict):
        return [(audio["format"], base64.b64decode(audio["data"]))]
    images = [base64.b64decode(i["b64_json"]) for i in body.get("data") or [] if isinstance(i, dict) and i.get("b64_json")]
    return [(extension(image), image) for image in images]


class Hooks(sdk.JobHooks):
    """What is done with the answers: they are marked, if this place marks what it generates, and their files are made."""

    def __init__(self, work: Work):
        self._work, self.refused = work, ""

    def finish(self, job: Job) -> sdk.PartSpec | None:
        parts = {part.kind: part for part in Part.objects.filter(job=job, status=Part.Status.DONE)}
        path = job.params["path"].removeprefix("/v1/")
        if MARK not in parts and path in LABELS and self._work.marks():
            return sdk.PartSpec(kind=MARK, resource="cpu", input_path=parts[RUN].output, params={
                "generator": RUN, "family": "image" if path == IMAGES else "tts", "model": job.params["model"]})
        self._deliver(job, (parts.get(MARK) or parts[RUN]).output)
        return None

    def records(self, job: Job, name: str) -> Iterator[dict]:
        with self._work.store.open(f"{self._work.store.of_job(job)}/{name}") as source:
            for line in io.BufferedReader(source, 1024 * 1024):
                if line.strip():
                    yield json.loads(line)

    def _deliver(self, job: Job, output: str) -> None:
        """`images` in its state: where each one is in the ZIP, which does not compress them, for its page (views.image)."""
        store, base = self._work.store, self._work.store.of_job(job)
        failed, files, index, images, first = 0, 0, [], [], ""
        single: tuple[str, bytes] | None = None
        with zipfile.ZipFile(out := io.BytesIO(), "w", zipfile.ZIP_STORED) as z:
            for record in self.records(job, output):
                if record["error"]:
                    failed, first = failed + 1, first or record["error"]["message"]
                for n, (kind, content) in enumerate(made(record), 1):
                    single, files = (kind, content), files + 1
                    name = f"{record['custom_id']}-{n}.{kind}".replace("/", "_").replace("\\", "_")
                    z.writestr(name, content)
                    if f"image/{kind}" in IMAGE_TYPES:
                        images.append([out.tell() - len(content), len(content), f"image/{kind}"])
                    index.append({"file": name, "request": record["custom_id"]})
            z.writestr("index.json", json.dumps(index, ensure_ascii=False, indent=2))
        total = job.params["requests"]["total"]
        if failed == total:
            self.refused = first
            raise sdk.Refused(first)
        job.params = {**job.params, "requests": {"total": total, "completed": total - failed, "failed": failed}}
        kind, content = single if single and files == 1 else ("zip", out.getvalue())
        job.state = {**job.state, "answer": output, "status": 200, "images": images}
        if files:
            store.write(job, f"{base}/result/made.{kind}", [content])
            job.results = {kind: f"result/made.{kind}"}
        else:                               # texts, numbers: as they came
            job.results = {"jsonl": output}


def batch_json(job: Job) -> dict:
    """A batch as the API of OpenAI says it, and queve (portal/jobs/calls/batches)."""
    status = {Job.Status.COMPLETED: "completed", Job.Status.FAILED: "failed", Job.Status.CANCELLED: "cancelled", Job.Status.EXPIRED: "expired",
              Job.Status.QUEUED: "validating", Job.Status.MERGING: "finalizing"}.get(Job.Status(job.status), "in_progress")
    counts, ended = job.params["requests"], int(job.finished_at.timestamp()) if job.finished_at else None
    answered = sum(Part.objects.filter(job=job, kind=RUN).values_list("lines_done", flat=True))
    return {"id": job.id, "object": "batch", "endpoint": job.params["path"], "model": job.params["model"],
            "errors": {"object": "list", "data": [{"code": job.error_code or "failed", "message": job.error}]} if job.error else None,
            "input_file_id": f"file-input-{job.id}", "completion_window": "24h", "status": status,
            "output_file_id": f"file-output-{job.id}" if status == "completed" else None, "error_file_id": None,
            "created_at": int(job.created_at.timestamp()), "in_progress_at": int(job.started_at.timestamp()) if job.started_at else None,
            "completed_at": ended if status == "completed" else None, "failed_at": ended if status == "failed" else None,
            "cancelled_at": ended if status == "cancelled" else None,
            "request_counts": {"completed": answered, "failed": 0, **counts}, "metadata": job.state.get("metadata")}
