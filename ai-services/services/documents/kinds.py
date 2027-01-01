"""The job types of the library, registered in the jobs service (docs/design/documents.md, 6.1).

- document-convert: one part "document.convert" on the resource "docling", run by the worker of
  the services VM (gpu-services/conversion/executor/convert.py) with docling-serve; a PDF that needs the
  full reading, on the resource "ocr" (the OCR service, docs/design/ocr.md), charged by page. The
  result is the Markdown of the version, which then waits for the review of the lead.
- document-index: parts "batch.run" on the resource "embedding" (the handler of the Batch API
  of the jobs service): the embeddings of the fragments that changed. When they end, the version is
  published.
- document-render: one part "document.render" on the resource "pdf-render" (Gotenberg, by the
  worker of the services VM): the PDF of the viewer (render.py).

The fragments of projects marked "solo en servidores del servicio" do not go to the classrooms,
as every job of the jobs service.

They are types of the SDK (queve_service.hooks.JobType), declared in the manifest with `hooks = true`: queve
leads their jobs and calls their hooks by the calls back (receiver.py). Their hooks see the job and its parts as data
(JobCall), as `Job` and `Part` here, with the names of before; what they change of the job (its params, its state, its
results) goes back in the answer (JobUpdate). All of them are `silent` (the manifest): the library says itself what it
has to.
"""

from __future__ import annotations

import json
import logging
import uuid
from types import SimpleNamespace

from queve_common.jobs import PartSpec
from queve_service import QueveError, hooks

log = logging.getLogger("documents.kinds")


# -- The job and its parts as the hooks see them --------------------------------------------------------------------

class Job:
    """A job as a hook gets it (JobCall.job), with the names of before: its state is `metadata`, its person `person`.
    What is not in the call (its title, when it expires) is read once from the public API."""

    def __init__(self, given: dict, api=None):
        self.id, self.type = str(given["id"]), given.get("type", "")
        self.project, self.person = given.get("project", ""), given.get("subject", "")
        self.status = given.get("status", "")
        self.params = dict(given.get("params") or {})
        self.metadata = dict(given.get("state") or {})
        self.results = dict(given.get("results") or {})
        self.timed_out = bool(given.get("timed_out"))
        self._api, self._full = api, None

    def _whole(self):
        if self._full is None:
            from . import governance

            self._full = governance.Job.of(self._api.get(self.id)) if self._api is not None else governance.Job(self.id)
        return self._full

    def __getattr__(self, name: str):
        """What the call does not carry (its title, when it was made, when it expires…): from the job whole."""
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._whole(), name)


def part_of(given: dict | None):
    """A part as a hook gets it (JobCall.part), with the attributes of before."""
    if given is None:
        return None
    return SimpleNamespace(id=given.get("id"), seq=int(given.get("seq") or 0), kind=given.get("kind", ""),
                           resource=given.get("resource", ""), status=given.get("status", ""),
                           params=dict(given.get("params") or {}), units=given.get("units"),
                           input=given.get("input") or "", output=given.get("output") or "",
                           usage=dict(given.get("usage") or {}), error=given.get("error") or "")


class JobFiles:
    """The files and the parts of the jobs of the call, as the process (JobCall.jobs), with the names of before."""

    def __init__(self, api):
        self.api = api

    def read(self, job, name: str) -> bytes:
        return self.api.read(_id(job), name)

    def write(self, job, name: str, data) -> str:
        return self.api.write(_id(job), name, data)

    def files(self, job, folder: str = "") -> list[str]:
        return self.api.files(_id(job), folder)

    def parts(self, job, kind: str = "") -> list:
        return [part_of(p) for p in self.api.parts(_id(job), kind=kind)]

    def outputs(self, job, kind: str | None = None) -> list:
        """Each part with its output, which is read when it is asked (queve_service.files.JobFile)."""
        return [(part_of(p), output) for p, output in self.api.outputs(_id(job), kind or "")]


def _id(job) -> str:
    return job if isinstance(job, str) else str(job.id)


