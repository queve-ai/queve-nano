"""Images and speech made at once by the service (`mode=now` of its API: a program with its key, and its page where there
are no deferred jobs; docs/design/custom-services.md, 4.13.4), on the SDK: the models on behalf of the person (ctx.models, by the door,
which charges them as their interactive use, in the limit of 5 hours, in the weekly one and in the quota of the project)
and its own files (service.files), so that it works the same in queve and alone.

What is made is not kept: it is shown and downloaded from a file of its own bucket, sealed with the key of the person
in the project, under a folder of the person (`now/<person>/<when>-<token>.<ext>`: only who made it finds it), and
deleted after MEDIA_GENERATED_FILES_MINUTES, an hour (delete_old, its periodic task; and the files of a project that is
deleted, with project.deleting: service.py).
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
from dataclasses import dataclass

from queve_common import passes
from queve_service import Refused, Unavailable

from . import conf
from .sdk import service
from .texts import later, t

log = logging.getLogger("media.generate")

# The limits of what is made at once, and of the call to a model of the page (forms.CALLS).
MAX_IMAGES = 4
MAX_CHARACTERS = 5000
SATURATED_MARK = "Servicio saturado"
BUSY = later("The service is very busy now. Try again in a while, or order it deferred.")
# The folder of what is made at once, in the files of each project.
FOLDER = "now"
EXTENSIONS = {"png": "image/png", "mp3": "audio/mpeg"}


def keep_seconds() -> int:
    return conf.number("MEDIA_GENERATED_FILES_MINUTES") * 60


class GenerateError(Exception):
    """It could not be made now; the message is for the person. `busy`: the service is saturated; `exhausted`: the
    quota of the person ran out (422 budget_exceeded, as the door says it), with the headers to give back
    (Retry-After)."""

    def __init__(self, message: str, busy: bool = False, exhausted: bool = False, headers: dict | None = None):
        super().__init__(message)
        self.message, self.busy, self.exhausted, self.headers = message, busy, exhausted, dict(headers or {})


@dataclass
class Result:
    token: str
    kind: str        # "image" or "audio"
    extension: str


def _folder(subject: str) -> str:
    """The folder of a person: their subject, hashed (a path never carries it)."""
    return f"{FOLDER}/{hashlib.sha256(subject.encode()).hexdigest()[:32]}"


def _save(ctx, data: bytes, kind: str, extension: str) -> Result:
    token = secrets.token_urlsafe(16)
    service.files.save(ctx.project.id, f"{_folder(ctx.person.subject)}/{int(time.time())}-{token}.{extension}", data,
                       subject=ctx.person.subject)
    return Result(token, kind, extension)


def _when(name: str) -> int:
    """When a file of what is made at once was made (the first part of its name), or 0."""
    head = name.rsplit("/", 1)[-1].split("-", 1)[0]
    return int(head) if head.isdigit() else 0


def result_path(project: str, subject: str, token: str) -> str | None:
    """The path of a result in the files of its project, only for who made it, while it lasts."""
    if not token or not token.replace("-", "").replace("_", "").isalnum():
        return None
    folder = _folder(subject)
    since = time.time() - keep_seconds()
    prefix = f"projects/{project}/{folder}/"
    for entry in service.files.raw.list(prefix):
        name = entry.key[len(prefix):]
        stem, _, extension = name.rpartition(".")
        if stem.split("-", 1)[-1] == token and extension in EXTENSIONS and _when(name) > since:
            return f"{folder}/{name}"
    return None


def delete_old(now: float | None = None) -> int:
    """Its periodic task: what is made at once goes after MEDIA_GENERATED_FILES_MINUTES."""
    now = now or time.time()

    def delete(entry) -> bool:
        parts = entry.key.split("/")
        if len(parts) != 5 or parts[2] != FOLDER or _when(parts[4]) > now - keep_seconds():
            return False
        service.files.raw.delete(entry.key)
        return True

    return passes.each(list(service.files.raw.list("projects/")), delete, "a file made at once", name=lambda entry: "")


def _ask(what: str, call):
    """A request to the models, with their refusals as the person reads them."""
    try:
        return call()
    except Refused as e:
        saturated = SATURATED_MARK in e.message
        raise GenerateError(str(BUSY) if saturated else e.message, busy=saturated, exhausted=e.status == 422,
                            headers=e.headers) from None
    except Unavailable as e:    # the door or the model server did not answer, or failed
        log.warning("%s: %s", what, str(e)[:200])
        raise GenerateError(str(BUSY), busy=True) from None


def _label(wanted: bool) -> dict:
    """The field of queve of the visible label, only if it was asked for (docs/design/content-marking.md, 2.6)."""
    return {"visible_label": True} if wanted else {}


def images(ctx, prompt: str, size: str, n: int, labelled: bool = False) -> list[Result]:
    if not prompt.strip() or "\n" in prompt.strip():
        raise GenerateError(t("At once, a single instruction is done."))
    if not 1 <= n <= MAX_IMAGES:
        raise GenerateError(t("At once, up to {0} images of one instruction.", MAX_IMAGES))
    made = _ask("images", lambda: ctx.models.image(prompt.strip(), n=n, size=size, timeout=300, **_label(labelled)))
    results = [_save(ctx, data, "image", "png") for data in made]
    if not results:
        raise GenerateError(t("The service did not give back any image."))
    return results


def speech(ctx, text: str, voice: str, labelled: bool = False) -> Result:
    if not text.strip():
        raise GenerateError(t("The text is missing."))
    if len(text) > MAX_CHARACTERS:
        raise GenerateError(t("At once, up to {0} characters. For more, a deferred job (mode=later).", MAX_CHARACTERS))
    voice = voice or conf.platform("JOBS_TTS_DEFAULT_VOICE")
    audio = _ask("speech", lambda: ctx.models.speak(text, voice=voice, format="mp3", timeout=300,
                                                       **_label(labelled)))
    return _save(ctx, audio, "audio", "mp3")
