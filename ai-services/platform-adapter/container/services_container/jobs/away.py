"""What goes in a batch of the platform, as in queve-nano video, music, many images and long voices: its address is ADAPTER_BATCHES_URL,
that of its container of files and batches (/v1/files, /v1/batches), with the shapes of OpenAI.

A batch may wait for hours, and nothing waits for it here: neither a thread nor a connection. What was asked is a row (Sent), and the loop of
the jobs (runner.py) looks at it now and then; so it also goes on after a restart. The parts of a job that ask the same model go together, in
one batch: their price there is that of the batches, and each one ends when the batch does.

**Who pays.** The key of whoever ordered the job, in their project, which queve-nano keeps with the batch and uses for each request. If it
ends before the batch (that of an application lasts a day), what had been answered is kept and the rest is ordered again with another key;
but not a video, which is charged when it begins: nobody says whether it had, so its person decides.

**Nothing is paid twice** if this process dies between ordering a batch and knowing its name: the row is written before, and the batch is
looked for by it (`metadata`). **Nothing is left there** but what queve-nano does not let anybody delete: what was written goes as soon as
the batch has read it; an image that a video starts from, which is read when the video is made, and what the models made, once it is kept
here. A deletion that fails is tried again, and never fails a job. The requests of the batch and their answers, with what was written in
them, stay for the days that its administrator says (7)."""

from __future__ import annotations

import base64
import contextlib
import json
import logging
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from queve_common import figures
from queve_common.marking import label
from queve_common.texts import Texts
from queve_service.errors import QueveError

from .. import texts
from .batch import AUDIO_FORMATS, FIRST, LONGEST, PATIENCE, Lines, folder_of, joined, output_of
from .models import Job, Part, Sent
from .paying import IMAGES, SPEECH, Ended, Later, Payer, made_body, with_options

if TYPE_CHECKING:
    from .work import Work

t = Texts(Path(__file__).resolve().parents[1])

log = logging.getLogger("queve.services")

TIMEOUT = httpx.Timeout(300, connect=10)
VIDEOS = "videos"
KINDS = ("video.run", "music.run", "speech.run")
# What a batch of the platform asks: as long as the key of a page lasts.
WINDOW = "7d"                   # the most that it takes: the machine of a model may be off for days
OVER = ("completed", "failed", "expired", "cancelled")
# Between two looks at a batch: soon at first, for what takes seconds, and never more than this.
SOON, SELDOM = 2.0, 30.0
# With nothing left to spend, queve-nano waits without saying it. So long without an answer, and it is believed: a video that is being
# made has already been charged, and may have used the last of it.
SPENT = timedelta(hours=1)
BLOCK = 1024 * 1024
# What cannot be deleted there now is tried at least each hour, until queve-nano has deleted it itself (7 days, and 7 more for a file that was
# sent to it).
HOURLY, KEPT_THERE = 3600.0, 15 * 86400


@dataclass
class Asked:
    """A request of a part: its number in it, its route, its body and the files that it names: {field: (name, content)}."""

    n: int
    route: str
    body: dict
    files: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    own_id: str = ""            # that which whoever ordered a batch.run gave it
    custom_id: str = ""         # and that which it has in the batch of the platform