class Bridge(hooks.JobType):
    """A type of the documents on the hooks of the SDK, written as before: `done(job, part, output)` for one part
    (Single), `on_part_done(job, part)` and `merge(job)` and `on_merge(job, part, output)` for many (MapMerge),
    `finish(job)` for a type that leads itself (Documents), and `notice`, `summary`, `partial` and `preview` for what
    the pages say of it. The parts that a hook returns with their input in bytes are written first as files of the
    job (a part of a hook names its input by its path)."""

    single = False

    # -- What the subclasses write ---------------------------------------------------------------------------------

    def done(self, job, part, output: bytes) -> None:
        return None

    def merge(self, job):
        return None

    # -- The hooks of the SDK --------------------------------------------------------------------------------------

    def _start(self, call):
        self.jobs = JobFiles(call.jobs)
        return Job(call.job, call.jobs)

    def outputs(self, job, kind: str | None = None) -> list:
        return self.jobs.outputs(job, kind)

    def _update(self, job: Job, parts=None) -> hooks.JobUpdate:
        found = None
        if parts is not None:
            found = [self._spec(job, p) for p in (parts if isinstance(parts, (list, tuple)) else [parts])]
        return hooks.JobUpdate(parts=found, params=job.params, state=job.metadata, results=job.results)

    def _spec(self, job: Job, part):
        if isinstance(part, PartSpec) and part.input is not None and not part.input_path:
            data = part.input.encode() if isinstance(part.input, str) else part.input
            path = self.jobs.write(job, f"parts/{part.kind}-{uuid.uuid4().hex[:12]}", data)
            part = PartSpec(kind=part.kind, resource=part.resource, params=part.params, input_path=path,
                            units=part.units)
        return part

    def _refused(self, e) -> QueveError:
        return QueveError(getattr(e, "status", 400), getattr(e, "message", str(e)), getattr(e, "code", "refused"))

    def on_part_done(self, call):
        job = self._start(call)
        found = self.part_done(job, part_of(call.part))
        return self._update(job, found or [])

    def part_done(self, job, part):
        return None

    def finish(self, call):
        job = self._start(call)
        if self.single:
            outputs = self.outputs(job)
            if outputs:
                part, output = outputs[-1]
                self.done(job, part, output.read())
            return self._update(job, [])
        found = self.merge(job) if not hasattr(self, "lead") else self.lead(job)
        return self._update(job, [found] if found is not None else [])

    def on_merge(self, call):
        job = self._start(call)
        if call.part is not None:
            self.merged(job, part_of(call.part), call.output.read())
        return self._update(job)

    def merged(self, job, part, output: bytes) -> None:
        return None

    def describe(self, call):
        job = self._start(call)
        found = {}
        for aspect in call.aspects:
            fn = getattr(self, aspect, None)
            if fn is None:
                continue
            value = fn(job)
            if aspect == "partial" and value:
                value = {"path": value[0], "name": value[1]}
            if value:
                found[aspect] = value
        return hooks.JobUpdate(describe=found)


class DocumentConvert(Bridge):
    single = True

    def done(self, job, part, output: bytes) -> None:
        from . import ingest

        version = _version(job)
        if version is None or part.kind != "document.convert":
            return   # the document was removed meanwhile
        data = json.loads(output)
        data.setdefault("converter", "docling")      # or the engine of the OCR service (docs/design/ocr.md)
        ingest.conversion_done(version, data)


class DocumentIndex(Bridge):
    def part_done(self, job, part) -> None:
        from . import ingest

        if _version(job) is not None:
            ingest.store_index_output(part, self.jobs.read(job, part.output) if part.output else b"")

    def merge(self, job) -> None:
        from . import ingest

        version = _version(job)
        if version is not None:
            ingest.finalize(version.pk)
        return None


class DocumentRender(Bridge):
    single = True

    def done(self, job, part, output: bytes) -> None:
        from . import render

        version = _version(job)
        if version is None or part.kind != "document.render" or str(version.render_job_id) != str(job.id):
            return   # removed meanwhile, or replaced by a newer PDF of the same version
        render.done(version, output)


class NotebookMaterial(Bridge):
    """A text material of the panel «Studio» (a report, a mind map, flashcards, a quiz, the overview): one part
    "batch.run" with the request of the model, structured output, on the resource of the model of the materials."""
    single = True

    def done(self, job, part, output: bytes) -> None:
        from . import notebooks

        notebooks.script_done(job, part, output)


class NotebookAudio(Bridge):
    """The audio overview: the script (one part "batch.run", as a material), then each turn with the voice of its
    presenter ("speech.run" on the resource "tts") and, at the end, all of them joined ("speech.merge", cpu)."""

    def part_done(self, job, part) -> list | None:
        """The script gives the turns."""
        from . import notebooks

        if part.kind == "batch.run":
            return notebooks.script_done(job, part, self.jobs.read(job, part.output) if part.output else b"") or None
        return None

    def merge(self, job):
        import shutil
        import tempfile
        import zipfile

        parts = self.outputs(job, "speech.run")
        if not parts:
            return None            # the script failed: nothing to join
        with tempfile.TemporaryFile() as bundle:
            with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_STORED) as z:
                for p, output in sorted(parts, key=lambda found: found[0].seq):
                    with z.open(f"{p.seq:05d}.flac", "w") as dst, output.open() as src:
                        shutil.copyfileobj(src, dst)
            path = self.jobs.write(job, "parts/merge.zip", bundle)
        # The model of the voice, as the signed manifest of the audio names it (docs/design/content-marking.md, 2.2).
        return PartSpec(kind="speech.merge", resource="cpu", units=len(parts),
                        params={"format": "mp3", "model": "Kokoro-82M"},
                        input_path=path)

    def merged(self, job, part, output: bytes) -> None:
        from . import notebooks

        notebooks.audio_done(job, output, float((part.usage or {}).get("seconds", 0)))


def _version(job):
    from .models import DocumentVersion

    return DocumentVersion.objects.select_related("document__collection").filter(pk=job.params.get("version")).first()


# The types of the documents by their name in the manifest (receiver.py registers them; Documents, in batch/hooks.py).
TYPES = {"document-convert": DocumentConvert, "document-index": DocumentIndex, "document-render": DocumentRender,
         "notebook-material": NotebookMaterial, "notebook-audio": NotebookAudio}

__all__ = ["Bridge", "DocumentConvert", "DocumentIndex", "DocumentRender", "NotebookAudio", "NotebookMaterial", "TYPES"]
