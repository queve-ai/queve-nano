"""Transcription, voice, images, video and music (services/media) in the container, beside a queve-nano: its models of LiteLLM, which make a
few images or a short voice at once, its container of batches (batches.py), and the executor of the media of queve in the process of the tests, with its ffmpeg."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import importlib
import io
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from queve_common import executors
from queve_common.executors import server as executor_server

from batches import KINDS, Batches, png, voice, wav
from behind import KEY, SUBJECT, TEAM
from people import OTHER, ROOT, Browser, People, container
from running import serving
from test_container import free_port
from test_jobs import JOBS, TABLES, page, program, until, wait_for

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="it needs ffmpeg")
MODELS = "chat=llm,stt=oye,image=pinta,tts=habla,video-480p=rueda,music=toca"
IMAGES, SPEECH, BATCHES = "/api/openai/v1/images/generations", "/api/openai/v1/audio/speech", "/api/openai/v1/batches"
LATER = {"Prefer": "respond-async, wait=20"}


class Media(People):
    """The models that answer at once: the one that reviews what is asked, the one that listens, that of images and that of voice. `cold`: how
    many times nobody makes one yet; `stopped`, how many times who listens is stopped, with its machine."""

    def __init__(self):
        super().__init__()
        self.allowed, self.timed, self.heard, self.cold = True, True, [], 0
        self.stopped = 0
        self.off: dict[str, int] = {}                           # the models without a machine, and since how many seconds
        self.drawn: list[tuple[str, str, dict]] = []           # (key, route, body) of each image or voice

    def draws(self, bearer: str, route: str, body: dict) -> httpx.Response:
        if self.cold:
            self.cold -= 1
            return httpx.Response(503, json={"error": {"message": "No replica is ready", "type": "server_error"}}, headers={"Retry-After": "1"})
        self.drawn.append((bearer, route, body))
        if route == "/v1/images/generations":
            image = {"b64_json": base64.b64encode(png()).decode()}
            return httpx.Response(200, json={"created": 1, "data": [image] * (body.get("n") or 1)})
        kind = body.get("response_format", "wav")
        return httpx.Response(200, content=voice(kind), headers={"Content-Type": KINDS[kind]})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        bearer = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if request.url.path == "/api/v1/availability":
            return httpx.Response(200, json={"data": [{"id": name, "available": name not in self.off, "seconds": self.off.get(name)}
                                                      for name in [pair.partition("=")[2] for pair in MODELS.split(",")]]})
        assert request.url.path != "/v1/videos", "queve-nano only makes that in batches"
        if request.url.path in ("/v1/images/generations", "/v1/audio/speech") and bearer in self.keys:
            return self.draws(bearer, request.url.path, json.loads(request.content))
        if request.url.path == "/v1/audio/transcriptions" and bearer in self.keys:
            if self.stopped:
                self.stopped -= 1
                return httpx.Response(403, json={"error": {"message": "litellm.PermissionDeniedError: Model is blocked", "code": "403"}})
            self.heard.append((bearer, request.content))
            said = {"text": "Buenos días a todos.", "language": "es"}
            if not self.timed and b"verbose_json" in request.content:           # as vLLM, by LiteLLM
                return httpx.Response(400, json={"error": {"message": "Currently do not support verbose_json for oye", "code": 400}})
            if self.timed:
                said["segments"] = [{"start": 0.0, "end": 0.5, "text": "Buenos días"}, {"start": 0.5, "end": 1.0, "text": "a todos."}]
            return httpx.Response(200, json=said)
        found = super().__call__(request)
        if request.url.path == "/v1/chat/completions" and found.status_code == 200:
            said = {"permitido": self.allowed, "motivo": "" if self.allowed else "Imita a una persona real.", "musica": "calm piano, instrumental"}
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": json.dumps(said)}}]})
        return found


@pytest.fixture(scope="module")
def executor(tmp_path_factory):
    """That of exec-media (worker/Dockerfile): the common steps of the audio, those of the voice and those of media. It marks nothing."""
    patch = pytest.MonkeyPatch()
    patch.setenv("CONTENT_MARKING_ENABLED", "false")
    patch.syspath_prepend(str(ROOT / "worker"))
    load = importlib.import_module("executors").load
    for name in ("audio", "speech", "media"):
        load(name)
    server = executor_server.make_server(("127.0.0.1", 0), executor_server.Executor(tmp_path_factory.mktemp("work")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    patch.undo()


class Place:
    """The container and what is behind it. `again` ends its process and starts another one, with the same data."""

    def __init__(self, folder, executor: str, files=None, **more):
        self.people, self.folder, self.port = Media(), folder, free_port()
        self.batches = Batches(lambda: self.people.keys)
        self._executor, self._files, self._more, self._open = executor, files, more, contextlib.ExitStack()
        self.people.url = self._open.enter_context(serving(lambda request: self.people(request)))
        self._url = self._open.enter_context(serving(lambda request: self.batches(request)))
        self.start()

    def start(self) -> None:
        settings = {"QUEVE_SERVICES": "media", "ADAPTER_MODELS": MODELS, "ADAPTER_BATCHES_URL": f"{self._url}/v1",
                    "ADAPTER_APPLICATIONS_URL": f"{self.people.url}/applications", "SERVICES_VOICES": "vivian=Vivian,ryan=Ryan",
                    "SERVICES_EXECUTORS": self._executor, "ADAPTER_SERVICE_TOKEN": "of-a-service", "SERVICES_INTERNAL_URL": f"http://localhost:{self.port}",
                    "SERVICES_MODEL_OPTIONS": json.dumps({"rueda": {"num_frames": 32, "fps": 16}, "toca": {"options": {"tags": "$input"}}}), **self._more}
        self._process = container(self.folder, self.people, self.port, self._files, **settings)
        self.url = self._process.__enter__()

    def stop(self) -> None:
        self._process.__exit__(None, None, None)

    def again(self) -> None:
        self.stop()
        self.start()

    def close(self) -> None:
        self.stop()
        self._open.close()

    def rows(self, table: str, **values) -> list[tuple]:
        with contextlib.closing(sqlite3.connect(self.folder / "service.sqlite3", isolation_level=None, timeout=20)) as db:
            for name, value in values.items():
                db.execute(f"UPDATE {table} SET {name} = ?", (value,))
            return db.execute(f"SELECT * FROM {table}").fetchall()


@pytest.fixture(scope="module")
def running(tmp_path_factory, executor):
    place = Place(tmp_path_factory.mktemp("media"), executor)
    yield place
    place.close()


@pytest.fixture
def place(running):
    fresh, url = Media(), running.people.url
    running.people.__dict__.update({**fresh.__dict__, "url": url})
    running.batches.__dict__.update({**Batches(lambda: running.people.keys).__dict__})
    running.people.project(TEAM, "Humanidades", SUBJECT, OTHER)
    with contextlib.closing(sqlite3.connect(running.folder / "service.sqlite3", isolation_level=None, timeout=20)) as db:
        for table in ("container_jobs_part", "container_jobs_sent", *TABLES[1:]):
            db.execute(f"DELETE FROM {table}")
    return running


@pytest.fixture
def api(place):
    with program(place.url) as client:
        yield client


@pytest.fixture
def eva(place):
    with Browser(place.url) as browser:
        browser.sign_in()
        yield browser


def make(own: httpx.Client, kind: str, files: dict | None = None, **fields) -> dict:
    """What the form of a page orders."""
    found = own.post(f"/api/queve/v1/media/{kind}", data={"mode": "later", **fields}, files=files or {})
    assert found.status_code == 201, found.text
    return found.json()


def ended(client: httpx.Client, job: str, status: str = "completed") -> dict:
    found = until(client, job, "completed", "failed", "cancelled", seconds=40)
    assert found["status"] == status, found["error"]
    return found


def measured(content: bytes) -> dict:
    with tempfile.NamedTemporaryFile() as file:
        file.write(content)
        file.flush()
        found = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", file.name], capture_output=True, check=True)
    said = json.loads(found.stdout)
    return {"kinds": sorted(s["codec_type"] for s in said["streams"]), "codecs": {s["codec_name"] for s in said["streams"]},
            "tags": said["format"].get("tags") or {}, "seconds": float(said["format"].get("duration") or 0)}


def nothing_left(place: Place) -> bool:
    """The files that went to the platform and those that it made are deleted there."""
    return not place.batches.files and not place.rows("container_jobs_sent")


# -- Each of them, from the form of its page to its file ------------------------------------------------------------------------------

def test_what_the_page_of_each_one_says(eva):
    with page(eva, "media") as own:
        said = {kind: own.get(f"/api/queve/v1/media/{kind}").json() for kind in ("images", "speech", "transcription", "video", "music")}
    waits = {service["id"]: service["waits"] for service in eva.state()["services"]}
    # Above the whole page, only of what is always made when there is room; of the others, the page says it for what goes in a batch.
    assert {name for name, text in waits.items() if "Si en 7 días" in text} == {"video", "music"} and len(waits) == 5
    assert {kind for kind, found in said.items() if "Si en 7 días" in found["waits"]} == {"images", "speech"}
    assert (said["images"]["call"]["max"], said["speech"]["call"]["max"]) == (4, 1000)
    fields = {kind: [f["name"] for f in found["fields"]] for kind, found in said.items()}
    # Nothing here puts the marks that nobody sees: it is said, and no field promises them.
    assert "sin ninguna marca" in said["images"]["notice"] and "sin ninguna marca" in said["speech"]["notice"]
    assert "visible_label" not in fields["images"] and "no se ven" not in json.dumps(said, ensure_ascii=False)
    voices = next(f for f in said["speech"]["fields"] if f["name"] == "voice")
    assert "vivian" in json.dumps(voices) and "Dora" not in json.dumps(voices)
    assert {"narration", "music", "voice"} < set(fields["video"]) and "832 × 480, 2 segundos" in json.dumps(said["video"], ensure_ascii=False)
    assert said["images"]["call"]["model"] == said["images"]["batch"]["model"] and said["images"]["now"]["unit_cost"] == 0


def test_an_audio_is_transcribed_with_its_subtitles(place, eva):
    with page(eva, "media") as own:
        made = make(own, "transcription", {"file": ("clase.wav", wav(2), "audio/wav")})
        assert made["message"] == "Encargado. Puedes salir de la página: lo tendrás en «Trabajos»."
        done = ended(own, made["id"])
        assert done["results"] == ["json", "srt", "txt", "vtt"] and done["title"] == "clase.wav"
        given = {name: own.get(f"{JOBS}/{made['id']}/result?format={name}").text for name in done["results"]}
    assert given["txt"].strip() == "Buenos días a todos." and "00:00:00,500 --> 00:00:01,000\na todos." in given["srt"]
    assert given["vtt"].startswith("WEBVTT") and json.loads(given["json"])["language"] == "es"
    (key, asked), = place.people.heard
    # With the key of the person in the project, behind whoever waits, and by the name that the platform gives its model.
    assert key.startswith("sk-given-") and b"flex" in asked and re.search(rb'name="model"\r\n\r\noye\r\n', asked)


def test_a_transcription_waits_for_a_model_that_is_stopped(place, eva):
    """More times than those that a step that fails is tried: it is not its failure."""
    place.people.stopped = 4
    with page(eva, "media") as media:
        made = media.post("/api/queve/v1/media/transcription", data={"mode": "later"}, files={"file": ("clase.wav", wav())})
        assert made.status_code == 201, made.text
        done = until(media, made.json()["id"], "completed", "failed", seconds=60)
        assert (done["status"], done["error"], place.people.stopped) == ("completed", None, 0)


def test_the_pieces_of_a_transcription_fit_in_the_window_of_whisper(place, eva):
    """vLLM, which serves it in a queve-nano, cuts what is longer than 30 s wherever it is, and loses the words there."""
    with page(eva, "media") as own:
        ended(own, make(own, "transcription", {"file": ("clase.wav", wav(60), "audio/wav")})["id"])
    assert len(place.people.heard) >= 2


def test_a_model_that_does_not_say_when_leaves_subtitles_of_each_piece(place, eva):
    place.people.timed = False
    with page(eva, "media") as own:
        made = make(own, "transcription", {"file": ("clase.wav", wav(2), "audio/wav")})
        ended(own, made["id"])
        assert b"timestamp_granularities" not in place.people.heard[-1][1] and b"flex" in place.people.heard[-1][1]
        assert "00:00:00,000 --> 00:00:02,000\nBuenos días a todos." in own.get(f"{JOBS}/{made['id']}/result?format=srt").text
    assert "no ha dicho cuándo" in eva.get(f"/frame/jobs/{made['id']}").json()["notice"]


def test_a_text_is_said(place, eva):
    text = "El plazo acaba el 3 de mayo.\n\n" * 200
    with page(eva, "media") as own:
        made = make(own, "speech", text=text, voice="ryan", format="mp3")
        ended(own, made["id"])
        sound = own.get(f"{JOBS}/{made['id']}/result").content
    assert measured(sound)["codecs"] == {"mp3"}
    # Its pieces, in one batch.
    assert len(place.batches.batches) == 1 and len(place.batches.made) > 1
    # And short: its model does not say well what is longer.
    assert max(len(body["input"]) for _, _, body in place.batches.made) <= 1000
    key, route, asked = place.batches.made[0]
    assert (route, asked["model"], asked["voice"], asked["response_format"]) == ("/v1/audio/speech", "habla", "ryan", "flac") and key.startswith("sk-given-")
    wait_for(lambda: nothing_left(place))


def test_a_few_images_are_made_at_once_and_many_in_a_batch(place, eva):
    with page(eva, "media") as own:
        model = own.get("/api/queve/v1/media/images").json()["call"]["model"]
        asked = own.post(IMAGES, json={"model": model, "prompt": "Un gato", "n": 2, "size": "512x512", "response_format": "b64_json"}, headers=LATER)
        assert asked.status_code == 202 and asked.headers["Preference-Applied"] == "respond-async", asked.text
        job = asked.json()["id"]
        assert own.get(f"{JOBS}/{job}/response").status_code in (200, 409)
        done = ended(own, job)
        assert (done["title"], done["results"]) == ("2 imágenes", ["zip"]) and not place.batches.batches
        (key, _, body), = place.people.drawn
        assert key.startswith("sk-given-") and body == {"model": "pinta", "prompt": "Un gato", "n": 2, "size": "512x512", "response_format": "b64_json"}
        answer = own.get(f"{JOBS}/{job}/response").json()
        assert [base64.b64decode(image["b64_json"]) for image in answer["data"]] == [png()] * 2
        with zipfile.ZipFile(io.BytesIO(own.get(f"{JOBS}/{job}/result").content)) as z:
            assert sorted(z.namelist()) == ["1-1.png", "1-2.png", "index.json"] and z.read("1-1.png") == png()
        lines = [{"custom_id": f"{n:03d}", "body": {"model": model, "prompt": f"Un gato {n}", "n": 1}} for n in (1, 2, 3)]
        batch = own.post(BATCHES, json={"endpoint": "/v1/images/generations", "requests": lines, "completion_window": "24h"}).json()
        wait_for(lambda: own.get(f"{BATCHES}/{batch['id']}").json()["status"] == "completed", 40)
        said = own.get(f"{BATCHES}/{batch['id']}").json()
        assert said["request_counts"] == {"total": 3, "completed": 3, "failed": 0}
        assert [b["id"] for b in own.get(BATCHES, params={"limit": 5}).json()["data"]] == [batch["id"]]
        given = own.get(f"/api/openai/v1/files/{said['output_file_id']}/content").text.splitlines()
        assert [json.loads(line)["custom_id"] for line in given] == ["001", "002", "003"]
    # Asked as files, which can be deleted there: inside the answers they would stay for days.
    assert len(place.batches.made) == 3 and all("response_format" not in body and body["model"] == "pinta" for _, _, body in place.batches.made)
    wait_for(lambda: nothing_left(place))


def test_the_page_of_a_job_shows_each_of_its_images(place, eva):
    with page(eva, "media") as own:
        job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato", "n": 3}, headers=LATER).json()["id"]
        ended(own, job)
    assert eva.get(f"/frame/jobs/{job}").json()["images"] == 3
    for n in (1, 2, 3):
        shown = eva.get(f"/frame/jobs/{job}/images/{n}")
        assert (shown.status_code, shown.headers["Content-Type"], shown.content) == (200, "image/png", png())
        assert "sandbox" in shown.headers["Content-Security-Policy"] and f"imagen-{n}.png" in shown.headers["Content-Disposition"]
    assert [eva.get(f"/frame/jobs/{job}/images/{n}").status_code for n in (0, 4)] == [404, 404]
    place.rows("container_jobs_job", subject=OTHER, team=0)         # of another person of the project, and not of the team
    assert eva.get(f"/frame/jobs/{job}/images/1").status_code == 404


def test_what_one_makes_is_seen_by_the_owners_and_the_editors(place, eva):
    """They see it and save it, and only who ordered it changes it. A consumer sees neither the list nor the job with its address."""
    with page(eva, "media") as own:
        job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato", "n": 1}, headers=LATER).json()["id"]
        ended(own, job)
    project = eva.get(f"/frame/jobs/{job}").json()["project"]
    team = f"/frame/jobs?project={project}&team=1"
    assert eva.get(team).json() == {"jobs": [], "has_more": False, "team": True}           # it is hers
    place.rows("container_jobs_job", subject=OTHER)
    (folder,) = [path for path in place.folder.rglob(job) if path.is_dir()]                  # with its files, which are kept by person
    shutil.copytree(folder.parents[1], folder.parents[2] / hashlib.sha256(OTHER.encode()).hexdigest()[:32])
    assert eva.get(f"/frame/jobs?project={project}").json()["jobs"] == []
    (shown,) = eva.get(team).json()["jobs"]
    assert shown["id"] == job and shown["theirs"] and not shown["goes_on"]
    given = eva.get(f"{eva.get(f'/frame/jobs/{job}').json()['links']['result']}&format=png")
    assert (given.status_code, given.content) == (200, png())
    assert eva.change("POST", f"/frame/jobs/{job}/delete").status_code == 404 == eva.change("POST", f"/frame/jobs/{job}/cancel").status_code

    mine = place.people.projects[0]
    mine["members"] = (OTHER, *mine["members"])             # now another one owns it, and Eva is a consumer
    assert eva.get(team).json() == {"jobs": [], "has_more": False, "team": False}
    assert eva.get(f"/frame/jobs/{job}").status_code == 404 == eva.get(f"/frame/jobs/{job}/result?format=png").status_code


def test_a_job_that_ended_is_deleted_with_what_it_made(place, eva):
    with page(eva, "media") as own:
        job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato"}, headers=LATER).json()["id"]
        ended(own, job)
        kept = [path for path in place.folder.rglob(f"*{job}*") if path.is_dir()]
        assert kept and any(path.is_file() for path in kept[0].rglob("*"))
        place.rows("container_jobs_job", subject=OTHER)
        assert eva.change("POST", f"/frame/jobs/{job}/delete").status_code == 404
        place.rows("container_jobs_job", subject=SUBJECT)
        assert eva.change("POST", f"/frame/jobs/{job}/delete").json() == {"deleted": job}
        assert own.get(f"{JOBS}/{job}").status_code == 404 and eva.get(f"/frame/jobs/{job}").status_code == 404
        assert not kept[0].exists() and not place.rows("container_jobs_part")


def test_a_job_that_goes_on_is_not_deleted(place, eva):
    place.batches.takes = 600
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        said = eva.change("POST", f"/frame/jobs/{job}/delete")
        assert (said.status_code, said.json()["error"]["message"]) == (409, "Ese trabajo no ha terminado: cancélalo antes de borrarlo.")
        own.post(f"{JOBS}/{job}/cancel")


def test_a_short_voice_is_said_at_once_and_a_long_one_in_a_batch(place, eva):
    with page(eva, "media") as own:
        def say(text: str) -> None:
            asked = {"model": "habla", "input": text, "voice": "ryan", "response_format": "mp3", "visible_label": True}
            assert ended(own, own.post(SPEECH, json=asked, headers=LATER).json()["id"])["results"] == ["mp3"]
        say("El plazo acaba el 3 de mayo.")
        assert not place.batches.batches
        (_, _, body), = place.people.drawn
        # As it goes in a batch: the notice that was asked for is said, and its field, which is of queve, does not go.
        assert body == {"model": "habla", "voice": "ryan", "response_format": "mp3",
                        "input": "Audio generado con inteligencia artificial.\n\nEl plazo acaba el 3 de mayo."}
        say("a" * 1001)
        assert len(place.batches.made) == 1 and len(place.people.drawn) == 1
    wait_for(lambda: nothing_left(place))


def test_with_the_model_cold_what_is_asked_at_once_waits_and_is_made(place, eva):
    place.people.cold = 2
    with page(eva, "media") as own:
        job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato"}, headers=LATER).json()["id"]
        wait_for(lambda: place.people.cold < 2)
        assert own.get(f"{JOBS}/{job}").json()["status"] == "running"
        assert ended(own, job)["results"] == ["png"]
    assert len(place.people.drawn) == 1 and not place.batches.batches


def test_a_video_with_its_narration_and_its_music(place, eva):
    with page(eva, "media") as own:
        made = make(own, "video", text="Un faro en la niebla", narration="El faro del cabo se encendió en 1853.", voice="vivian", music="on")
        done = ended(own, made["id"])
        assert done["results"] == ["jpg", "mp4"]
        clip = own.get(f"{JOBS}/{made['id']}/result?format=mp4").content
    found = measured(clip)
    assert found["kinds"] == ["audio", "video"] and found["codecs"] >= {"h264"}
    # What is true of its marks: the text of its metadata, with the models that made it here.
    assert "inteligencia artificial (rueda y toca)" in found["tags"]["comment"]
    routes = {route: body for _, route, body in place.batches.made}
    assert len(place.batches.batches) == 3
    assert routes["/v1/videos"].items() >= {"model": "rueda", "size": "832x480", "num_frames": 32, "fps": 16, "prompt": "Un faro en la niebla"}.items()
    wait_for(lambda: nothing_left(place))


def test_a_song(place, eva):
    with page(eva, "media") as own:
        made = make(own, "music", text="folk, guitar", lyrics="[Verse]\nEl mar", seconds="10", format="mp3")
        ended(own, made["id"])
        found = measured(own.get(f"{JOBS}/{made['id']}/result").content)
    assert found["codecs"] == {"mp3"} and abs(found["seconds"] - 10) < 0.5 and "(toca)" in found["tags"]["comment"]
    (_, route, asked), = place.batches.made
    assert (route, asked["model"], asked["options"]["lyrics"], asked["options"]["duration_seconds"]) == ("/v1/audio/speech", "toca", "[Verse]\nEl mar", "10")
    assert asked["options"]["tags"] == asked["input"]
    wait_for(lambda: nothing_left(place))


def test_what_the_review_refuses_makes_nothing(place, eva):
    place.people.allowed = False
    with page(eva, "media") as own:
        failed = ended(own, make(own, "video", text="El rector bailando")["id"], "failed")
    assert "Imita a una persona real." in failed["error"] and not place.batches.batches


def test_a_program_asks_for_later_or_is_told_so(api):
    asked = {"model": "habla", "input": "Hola", "voice": "vivian", "response_format": "wav"}
    now = api.post(SPEECH, json=asked)
    assert (now.status_code, now.json()["error"]["code"]) == (501, "only_deferred")
    job = api.post(SPEECH, json=asked, headers=LATER).json()["id"]
    ended(api, job)
    answer = api.get(f"{JOBS}/{job}/response")
    assert answer.headers["Content-Type"] == "audio/wav" and measured(answer.content)["kinds"] == ["audio"]


@executors.handler("content.mark")
def mark(ctx):
    """That of exec-calls puts the watermark and the signature; this one, a word at the end of each image."""
    out = ctx.output()
    lines = [json.loads(line) for line in ctx.input.read_text().splitlines()]
    for image in (image for line in lines for image in line["response"]["body"]["data"]):
        image["b64_json"] = base64.b64encode(base64.b64decode(image["b64_json"]) + ctx.params["model"].encode()).decode()
    out.write_text("".join(json.dumps(line) + "\n" for line in lines))
    return out, {}


class Marks(executor_server.Executor):
    @staticmethod
    def marks() -> bool:
        return True


def test_with_a_signer_what_is_made_is_marked_and_the_page_says_nothing(tmp_path):
    server = executor_server.make_server(("127.0.0.1", 0), Marks(tmp_path / "work"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (tmp_path / "place").mkdir()
    place = Place(tmp_path / "place", f"http://127.0.0.1:{server.server_address[1]}", SERVICES_MARKING="true")
    try:
        place.people.project(TEAM, "Humanidades", SUBJECT)
        with Browser(place.url) as eva:
            eva.sign_in()
            with page(eva, "media") as own:
                said = own.get("/api/queve/v1/media/images").json()
                assert said["notice"] == "" and "visible_label" in [f["name"] for f in said["fields"]]
                job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato"}, headers=LATER).json()["id"]
                assert ended(own, job)["results"] == ["png"]
                assert own.get(f"{JOBS}/{job}/result").content == png() + b"pinta"
    finally:
        place.close()
        server.shutdown()


# -- What a project cannot --------------------------------------------------------------------------------------------------------------

def test_a_project_without_a_model_says_so_before_and_when_it_is_ordered(place, eva):
    place.people.projects[0]["models"] = ["llm", "oye", "habla"]
    state = eva.state()["projects"][0]["lacking"]
    assert set(state) == {"image", "video", "music"} and "no permite usar «rueda»" in state["video"]
    with page(eva, "media") as own:
        found = own.post("/api/queve/v1/media/video", data={"mode": "later", "text": "Un faro"})
        assert (found.status_code, found.json()["error"]["message"]) == (404, "Tu proyecto no ofrece este servicio.")
        assert own.post(IMAGES, json={"model": "pinta", "prompt": "x"}, headers=LATER).status_code == 403
        place.people.projects[0]["models"] += ["rueda"]             # the clip, and not the music that goes with it
        found = own.post("/api/queve/v1/media/video", data={"mode": "later", "text": "Un faro", "music": "on"})
        assert found.status_code == 403 and "no permite usar «toca»" in found.json()["error"]["message"]
        place.people.projects[0]["models"] = ["llm", "rueda"]       # and without anybody to say a narration
        fields = [f["name"] for f in own.get("/api/queve/v1/media/video").json()["fields"]]
        assert "text" in fields and not {"narration", "voice"} & set(fields)
    assert not place.batches.batches


def test_without_batches_only_what_the_platform_answers_is_offered(tmp_path, executor):
    place = Place(tmp_path, executor, ADAPTER_BATCHES_URL="")
    try:
        place.people.project(TEAM, "Humanidades", SUBJECT)
        with Browser(place.url) as eva:
            eva.sign_in()
            services = {service["id"]: service["state"] for service in eva.state()["services"]}
            assert services == {"transcription": "here", "speech": "here", "image": "here", "video": "missing", "music": "missing"}
            with page(eva, "media") as own:
                assert own.get("/api/queve/v1/media/video").status_code == 404
                assert own.get("/api/queve/v1/media/images").json()["waits"] == ""
                job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato"}, headers=LATER).json()["id"]
                assert ended(own, job)["results"] == ["png"]
                ended(own, make(own, "transcription", {"file": ("clase.wav", wav(2), "audio/wav")})["id"])
    finally:
        place.close()


def test_what_is_spent_is_said_and_nothing_waits_for_it(place, eva):
    place.people.projects[0].update(limit=5.0, limit_remaining=0.0)
    with page(eva, "media") as own:
        failed = ended(own, make(own, "speech", text="Hola")["id"], "failed")
    assert failed["error"].startswith("Se ha agotado el límite de gasto") and not place.batches.batches


def test_what_runs_out_in_the_middle_is_said_after_a_while(place, eva):
    """queve-nano goes on trying, and does not say it."""
    place.batches.takes = 600
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: "batch_" in str(place.rows("container_jobs_sent")))
        place.people.projects[0].update(limit=5.0, limit_remaining=0.0)
        place.rows("container_jobs_sent", moved_at=(datetime.now(UTC) - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S.%f"))
        assert ended(own, job, "failed")["error"].startswith("Se ha agotado el límite de gasto")
    wait_for(lambda: nothing_left(place))
    assert [b["status"] for b in place.batches.batches.values()] == ["cancelled"]


# -- What may happen while a batch waits --------------------------------------------------------------------------------------------------

def test_a_job_is_cancelled_there_too(place, eva):
    place.batches.takes = 600
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: place.batches.batches)
        assert own.post(f"{JOBS}/{job}/cancel").json()["status"] == "cancelled"
    wait_for(lambda: [b["status"] for b in place.batches.batches.values()] == ["cancelled"] and nothing_left(place))


def test_what_a_person_wrote_is_deleted_there_as_soon_as_it_is_read(place, eva):
    place.batches.takes = 600
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: place.batches.batches and not place.batches.files)
        assert [b["status"] for b in place.batches.batches.values()] == ["in_progress"] and not place.batches.made
        place.batches.takes = 0
        ended(own, job)


def test_the_image_of_a_video_stays_there_until_it_is_made(tmp_path, executor):
    """queve-nano reads it when it makes the video, and not with the batch."""
    place = Place(tmp_path, executor, SERVICES_VIDEO_IMAGE="video-480p")
    try:
        place.people.project(TEAM, "Humanidades", SUBJECT)
        place.batches.takes = 6
        with Browser(place.url) as eva:
            eva.sign_in()
            with page(eva, "media") as own:
                video = make(own, "video", {"file": ("faro.png", png(300, 300), "image/png")}, text="Un faro", image_consent="on")["id"]
                wait_for(lambda: [f["purpose"] for f in place.batches.files.values()] == ["user_data"])
                ended(own, video)
        wait_for(lambda: nothing_left(place))
    finally:
        place.close()


def test_a_deletion_that_fails_there_is_tried_again_and_the_job_ends_well(place, eva):
    place.batches.keeps = 4
    with page(eva, "media") as own:
        ended(own, make(own, "speech", text="Hola")["id"])
    wait_for(lambda: nothing_left(place), 60)
    assert not place.batches.files and not place.batches.keeps


def test_what_is_left_there_with_a_key_that_ended_goes_with_another_of_the_person(place, eva):
    place.batches.keeps = 1000
    with page(eva, "media") as own:
        ended(own, make(own, "speech", text="Hola")["id"])
    for key in [key for key in place.people.keys if key.startswith("sk-given-")]:
        del place.people.keys[key]
    place.batches.keeps = 0
    wait_for(lambda: nothing_left(place), 60)


def test_what_a_deleted_job_left_there_goes_too(tmp_path, executor):
    """That of a project that no longer exists: its rows go, and the batch was left there with what was written."""
    place = Place(tmp_path, executor, SERVICES_PERIOD="1")
    try:
        place.people.project(TEAM, "Humanidades", SUBJECT)
        place.batches.takes = 600
        with Browser(place.url) as eva:
            eva.sign_in()
            with page(eva, "media") as own:
                make(own, "speech", text="Hola")
                wait_for(lambda: place.batches.batches)
                place.people.gone = {f"uid-of-{TEAM}"}
                wait_for(lambda: not place.rows("container_jobs_job"), 40)
        wait_for(lambda: nothing_left(place) and [b["status"] for b in place.batches.batches.values()] == ["cancelled"], 40)
    finally:
        place.close()


def test_a_batch_goes_on_while_the_container_starts_again(place, eva):
    place.batches.takes = 6
    with page(eva, "media") as own:
        job = make(own, "video", text="Un faro")["id"]
        wait_for(lambda: place.batches.batches)
    place.again()
    with Browser(place.url) as again:
        again.sign_in()
        with page(again, "media") as own:
            ended(own, job)
    assert len(place.batches.batches) == 1 and len(place.batches.made) == 1                  # and it is paid once


def test_whoever_leaves_finds_it_done(place, eva):
    place.batches.takes = 4
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: place.batches.batches)
    eva.change("POST", "/sign-out")
    wait_for(lambda: nothing_left(place), 30)
    with Browser(place.url) as again:
        again.sign_in()
        with page(again, "media") as own:
            ended(own, job)
    assert len(place.batches.batches) == 1


def test_a_batch_whose_answer_was_lost_is_not_ordered_twice(place, eva):
    place.batches.loses_an_answer = True
    with page(eva, "media") as own:
        ended(own, make(own, "speech", text="Hola")["id"])
    assert len(place.batches.batches) == 1 and len(place.batches.made) == 1


def test_a_key_that_ends_in_the_middle_orders_the_rest_again(place, eva):
    place.batches.takes = 2
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: place.batches.batches)
        for key in [key for key in place.people.keys if key.startswith("sk-given-")]:
            del place.people.keys[key]
        ended(own, job)
    assert [b["status"] for b in place.batches.batches.values()] == ["failed", "completed"] and len(place.batches.made) == 1
    wait_for(lambda: nothing_left(place))


def test_what_is_ordered_without_a_gpu_waits_for_it(place, eva):
    place.people.off = {"pinta": 600}
    time.sleep(11)                          # what was known before
    service = next(one for one in eva.state()["services"] if one["id"] == "image")
    assert service["state"] == "stopped" and "pedirlo igualmente" in service["notice"]
    with page(eva, "media") as own:
        job = own.post(IMAGES, json={"model": "pinta", "prompt": "Un gato"}, headers=LATER).json()["id"]
        time.sleep(4)
        seen = eva.get(f"/frame/jobs/{job}").json()
        assert seen["status"] in ("queued", "running") and "Espera a que haya una GPU" in seen["waiting"] and not place.people.drawn
        place.people.off = {}
        assert ended(own, job)["status"] == "completed" and not eva.get(f"/frame/jobs/{job}").json()["waiting"]


def test_only_what_a_service_orders_says_it(place, eva, api):
    """It opens the models that the key of a consumer does not: a program that asks for a model by itself never has it."""
    with page(eva, "media") as own:
        own.post(SPEECH, json={"model": "habla", "input": "Hola " * 300, "voice": "vivian"}, headers=LATER).raise_for_status()
        wait_for(lambda: len(place.batches.said) == 1)
    api.post(SPEECH, json={"model": "habla", "input": "Hola " * 300, "voice": "vivian"}, headers=LATER).raise_for_status()
    wait_for(lambda: len(place.batches.said) == 2)
    assert place.batches.said == ["of-a-service", ""]


def test_the_key_of_a_program_that_ends_ends_its_job(place, api):
    place.batches.takes = 600
    job = api.post(SPEECH, json={"model": "habla", "input": "Hola " * 300, "voice": "vivian"}, headers=LATER).json()["id"]
    wait_for(lambda: place.batches.batches)
    owner = place.people.keys.pop(KEY)
    wait_for(lambda: "ya no vale" in str(place.rows("container_jobs_job")), 30)
    place.people.keys[KEY] = owner
    assert "ya no vale" in api.get(f"{JOBS}/{job}").json()["error"]
    wait_for(lambda: nothing_left(place), 30)


def left_of_the_key(place: Place, **left) -> None:
    place.rows("services_container_personkey", expires=(datetime.now(UTC) + timedelta(**left)).strftime("%Y-%m-%d %H:%M:%S.%f"))


@pytest.mark.parametrize("left", [{"hours": 15}, {"hours": 5}, {"minutes": 20}])
def test_nothing_ends_the_key_of_a_batch_in_progress(place, eva, left):
    """Another key cuts the former one in ten minutes, and its batch with it."""
    place.batches.takes = 4
    with page(eva, "media") as own:
        first = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: place.batches.batches)
        left_of_the_key(place, **left)
        second = make(own, "speech", text="Adiós")["id"]
        assert eva.state()["projects"]
        ended(own, first), ended(own, second)
    batches = place.batches.batches.values()
    assert [b["status"] for b in batches] == ["completed"] * 2 and len({b["key"] for b in batches}) == 1


def test_in_its_last_minutes_the_key_is_renewed_which_cuts_nothing(place, eva):
    """queve-nano only shortens a key that has more than ten minutes left."""
    place.batches.takes = 600
    with page(eva, "media") as own:
        make(own, "speech", text="Hola")
        wait_for(lambda: place.batches.batches)
        left_of_the_key(place, minutes=7)
        make(own, "speech", text="Adiós")
    assert [method for method, _ in place.people.changes].count("PUT") == 2


def test_a_model_that_refuses_a_good_key_does_not_end_that_of_a_batch(place, eva):
    """An engine with its own key wrong answers 401 too."""
    place.batches.takes = 4
    with page(eva, "media") as own:
        first = make(own, "speech", text="Hola")["id"]
        wait_for(lambda: place.batches.batches)
        place.people.refuses = [(401, {"message": "Authentication Error", "type": "auth_error"})]
        second = make(own, "video", text="Un faro")["id"]
        ended(own, first), ended(own, second)
    assert [method for method, _ in place.people.changes].count("PUT") == 1 and not place.people.refuses


def test_a_video_whose_key_ends_is_not_ordered_again_without_its_person(place, eva):
    """It is charged when it begins, and nobody says whether it had."""
    place.batches.takes = 600
    with page(eva, "media") as own:
        job = make(own, "video", text="Un faro")["id"]
        wait_for(lambda: place.batches.batches)
        for key in [key for key in place.people.keys if key.startswith("sk-given-")]:
            del place.people.keys[key]
        said = ended(own, job, "failed")["error"]
    assert "puede que ya se haya cobrado" in said and "Vuelve a encargarlo" in said and len(place.batches.batches) == 1
    wait_for(lambda: nothing_left(place))


@pytest.mark.parametrize("end, said", [("expired", "no ha tenido sitio"), ("cancelled", "ha cancelado el encargo")])
def test_a_batch_that_ends_there_before_its_time_is_said(place, eva, end, said):
    place.batches.ends = [end]
    with page(eva, "media") as own:
        assert said in ended(own, make(own, "speech", text="Hola")["id"], "failed")["error"]
    wait_for(lambda: nothing_left(place))


def test_what_an_engine_refuses_is_said(place, eva):
    place.batches.refuses = [(400, {"message": "Unknown voice", "type": "invalid_request_error"})]
    with page(eva, "media") as own:
        assert "El modelo no ha aceptado el encargo: Unknown voice" in ended(own, make(own, "speech", text="Hola")["id"], "failed")["error"]


def test_a_platform_that_does_not_answer_is_waited_for(place, eva):
    place.batches.down = True
    with page(eva, "media") as own:
        job = make(own, "speech", text="Hola")["id"]
        until(own, job, "running")
        place.batches.down = False
        ended(own, job)