class Away:
    def __init__(self, work: Work, url: str, options: Mapping[str, Mapping[str, Any]]):
        self._work, self._url, self._options = work, url, options
        self._client = work.adapter.client

    def takes(self, part) -> bool:
        """Whether a part (or its spec) is made in a batch of the platform: not what is asked at once (offers.at_once)."""
        return bool(self._url) and (part.kind in KINDS or
                                    part.kind == "batch.run" and part.params.get("endpoint") in (IMAGES, SPEECH) and not part.params.get("at_once"))

    # -- The parts that go ------------------------------------------------------------------------------------------------------

    def send(self, part: Part) -> None:
        """A part that waits, with those of its job that wait for the same model."""
        def same(other: Part) -> bool:
            return (other.kind, other.resource, other.params.get("model"), other.params.get("endpoint")) == \
                (part.kind, part.resource, part.params.get("model"), part.params.get("endpoint"))
        with transaction.atomic():
            sent = Sent.objects.create(job=part.job, subject=part.job.subject, project=part.job.project, name=f"job-{uuid.uuid4().hex}")
            others = [p.pk for p in Part.objects.filter(job=part.job, status=Part.Status.QUEUED) if same(p)]
            for start in range(0, len(others), 500):
                Part.objects.filter(pk__in=others[start:start + 500], status=Part.Status.QUEUED).update(status=Part.Status.LEASED, sent=sent)

    def due(self, but: set[int], most: int) -> list[int]:
        """The batches to look at now, those that were due before first."""
        found = Sent.objects.filter(Q(not_before=None) | Q(not_before__lte=timezone.now())).exclude(pk__in=but).order_by("not_before")
        return list(found.values_list("pk", flat=True)[:max(most, 0)])

    def look(self, pk: int) -> None:
        """What is next for a batch: to order it, to see how it goes, to take what it made, or to stop it."""
        sent = Sent.objects.select_related("job").filter(pk=pk).first()
        if sent is None:
            return
        parts = list(Part.objects.filter(sent=sent, status=Part.Status.LEASED).select_related("job").order_by("seq"))
        try:
            if sent.trash is not None:
                self._clear(sent)
                return
            if sent.job is None or not parts or not Job.objects.filter(pk=sent.job_id, status__in=Job.ACTIVE).exists():
                self._leave(sent)
                return
            payer = self._work.payer(sent.job)
            if not sent.batch:
                self._order(sent, parts, payer)
            else:
                self._see(sent, parts, payer)
            Sent.objects.filter(pk=pk).update(failing_since=None)
        except Later as e:
            self._later(sent, parts, e)
        except Ended as e:
            self._failed(sent, parts, e)

    def _later(self, sent: Sent, parts: list[Part], e: Later) -> None:
        now = timezone.now()
        since = sent.failing_since or now
        failing = (now - since).total_seconds()
        if parts and failing > PATIENCE:
            self._failed(sent, parts, Ended(texts.WORK_UNANSWERED, "unavailable"))
        elif failing > KEPT_THERE:
            sent.delete()
        else:
            wait = min(max(failing, FIRST), LONGEST if parts else HOURLY)
            Sent.objects.filter(pk=sent.pk).update(failing_since=since, not_before=now + timedelta(seconds=max(e.seconds, wait)))

    def _failed(self, sent: Sent, parts: list[Part], e: Ended) -> None:
        for part in parts:
            self._work.part_ended(part, Part.Status.FAILED, error=e.message, code=e.code)
        # What is left there of it, at once.
        Sent.objects.filter(pk=sent.pk).update(not_before=None, failing_since=None)

    @staticmethod
    def _in(sent: Sent, seconds: float) -> None:
        Sent.objects.filter(pk=sent.pk).update(not_before=timezone.now() + timedelta(seconds=seconds))

    # -- What each part asks -----------------------------------------------------------------------------------------------------

    def _model(self, name: str) -> str:
        return self._work.adapter.config.models.get(name, name)

    def _requests(self, part: Part) -> list[Asked]:
        """The requests of a part, with those that have been answered already."""
        found = self._lines(part) if part.kind == "batch.run" else [self._one(part)]
        for asked in found:
            asked.body = with_options(asked.body, self._options.get(asked.body.get("model", ""), {}), asked.body.get("input", asked.body.get("prompt", "")))
            asked.custom_id = f"{part.pk}-{asked.n}"
        return found

    def _input(self, part: Part) -> bytes:
        return self._work.store.read(f"{self._work.store.of_job(part.job)}/{part.input}")

    def _lines(self, part: Part) -> list[Asked]:
        with self._work.store.open(f"{self._work.store.of_job(part.job)}/{part.input}") as source:
            lines = Lines(source)
        try:
            found = []
            for n in range(len(lines.starts)):
                line, _ = lines.line(n)
                # An image comes as a file, which can be deleted there; inside the answers, it would stay.
                body = made_body(part.params["endpoint"], line["body"])
                if part.params["endpoint"] == IMAGES:
                    body.pop("response_format", None)
                found.append(Asked(n, part.params["endpoint"], body, own_id=line["custom_id"]))
            return found
        finally:
            lines.close()

    def _one(self, part: Part) -> Asked:
        given, p = self._input(part).decode(), part.params
        if part.kind == "speech.run":
            said, voice = figures.for_voice(given, p.get("voice", "")), p.get("voice", "")
            return Asked(0, SPEECH, {"model": self._model(part.resource), "input": label.spoken(said, voice) if p.get(label.FIELD) else said,
                                     **({"voice": voice} if voice else {}), "response_format": "flac"})
        request, model = json.loads(given), self._model(p["model"])
        if part.kind == "music.run":
            lyrics = str(request.get("lyrics") or "")
            return Asked(0, SPEECH, {"model": model, "input": request["tags"], "seed": p["seed"], "options": {
                "duration_seconds": str(p["seconds"]), **({"lyrics": lyrics} if lyrics.strip() else {})}})
        made = self._made(p["model"])
        body = {"model": model, "prompt": request["prompt"], "size": f"{made['width']}x{made['height']}", "num_frames": made["frames"],
                "fps": made["fps"], "seed": p["seed"]}
        image = base64.b64decode(request["image"]) if request.get("image") else b""
        name = "image.jpg" if image.startswith(b"\xff\xd8") else "image.png"
        return Asked(0, VIDEOS, body, {"input_reference": (name, image)} if image else {})

    @staticmethod
    def _made(model: str) -> dict:
        from django.conf import settings

        return settings.JOBS_LONG_MODELS[model]["params"]

    # -- The platform -----------------------------------------------------------------------------------------------------------------

    @contextlib.contextmanager
    def _ask(self, payer: Payer | Whose, method: str, path: str, **sent) -> Iterator[tuple[httpx.Response, str]]:
        """An answer of the platform, its content still to be read, and the key that asked."""
        for again in (True, False):
            key = payer.key()
            headers = {"Authorization": f"Bearer {key}", **(self._work.adapter.config.as_a_service() if payer.of_a_service else {})}
            try:
                with self._client.stream(method, f"{self._url}/{path}", headers=headers, timeout=TIMEOUT, **sent) as found:
                    if found.status_code == 401 and again:
                        payer.refused(key)
                        continue
                    _refused(found)
                    yield found, key
                    return
            except httpx.TransportError as e:
                raise Later from e

    def _json(self, payer: Payer | Whose, method: str, path: str, **sent) -> tuple[dict, str]:
        with self._ask(payer, method, path, **sent) as (found, key):
            found.read()
            if found.status_code >= 400:
                raise Ended(texts.WORK_LOST if found.status_code == 404 else texts.WORK_NOT_TAKEN.format(_message(_json_of(found.content))))
            return found.json(), key

    def _upload(self, sent: Sent, payer: Payer, name: str, content: bytes, purpose: str) -> str:
        said, _ = self._json(payer, "POST", "files", files={"file": (name, content)}, data={"purpose": purpose})
        if purpose != "batch":
            sent.files.append(said["id"])
            Sent.objects.filter(pk=sent.pk).update(files=sent.files)
        return said["id"]

    # -- To order it ---------------------------------------------------------------------------------------------------------------------

    def _order(self, sent: Sent, parts: list[Part], payer: Payer) -> None:
        batch, key = (self._found(sent, payer) if sent.tried else ""), payer.key()
        if not batch:
            if self._nothing_left(key):
                raise Ended(self._work.adapter.ended(key), "quota_exceeded")
            Sent.objects.filter(pk=sent.pk).update(key=self._work.sealed(key, sent.name))         # what may have to delete its files
            asked = [a for part in parts for a in self._pending(part)]
            if not sent.source:
                lines = [json.dumps({"custom_id": a.custom_id, "method": "POST", "url": f"/v1/{a.route}", "body": {**a.body, **{
                    name: {"file_id": self._upload(sent, payer, *file, "user_data")} for name, file in a.files.items()}}}, ensure_ascii=False) for a in asked]
                sent.source = self._upload(sent, payer, f"{sent.name}.jsonl", "\n".join(lines).encode(), "batch")
            Sent.objects.filter(pk=sent.pk).update(source=sent.source, tried=True)
            said, used = self._json(payer, "POST", "batches", json={"input_file_id": sent.source, "endpoint": f"/v1/{asked[0].route}",
                                                                    "completion_window": WINDOW, "metadata": {"name": sent.name}})
            batch, key = said["id"], used
        Sent.objects.filter(pk=sent.pk).update(batch=batch, key=self._work.sealed(key, sent.name), moved_at=timezone.now(),
                                               not_before=timezone.now() + timedelta(seconds=SOON))

    def _pending(self, part: Part) -> list[Asked]:
        """What of a part has not been answered. Its progress starts from the rest."""
        asked, kept = self._requests(part), {int(name) for name in self._work.store.names(folder_of(self._work.store, part))}
        Part.objects.filter(pk=part.pk).update(lines=len(asked), lines_done=len(kept))
        return [a for a in asked if a.n not in kept]

    def _found(self, sent: Sent, payer: Payer | Whose) -> str:
        """A batch that may have been ordered though nobody was told: by its name, among the last ones of the person."""
        after = ""
        for _ in range(20):
            said, _ = self._json(payer, "GET", "batches", params={"limit": 100, **({"after": after} if after else {})})
            for batch in said["data"]:
                if (batch.get("metadata") or {}).get("name") == sent.name:
                    return batch["id"]
            if not said.get("has_more") or said["data"][-1]["created_at"] < sent.created_at.timestamp() - 3600:
                break
            after = said["last_id"]
        return ""

    def _nothing_left(self, key: str) -> bool:
        try:
            return self._work.spent(self._work.adapter.source.who(key))
        except (QueveError, httpx.HTTPError):
            return False                    # whoever asks next will say it

    # -- To see how it goes ---------------------------------------------------------------------------------------------------------------

    def _see(self, sent: Sent, parts: list[Part], payer: Payer) -> None:
        said, key = self._json(payer, "GET", f"batches/{sent.batch}")
        if said["status"] in OVER:
            self._take(sent, parts, payer, said)
            return
        if sent.source and said["status"] != "validating":          # it has been read, and nobody needs it any more
            with contextlib.suppress(Ended, Later):                 # or in the next look
                self._delete(payer, sent.source)
                Sent.objects.filter(pk=sent.pk).update(source="")
        counts, now = said.get("request_counts") or {}, timezone.now()
        answered = int(counts.get("completed") or 0) + int(counts.get("failed") or 0)
        if answered != sent.answered:
            Sent.objects.filter(pk=sent.pk).update(answered=answered, moved_at=now)
            for part in parts:                      # which ones is not said: in their order
                here = min(answered, part.lines)
                Part.objects.filter(pk=part.pk).update(lines_done=here)
                answered -= here
        elif now - sent.moved_at > SPENT and self._nothing_left(key):
            raise Ended(self._work.adapter.ended(key), "quota_exceeded")
        self._in(sent, min(max((now - sent.created_at).total_seconds() / 10, SOON), SELDOM))

    def _answers(self, payer: Payer | Whose, said: dict) -> dict[str, dict]:
        """The answers of a batch that is over, by their custom_id: only those that a model gave, well or badly."""
        found = {}
        for name in filter(None, (said.get("output_file_id"), said.get("error_file_id"))):
            with self._ask(payer, "GET", f"files/{name}/content") as (answer, _):
                if answer.status_code >= 400:
                    raise Ended(texts.WORK_LOST)
                for line in answer.iter_lines():
                    record = json.loads(line) if line.strip() else {}
                    if record.get("response"):
                        found[record["custom_id"]] = record["response"]
        return found

    def _take(self, sent: Sent, parts: list[Part], payer: Payer, said: dict) -> None:
        answers = self._answers(payer, said)
        made = _files(answers)
        left = [part for part in parts if not self._took(part, answers, payer)]
        if left:
            reason = _over(said)
            if reason is None and left[0].kind == "video.run":
                reason = Ended(texts.WORK_MAYBE_PAID, "key_ended")
            if reason is not None:
                raise reason                        # and what was made is deleted there with the rest (_leave)
            payer.refused(self._work.opened(bytes(sent.key or b""), sent.name))
            payer.key()                             # another one, or why there is none
            Part.objects.filter(pk__in=[p.pk for p in left], status=Part.Status.LEASED).update(status=Part.Status.QUEUED, sent=None)
        self._forget(sent, made)

    def _took(self, part: Part, answers: dict[str, dict], payer: Payer) -> bool:
        """What a part asked, kept; whether it has everything, and so it has ended."""
        store, whole = self._work.store, True
        asked = self._requests(part)
        kept = {int(name) for name in store.names(folder_of(store, part))}
        for a in asked:
            answer = answers.get(a.custom_id)
            if a.n in kept:
                continue
            if answer is None:
                whole = False
            elif part.kind == "batch.run":
                self._keep(part, a, answer, payer)
            else:
                self._only(part, answer, payer)
                return True
        if whole:
            output, usage = joined(store, part, len(asked))
            self._work.part_ended(part, Part.Status.DONE, output=output, usage=usage)
        return whole

    def _only(self, part: Part, answer: dict, payer: Payer) -> None:
        """The voice, the clip or the piece of a part: a file there, and its output here."""
        status, body = int(answer.get("status_code") or 0), answer.get("body")
        if status >= 400 or not isinstance(body, dict) or not body.get("file_id"):
            refused = status == 403
            self._work.part_ended(part, Part.Status.FAILED, code="model_refused" if refused else "",
                                  error=texts.WORK_REFUSED if refused else texts.WORK_NOT_TAKEN.format(_message(body)))
            return
        store, p = self._work.store, part.params
        with self._ask(payer, "GET", f"files/{body['file_id']}/content") as (found, _):
            if found.status_code >= 400:
                raise Ended(texts.WORK_LOST)
            store.write(part.job, f"{store.of_job(part.job)}/{output_of(part)}", found.iter_bytes(BLOCK))
        made = self._made(p["model"]) if part.kind == "video.run" else {}
        usage = {"characters": part.units} if part.kind == "speech.run" else {
            "seconds": made["frames"] / made["fps"] if made else float(p["seconds"])}
        self._work.part_ended(part, Part.Status.DONE, output=output_of(part), usage=usage)

    def _keep(self, part: Part, asked: Asked, answer: dict, payer: Payer) -> None:
        """An answer of a batch.run, as that of a normal request (batch.py): its images and its voice inside it."""
        status, body, error = int(answer.get("status_code") or 0), answer.get("body"), None
        if status >= 400:
            error = {"code": "request_failed", "message": texts.WORK_REFUSED if status == 403 else texts.WORK_NOT_TAKEN.format(_message(body))}
        elif isinstance(body, dict):
            items = body.get("data") if isinstance(body.get("data"), list) else []
            for item in filter(lambda i: isinstance(i, dict) and i.get("file_id"), items or []):
                item["b64_json"] = self._content(payer, item.pop("file_id"))
                item.pop("bytes", None)
            if body.get("file_id"):
                kind = str(body.get("content_type") or "")
                body = {"audio": {"data": self._content(payer, body["file_id"]), "format": AUDIO_FORMATS.get(kind.partition(";")[0], "mp3")}}
        record = {"id": f"batch_req_{part.pk}_{asked.n}", "custom_id": asked.own_id, "error": error,
                  "response": {"status_code": status, "request_id": f"req_{part.pk}_{asked.n}", "body": body}}
        self._work.store.write(part.job, f"{folder_of(self._work.store, part)}/{asked.n}", [json.dumps(record, ensure_ascii=False).encode() + b"\n"],
                               counted=False)

    def _content(self, payer: Payer, file_id: str) -> str:
        with self._ask(payer, "GET", f"files/{file_id}/content") as (found, _):
            if found.status_code >= 400:
                raise Ended(texts.WORK_LOST)
            return base64.b64encode(found.read()).decode()

    # -- What is left there -----------------------------------------------------------------------------------------------------------

    def _delete(self, payer: Payer | Whose, name: str) -> None:
        with self._ask(payer, "DELETE", f"files/{name}") as (found, _):
            if found.status_code >= 400 and found.status_code != 404:           # 404: it was already
                raise Later

    @staticmethod
    def _forget(sent: Sent, made: list[str]) -> None:
        """It is over: the files that went and those that came are to be deleted, from the next look on."""
        Sent.objects.filter(pk=sent.pk).update(trash=[name for name in (sent.source, *sent.files, *made) if name], not_before=None)

    def _clear(self, sent: Sent) -> None:
        whose, left = Whose(self._work, sent), list(sent.trash or ())
        for name in list(left):
            try:
                self._delete(whose, name)
            except Ended:                       # no key of theirs counts now: maybe when they come back
                raise Later from None
            left.remove(name)
            Sent.objects.filter(pk=sent.pk).update(trash=left)
        sent.delete()

    def _leave(self, sent: Sent) -> None:
        """Of a job that has ended, or whose parts have: the batch is stopped, and what is left of it goes."""
        if not sent.key:
            sent.delete()                       # nothing was ordered
            return
        whose = Whose(self._work, sent)
        try:
            batch = sent.batch or (self._found(sent, whose) if sent.tried else "")
            said = self._json(whose, "GET", f"batches/{batch}")[0] if batch else {}
            if said and said["status"] not in OVER:
                if said["status"] != "cancelling":
                    with self._ask(whose, "POST", f"batches/{batch}/cancel"):
                        pass
                self._in(sent, SOON if said["status"] != "cancelling" else SELDOM)
                return
            self._forget(sent, _files(self._answers(whose, said)))
        except Ended as e:
            if e.code == "key_ended":           # queve-nano has stopped it already
                raise Later from None
            self._forget(sent, [])              # it is no longer there


