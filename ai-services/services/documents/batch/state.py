"""What the parts of a batch share: its type, its refusal, the state of each of its documents (in the metadata of its job) and its
files (documents/batch/__init__.py)."""

from __future__ import annotations

from django.utils.text import slugify

from .. import governance
from ..governance import JobRefused

TYPE = "documents"
FORMATS = ("docx", "tex")
# A batch that is not ready: what a JobError of the jobs was (its message for the person, its code and its status).
JobError = JobRefused


def rows_of(job) -> dict[int, dict]:
    return {r["n"]: r for r in job.params.get("documents", [])}


def state_of(job, n: int) -> dict:
    """The state of a document of the batch, in the metadata of its job (which its hooks keep)."""
    return job.metadata.setdefault("documents", {}).setdefault(str(n), {})


def of_team(job) -> bool:
    """Whether what it converts is of the team of its project, as it was decided when it was ordered (order.py). Of a batch of
    before, no."""
    return job.params.get("team") is True


def result_dir(job) -> str:
    return "result"


def name_in_job(key: str) -> str:
    """The name of a file in its job: those kept by a batch of before the SDK are keys of the bucket of the jobs
    ("jobs/<id>/input/1.pdf")."""
    return key.split("/", 2)[2] if key.startswith("jobs/") else key


def read_file(job, name: str) -> bytes:
    return governance.jobs().read(job, name_in_job(name))


def write_file(job, name: str, data) -> str:
    return governance.jobs().write(job, name, data)


def has_file(job, name: str) -> bool:
    folder = name.rsplit("/", 1)[0]
    return name in governance.jobs().files(job, folder)


def part_output(job, part) -> bytes:
    return read_file(job, part.output) if part.output else b""


def original_name(folder: str, kind: str) -> str:
    """The original in the folder of its document: with the name of the folder, and «-original» if it would be
    called as its Markdown."""
    return f"{folder}-original.{kind}" if kind in ("md", "markdown") else f"{folder}.{kind}"


def folder_of(n: int, title: str) -> str:
    """The folder of a document in the batch: its number and its title (or the name of its file)."""
    return f"{n:03d}-{slugify(title)[:60].strip('-') or 'documento'}"
