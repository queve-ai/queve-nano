"""The general services of media on the SDK (queve_service; docs/service-development-guide.md, 13): its calls
back, which queve makes to /internal/media/v1/hooks/ (internal.py):

- **project.deleting** (its [[consumer]]): what was made at once in the project goes (its files), and it says so;
- **what is left of a project** (hooks = ["remaining"]): its files;
- **its buttons in «AI services»** (contributions = ["service-buttons"]: service_buttons), each one naming its page
  ([[page]] of the manifest), whose address in the project queve puts;
- **its periodic task** ([[periodic]] generated-files): what was made at once goes after an hour (generate.py);
- **its types of job** (kinds.py): speech, transcription and the montages of video and music, which queve leads.

Its routes are api.py (the page of each service), the same in queve and alone."""

from __future__ import annotations

from . import forms, generate, kinds
from .sdk import service
from .texts import later, t

receiver = service.receiver


@receiver.event("project.deleting")
def project_deleting(event) -> None:
    """Its files of the project go, and it says so; twice, without effect."""
    if event.project:
        service.files.delete_project(event.project)
    service.confirm_deletion(event.project, event.id)


@receiver.remaining
def remaining(project: str) -> int:
    return sum(1 for _ in service.files.raw.list(f"projects/{project}/"))



# Its buttons in «AI services». The services that are made at once: their kind, their service, and the title and the
# name of their page.
NOW = [("images", "image", later("Images"), "project_images"), ("speech", "speech", later("Speech"), "project_speech")]
# The services that are only deferred: their kind, their service, the title and the name of their page, and their note.
ONLY_DEFERRED = [("transcription", "transcription", later("Transcription"), "project_transcription",
                  later("Long audios and videos, deferred")),
                 ("video", "video", later("Video"), "project_video", later("Short clips, deferred")),
                 ("music", "music", later("Music"), "project_music", later("Deferred"))]


@receiver.contribution("service-buttons")
def service_buttons(project: str, subject: str, manage: bool) -> list[dict]:
    """The images and the speech are also made at once, without the deferred jobs; the transcription, the video and
    the music only in deferred (their types of job, kinds.py)."""
    offered = set(service.api().project(project).effective.services)
    buttons = []
    for kind, name, title, page in NOW:
        if name in offered:
            buttons.append({"id": name, "title": str(title), "page": page,
                            "note": t("At once or when possible") if forms.deferred_on(kind) else t("At once")})
    for kind, name, title, page, note in ONLY_DEFERRED:
        if name in offered and forms.deferred_on(kind):
            buttons.append({"id": name, "title": str(title), "page": page, "note": str(note)})
    return buttons




@receiver.periodic("generated-files")
def generated_files() -> int:
    return generate.delete_old()


for name, cls in kinds.TYPES.items():
    receiver.job_type(name, cls)