class Whose:
    """The keys for what is left of a batch when nobody pays any more: that which ordered it and, if it does not count, that of its person
    now, since for queve-nano it is theirs and not of a key."""

    of_a_service = False                # it only stops and deletes

    def __init__(self, work: Work, sent: Sent):
        self._work, self._sent, self._dead = work, sent, ""

    def key(self) -> str:
        own = self._work.opened(bytes(self._sent.key or b""), self._sent.name)
        if own != self._dead:
            return own
        try:
            return self._work.payers.for_work(self._sent.subject, self._sent.project, own).key
        except QueveError as e:
            if e.status >= 500:
                raise Later from None
            raise Ended(e.message, "key_ended") from None
        except httpx.HTTPError:
            raise Later from None

    def refused(self, key: str) -> None:
        self._dead = self._dead or key


def _refused(found: httpx.Response) -> None:
    """What does not depend on what was asked: a key that does not count, or a platform that cannot now."""
    if found.status_code == 401:
        raise Ended(texts.WORK_WITHOUT_KEY, "key_ended")
    if found.status_code == 429 or found.status_code >= 500:
        said = found.headers.get("Retry-After", "")
        raise Later(float(said) if said.isdigit() else 0)


def _files(answers: dict[str, dict]) -> list[str]:
    """The files that a batch made."""
    bodies = [body for answer in answers.values() if isinstance(body := answer.get("body"), dict)]
    items = [*bodies, *(item for body in bodies if isinstance(body.get("data"), list) for item in body["data"] if isinstance(item, dict))]
    return [item["file_id"] for item in items if item.get("file_id")]


def _over(said: dict) -> Ended | None:
    """Why a batch ended with something unanswered; None if it was only for its key."""
    if said["status"] == "expired":
        return Ended(texts.WORK_WITHOUT_ROOM, "expired")
    if said["status"] == "cancelled":
        return Ended(texts.WORK_STOPPED_THERE, "cancelled_there")
    errors = ((said.get("errors") or {}).get("data")) or []
    if any(error.get("code") == "invalid_key" for error in errors):
        return None
    return Ended(texts.WORK_NOT_TAKEN.format(errors[0].get("message") if errors else said["status"]))


def _json_of(content: bytes) -> Any:
    try:
        return json.loads(content)
    except ValueError:
        return None


def _message(body: Any) -> str:
    """The words of an error of the platform, for a person."""
    error = body.get("error") if isinstance(body, dict) else None
    message = error.get("message") if isinstance(error, dict) else error
    return str(message or t("without saying why"))[:300]
