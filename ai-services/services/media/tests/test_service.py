"""The general services of media on the SDK (api.py, generate.py, create.py, kinds.py, service.py) with the double of
queve of the SDK (the fixture queve): the same alone and installed in queve, where the double takes the place of
queve too. What is made at once goes to the doubles of the models (queve.models); what is ordered for later, to the
API of the jobs of the double, and queve.run carries each job through the hooks of its type as queve's Distribution,
with the outputs that the workers would give. Against a deployed queve: tests/e2e/jobs/test_speech_images.py,
test_transcription.py, test_video_music.py and tests/e2e/portal/test_services.py."""

import io
import json
import time
import types
import wave
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import clear_url_caches, include, path
from queve_common import webhooks
from queve_service.model_double import point_png, silent_mp3

from media import generate, kinds
from media import sdk
from media import service as media_service

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def routes(settings, queve):
    from importlib import import_module

    urls = types.ModuleType("media_test_urls")
    urls.urlpatterns = [path("", include("media.urls")), *media_service.service.hook_urls(),
                        *import_module(settings.ROOT_URLCONF).urlpatterns]
    settings.ROOT_URLCONF = urls
    clear_url_caches()
    yield
    clear_url_caches()


def bearer(queve, key: bool = False) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {queve.key if key else queve.token}"}


def page(client, queve, kind: str, data: dict | None = None, **extra):
    if data is None:
        return client.get(f"/api/queve/v1/media/{kind}", **bearer(queve), **extra)
    return client.post(f"/api/queve/v1/media/{kind}", data, **bearer(queve), **extra)


def later(client, queve, kind: str, data: dict):
    r = page(client, queve, kind, {"mode": "later", **data})
    assert r.status_code == 201, r.content
    return r.json()


def hook(client, queve, route: str, body: dict, delivery: str = "", raw: bytes | None = None, content_type: str = ""):
    raw = raw if raw is not None else json.dumps(body).encode()
    headers = {"HTTP_X_QUEVE_SERVICE_TOKEN": queve.credential,
               "HTTP_X_QUEVE_DELIVERY": delivery or f"{route}-{len(queve.requests)}"}
    if route == "events":
        headers["HTTP_X_QUEVE_SIGNATURE"] = webhooks.sign(queve.events_key, raw)
    r = client.post(f"/internal/media/v1/hooks/{route}", raw, content_type=content_type or "application/json",
                    **headers)
    assert r.status_code == 200, r.content
    return r.json()


def job_call(queve, job_id: str, **given) -> dict:
    job = queve.jobs[job_id]
    return {"id": job_id, "type": job["type"], "project": queve.project, "subject": queve.person,
            "status": job["status"], "params": job["params"], "state": queve.states.get(job_id, {}),
            "results": queve.results.get(job_id, {}), "timed_out": False, **given}


def wav(seconds: float = 2.0) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * int(8000 * seconds))
    return out.getvalue()


def zipped(files: dict[str, bytes | str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def body(response) -> bytes:
    return b"".join(response.streaming_content)


def result(queve, job_id: str, fmt: str) -> bytes:
    """Its result in a format, as who ordered it reads it: GET /jobs/<id>/result?format=, by the public API."""
    return sdk.service.api().jobs.result(job_id, fmt)


# -- The page of each service: what can be done, and at once ----------------------------------------------------------

def test_the_page_of_each_service_says_what_can_be_done_now_and_later(client, queve, monkeypatch):
    # What an image costs at once: its price in force (GET /prices), that of the model image of the core.
    prices = queve.prices_json()
    for service in prices["services"]:
        for row in service["prices"]:
            if service["aliases"] == ["image"] and row["concept"] == "image":
                row["interactive"] = "0.04"
    monkeypatch.setattr(queve, "prices_json", lambda: prices)
    info = page(client, queve, "images").json()
    assert info["now"] == {"unit_cost": 0.04, "max": 4, "refusal": ""} and info["later"] is True
    # Many images for later: a batch of the core, which the page orders by the Batch API with the model of images.
    assert info["batch"] == {"endpoint": "/v1/images/generations", "model": "image"}
    assert info["deferred_price"] == "la mitad de caro" and info["remaining"] is None
    assert [f["name"] for f in info["fields"]] == ["text", "file", "quantity", "size", "visible_label"]
    speech = page(client, queve, "speech").json()
    assert speech["now"]["max"] == 5000 and "format" in [f["name"] for f in speech["fields"]]
    queve.feature("batch_api")
    for deferred in ("transcription", "video", "music"):
        queve.feature(f"jobs_{deferred}")
        found = page(client, queve, deferred).json()
        assert found["now"] is None and found["later"] is True
    assert page(client, queve, "nada").status_code == 404
    # A type off (FEATURE_JOBS_<TYPE>, or the Batch API for the images): only at once, or nothing.
    queve.feature("batch_api", False)
    queve.feature("jobs_music", False)
    info = page(client, queve, "images").json()
    assert info["later"] is False and [f["name"] for f in info["fields"]] == ["text", "quantity", "size", "visible_label"]
    assert info["batch"] is None
    refused = page(client, queve, "images", {"mode": "later", "text": "x"})
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "invalid_mode"
    assert page(client, queve, "music").status_code == 404
    assert client.get("/api/queve/v1/media/images").status_code == 401


def test_the_page_calls_the_model_itself_and_waits_a_little(client, queve, settings):
    """One image or a short text: the call of always to the model, with Prefer: respond-async, wait=N, which the page
    makes with the token of the person; without the deferred jobs, `mode=now`."""
    call = page(client, queve, "images").json()["call"]
    assert call == {"path": "/v1/images/generations", "model": "image", "max": 4, "wait": 20}
    call = page(client, queve, "speech").json()["call"]
    assert call == {"path": "/v1/audio/speech", "model": "tts", "max": 5000, "wait": 20}
    # A platform whose model of voice says well only what is shorter, or that makes the rest when it has room, says so.
    assert page(client, queve, "images").json()["waits"] == ""
    settings.MEDIA_SPEECH_AT_ONCE, settings.MEDIA_WAITS = 1000, "Puede tardar horas."
    queve.feature("jobs_transcription")
    found = {kind: page(client, queve, kind).json() for kind in ("images", "speech", "transcription")}
    assert (found["images"]["call"]["max"], found["speech"]["call"]["max"]) == (4, 1000)
    assert [found[kind]["waits"] for kind in found] == ["Puede tardar horas.", "Puede tardar horas.", ""]
    # What its lists show is what the page sends: the model refuses a speech without its voice.
    shown = {f["name"]: f["value"] for kind in ("images", "speech") for f in page(client, queve, kind).json()["fields"]}
    assert (shown["size"], shown["voice"], shown["format"]) == ("1024x1024", "ef_dora", "mp3")
    queve.feature("jobs_transcription")
    assert page(client, queve, "transcription").json()["call"] is None
    queve.feature("jobs", False)
    info = page(client, queve, "images").json()
    assert info["call"] is None and info["now"]["max"] == 4


def test_what_is_left_and_why_nothing_can_be_made_now(client, queve):
    """GET /me/usage of the person: what they have left this week, and why they cannot ask anything at once now."""
    queve.quota, queve.refusal = 1.5, "Has alcanzado tu límite de 5 horas."
    info = page(client, queve, "images").json()
    assert info["now"]["refusal"] == "Has alcanzado tu límite de 5 horas." and info["remaining"] == 1.5
    assert ("GET", "/api/queve/v1/me/usage") in queve.requests


def test_images_at_once_are_made_by_the_models_and_only_their_maker_sees_them(client, queve):
    made = page(client, queve, "images", {"mode": "now", "text": "Un bloque en un plano inclinado",
                                           "quantity": "2", "size": "512x512"})
    assert made.status_code == 200, made.content
    assert made.json()["keep_minutes"] == 60
    call = queve.models.calls[-1]
    assert (call.body["n"], call.body["size"], call.body["prompt"]) == (2, "512x512", "Un bloque en un plano inclinado")
    urls = [r["url"] for r in made.json()["results"]]
    assert len(urls) == 2 and all("?access=" in url for url in urls)
    # The link lasts what its file does (MEDIA_GENERATED_FILES_MINUTES), not hours.
    ends = [until for _, _, until in queve._links.values()]
    assert len(ends) == 2 and all(3500 < end - time.time() <= 3600 for end in ends)
    # The link, signed for the person (the browser asks for it without the header): to see it, and to save it.
    assert body(client.get(urls[0])) == point_png()
    download = client.get(urls[0] + "&download=1")
    assert download["Content-Disposition"].startswith("attachment") and download["Content-Type"] == "image/png"
    assert client.get(urls[0].split("?", 1)[0]).status_code == 401
    # Another person: theirs are not those; its file is sealed for its maker in the own files of the service.
    token = urls[0].split("/")[-1].split("?")[0]
    assert generate.result_path(queve.project, "otra", token) is None
    assert generate.result_path(queve.project, queve.person, token).endswith(f"-{token}.png")
    # After an hour, they go (its periodic task).
    assert generate.delete_old(time.time() + generate.keep_seconds() + 1) == 2
    assert client.get(urls[0]).status_code == 404


def test_the_speech_at_once_with_its_voice(client, queve):
    made = page(client, queve, "speech", {"mode": "now", "text": "Hola", "voice": "em_alex"})
    assert made.status_code == 200 and made.json()["results"][0]["kind"] == "audio"
    assert queve.models.calls[-1].body == {"model": "tts", "input": "Hola", "response_format": "mp3",
                                            "voice": "em_alex"}
    answer = client.get(made.json()["results"][0]["url"])
    assert answer["Content-Type"] == "audio/mpeg" and body(answer) == silent_mp3()
    from_file = page(client, queve, "speech", {"mode": "now", "voice": "ef_dora",
                                                "file": SimpleUploadedFile("t.txt", "Un texto".encode())})
    assert from_file.status_code == 200 and queve.models.calls[-1].body["input"] == "Un texto"


def test_the_visible_label_is_off_and_only_goes_if_it_is_asked(client, queve):
    """docs/design/content-marking.md, 2.6: at once, a field of the call to the model; for later, the first piece."""
    for kind in ("images", "speech"):
        [field] = [f for f in page(client, queve, kind).json()["fields"] if f["name"] == "visible_label"]
        assert field["type"] == "checkbox" and not field["value"] and not field["required"]
        page(client, queve, kind, {"mode": "now", "text": "Hola"})
        assert "visible_label" not in queve.models.calls[-1].body
        assert page(client, queve, kind, {"mode": "now", "text": "Hola", "visible_label": "on"}).status_code == 200
        assert queve.models.calls[-1].body["visible_label"] is True
    queve.feature("jobs_speech")
    job = later(client, queve, "speech", {"text": "Hola", "voice": "ef_dora"})
    assert queve.parts[job["id"]][0]["params"] == {"voice": "ef_dora"}


def test_the_notice_of_a_long_speech_is_in_its_first_piece(client, queve, settings):
    settings.JOBS_SPEECH_PART_CHARACTERS = 25
    job = later(client, queve, "speech", {"text": "Primer párrafo largo.\n\nSegundo párrafo.", "voice": "em_alex",
                                           "visible_label": "on"})
    assert [p["params"] for p in queve.parts[job["id"]]] == [{"voice": "em_alex", "visible_label": True}, {"voice": "em_alex"}]
    assert [p["units"] for p in queve.parts[job["id"]]] == [21, 16]             # the notice is not charged
    assert queve.jobs[job["id"]]["params"]["visible_label"] is True


def test_the_limits_of_what_is_made_at_once(client, queve):
    many = page(client, queve, "images", {"mode": "now", "text": "uno\ndos", "quantity": "1"})
    assert many.status_code == 400 and "una sola instrucción" in many.json()["error"]["message"]
    long = page(client, queve, "speech", {"mode": "now", "text": "a" * 5001, "voice": "ef_dora"})
    assert long.status_code == 400 and "hasta 5000 caracteres" in long.json()["error"]["message"]
    assert not queve.models.calls


def test_what_the_models_refuse_and_when_they_are_saturated(client, queve):
    # The quota that ran out: as the door says it, 422 budget_exceeded (as LiteLLM 1.114.1), with the code of queve.
    queve.models.refuse("image", 422, "Has alcanzado tu límite semanal en el proyecto «Proyecto suelto».")
    refused = page(client, queve, "images", {"mode": "now", "text": "Un plano", "quantity": "1"})
    assert (refused.status_code, refused.json()["error"]["code"], refused.json()["error"]["type"]) == \
        (422, "quota_exceeded", "budget_exceeded")
    assert refused.json()["error"]["message"] == "Has alcanzado tu límite semanal en el proyecto «Proyecto suelto»."
    # Any other refusal of the models: it was not made.
    queve.models.refuse("image", 400, "El proyecto «Proyecto suelto» no ofrece la imagen.")
    refused = page(client, queve, "images", {"mode": "now", "text": "Un plano", "quantity": "1"})
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "not_made"
    queve.models.unavailable("tts")
    busy = page(client, queve, "speech", {"mode": "now", "text": "Hola", "voice": "ef_dora"})
    assert busy.status_code == 503 and busy.json()["error"]["code"] == "service_busy"


def test_with_the_key_of_the_person_a_program_and_its_link_needs_the_key(client, queve):
    key = bearer(queve, key=True)
    made = client.post("/api/queve/v1/media/images", {"mode": "now", "text": "Un plano", "quantity": "1"}, **key)
    assert made.status_code == 200, made.content
    url = made.json()["results"][0]["url"]
    assert "?access=" not in url
    assert client.get(url).status_code == 401 and body(client.get(url, **key)) == point_png()


# -- For later: the jobs of each type, led by queve through their hooks -----------------------------------------------

def test_images_for_later_are_a_batch_of_the_core_that_the_page_orders(client, queve):
    """Not a job of media (docs/design/custom-services.md, 4.13.4): its page orders a batch of /v1/images/generations
    by the Batch API of the core with the token of the person, and makes the ZIP from its answers."""
    queve.feature("batch_api")
    refused = page(client, queve, "images", {"mode": "later", "text": "Un faro\nUn barco", "size": "512x512"})
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "use_batches"
    assert "/api/openai/v1/batches" in refused.json()["error"]["message"] and not queve.jobs


def test_the_speech_for_later_by_paragraphs_and_joined_by_a_worker(client, queve, settings):
    settings.JOBS_SPEECH_PART_CHARACTERS = 25
    job = later(client, queve, "speech", {"text": "Primer párrafo largo.\n\nSegundo párrafo.", "voice": "em_alex",
                                           "format": "mp3"})
    parts = queve.parts[job["id"]]
    assert [queve.files[job["id"]][p["input"]].decode() for p in parts] == ["Primer párrafo largo.",
                                                                            "Segundo párrafo."]
    assert [p["units"] for p in parts] == [21, 16]
    assert queve.jobs[job["id"]]["params"] == {"voice": "em_alex", "format": "mp3", "characters": 37}
    assert queve.jobs[job["id"]]["title"] == "Locución"         # never what was written
    done = queve.run(job["id"], [b"flac1", b"flac2", b"the mp3"])
    assert done["status"] == "completed" and result(queve, job["id"], "mp3") == b"the mp3"
    merge = queve.parts[job["id"]][-1]
    assert (merge["kind"], merge["params"]) == ("speech.merge", {"format": "mp3", "model": "Kokoro-82M"})
    with zipfile.ZipFile(io.BytesIO(queve.files[job["id"]][merge["input"]])) as z:
        assert sorted(z.namelist()) == ["00000.flac", "00001.flac"]


def test_a_transcription_for_later_measures_the_audio_cuts_it_and_joins_the_texts(client, queve):
    upload = SimpleUploadedFile("clase.wav", wav(2.0), content_type="audio/wav")
    job = later(client, queve, "transcription", {"file": upload, "language": "es"})
    assert queve.jobs[job["id"]]["title"] == "clase.wav"
    assert queve.jobs[job["id"]]["params"] == {"language": "es", "duration": 2.0}

    def outputs(part):
        if part["kind"] == "transcription.split":
            assert queve.files[job["id"]][part["input"]] == wav(2.0)
            chunks = [{"file": "0.flac", "offset": 0.0, "duration": 1.0},
                      {"file": "1.flac", "offset": 1.0, "duration": 1.0}]
            return zipped({"0.flac": b"a", "1.flac": b"b",
                           "manifest.json": json.dumps({"duration": 2.0, "chunks": chunks})})
        n = int(part["params"]["offset"])
        return json.dumps({"text": f"Frase {n}.", "language": "es",
                           "segments": [{"start": 0.0, "end": 0.5, "text": f"Frase {n}."}]})

    done = queve.run(job["id"], outputs)
    assert done["status"] == "completed", done
    pieces = [p for p in queve.parts[job["id"]] if p["kind"] == "transcription.run"]
    assert [(p["resource"], p["units"], p["params"]["offset"]) for p in pieces] == [("stt", 1.0, 0.0),
                                                                                 ("stt", 1.0, 1.0)]
    assert result(queve, job["id"], "txt").decode() == "Frase 0.\nFrase 1.\n"
    assert "00:00:01,000 --> 00:00:01,500" in result(queve, job["id"], "srt").decode()
    full = json.loads(result(queve, job["id"], "json"))
    assert full["duration"] == 2.0 and full["language"] == "es" and len(full["segments"]) == 2
    # Not almost empty for a short audio: no notice.
    described = hook(client, queve, "jobs/transcription/describe",
                     {"job": job_call(queve, job["id"]), "aspects": ["notice"]})
    assert described == {"describe": {}}
    bad = page(client, queve, "transcription", {"mode": "later", "file": SimpleUploadedFile("x.wav", b"no es audio")})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_media"


def test_a_transcription_reserves_its_pieces_and_waits_if_they_do_not_fit(client, queve, monkeypatch):
    """Its job is ordered with its division alone (on the CPU, which reserves little: docs/design/custom-services.md,
    2.12): it gives queve its estimate, the pieces too, so that what it reserves (and whether it fits in the quota) is
    that of the whole audio (tests/e2e/jobs/test_quota.py, test_weekly_limit_exhausted)."""
    monkeypatch.setenv("MEDIA_TRANSCRIPTION_PART_SECONDS", "1")
    # A price for the transcription in the double (a model of the core: queve's comes from its list of prices), of
    # 1 credit per second of audio at once, half of it deferred.
    monkeypatch.setitem(queve.model_prices["stt"], "audio", 60.0)
    job = later(client, queve, "transcription", {"file": SimpleUploadedFile("c.wav", wav(4.0))})
    whole = queve.reservation([{"resource": "stt", "units": 4.0}])
    # The pieces, and its division on the CPU (30 s at 0,025 per minute, while queve has no history).
    assert whole == pytest.approx(2.0) and queve.jobs[job["id"]]["estimated_cost"] == "2.01"
    queve.quota = 1.0
    tight = later(client, queve, "transcription", {"file": SimpleUploadedFile("c.wav", wav(4.0))})
    assert queve.jobs[tight["id"]]["priority"] == "very_low"


def test_a_model_that_does_not_say_when_leaves_each_piece_whole(client, queve):
    job = later(client, queve, "transcription", {"file": SimpleUploadedFile("clase.wav", wav(2.0))})["id"]
    chunks = [{"file": "0.flac", "offset": 0.0, "duration": 1.5}, {"file": "1.flac", "offset": 1.5, "duration": 0.5}]
    bundle = zipped({"0.flac": b"a", "1.flac": b"b", "manifest.json": json.dumps({"duration": 2.0, "chunks": chunks})})
    queve.run(job, lambda part: bundle if part["kind"] == "transcription.split" else json.dumps({"text": f"En {part['params']['offset']}"}))
    told = result(queve, job, "srt").decode()
    assert "00:00:00,000 --> 00:00:01,500\nEn 0.0" in told and "00:00:01,500 --> 00:00:02,000\nEn 1.5" in told
    said = hook(client, queve, "jobs/transcription/describe", {"job": job_call(queve, job), "aspects": ["notice"]})
    assert said == {"describe": {"notice": kinds.UNTIMED}}


def test_an_almost_empty_transcription_says_so_to_the_person(client, queve):
    long = {"id": "j1", "type": "transcription", "project": queve.project, "subject": queve.person,
            "status": "completed", "params": {"duration": 600}, "state": {"thin": True}, "results": {}}
    described = hook(client, queve, "jobs/transcription/describe", {"job": long, "aspects": ["notice"]})
    assert described == {"describe": {"notice": kinds.THIN}}
    assert kinds.thin("hola", 600) and not kinds.thin("hola", 30) and not kinds.thin("x" * 700, 600)


def test_the_limits_of_a_job_are_settings_of_the_service(client, queve, monkeypatch):
    monkeypatch.setenv("MEDIA_MAX_SPEECH_CHARACTERS", "5")
    r = page(client, queve, "speech", {"mode": "later", "text": "Un texto largo", "voice": "ef_dora"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "text_too_long"
    monkeypatch.setenv("MEDIA_MAX_AUDIO_HOURS", "0")
    r = page(client, queve, "transcription", {"mode": "later", "file": SimpleUploadedFile("c.wav", wav(1.0))})
    assert r.status_code == 400 and r.json()["error"]["code"] == "audio_too_long"
    assert not queve.jobs


def review(allowed: bool = True, music: str = "", reason: str = "") -> bytes:
    return json.dumps({"allowed": allowed, "reason": reason, "music": music}).encode()


def test_a_video_with_its_review_narration_and_music(client, queve):
    queve.feature("jobs_video")
    queve.feature("jobs_music")
    job = later(client, queve, "video", {"text": "Un faro al atardecer", "narration": "El faro guía a los barcos.",
                                          "music": "on", "model": "video-480p", "seed": "5"})
    params = queve.jobs[job["id"]]["params"]
    assert params["seed"] == 5 and params["music"] is True and "faro" not in json.dumps(params)
    assert params["model"] == "video-480p" and queve.jobs[job["id"]]["type"] == "video_montage"
    assert queve.jobs[job["id"]]["title"] == "Vídeo"
    # Its first part, the review of the request on the LLM of the chat: the request is in the files of the job.
    request = json.loads(queve.files[job["id"]][kinds.REQUEST])
    assert request == {"prompt": "Un faro al atardecer", "narration": "El faro guía a los barcos.", "style": ""}
    by_kind = {"video.split": review(music="piano suave"), "video.run": b"clip", "speech.run": b"voz",
               "music.run": b"musica", "video.merge": zipped({"video.mp4": b"mp4", "poster.jpg": b"jpg"})}
    done = queve.run(job["id"], lambda part: by_kind[part["kind"]])
    assert done["status"] == "completed", done
    kinds_run = [p["kind"] for p in queve.parts[job["id"]]]
    assert kinds_run == ["video.split", "video.run", "speech.run", "music.run", "video.merge"]
    split, run, voice, music, merge = queve.parts[job["id"]]
    assert split["resource"] == "llm-chat" and run["resource"] == "video" and run["params"]["seed"] == 5
    # The steps of the core: they name their model, whose parameters queve adds (jobs/calls/generations.py).
    assert run["params"] == {"model": "video-480p", "seed": 5} and music["params"]["model"] == "music"
    assert json.loads(queve.files[job["id"]][music["input"]])["tags"] == "piano suave"
    assert queve.files[job["id"]][voice["input"]] == "El faro guía a los barcos.".encode()
    assert merge["params"]["mark"] and "Wan2.2 y HeartMuLa" in merge["params"]["comment"]
    with zipfile.ZipFile(io.BytesIO(queve.files[job["id"]][merge["input"]])) as z:
        assert sorted(z.namelist()) == ["music.wav", "narration.flac", "video.mp4"]
    assert result(queve, job["id"], "mp4") == b"mp4" and result(queve, job["id"], "jpg") == b"jpg"
    described = hook(client, queve, "jobs/video_montage/describe", {"job": job_call(queve, job["id"]),
                                                             "aspects": ["preview"]})
    assert described == {"describe": {"preview": {"video": "mp4", "poster": "jpg"}}}


def test_a_refused_request_fails_with_its_reason(client, queve):
    queve.feature("jobs_music")
    job = later(client, queve, "music", {"text": "Como el cantante X", "seconds": "10", "format": "mp3"})
    done = queve.run(job["id"], [review(False, reason="Imita a un artista real.")])
    assert done["status"] == "failed" and "Imita a un artista real." in done["error"]
    assert queve.jobs[job["id"]]["title"] == "Música"
    assert [p["kind"] for p in queve.parts[job["id"]]] == ["music.split"]


def test_music_without_review_starts_with_the_engine_and_its_default_style(client, queve, monkeypatch):
    queve.feature("jobs_music")
    monkeypatch.setenv("MEDIA_REVIEW", "false")
    job = later(client, queve, "music", {"text": "jazz tranquilo", "lyrics": "La la la", "seconds": "10"})
    [run] = queve.parts[job["id"]]
    assert (run["kind"], run["resource"], run["units"]) == ("music.run", "music", {"seconds": 10})
    assert json.loads(queve.files[job["id"]][run["input"]]) == {"tags": "jazz tranquilo", "lyrics": "La la la"}
    done = queve.run(job["id"], [b"wav", b"the mp3"])
    assert done["status"] == "completed" and result(queve, job["id"], "mp3") == b"the mp3"
    merge = queve.parts[job["id"]][-1]
    assert merge["kind"] == "music.merge" and merge["input"] == run["output"]
    assert "HeartMuLa" in merge["params"]["comment"]
    queve.feature("jobs_video")
    job = later(client, queve, "video", {"text": "Un faro"})
    assert [p["kind"] for p in queve.parts[job["id"]]] == ["video.run"]


def test_image_to_video_needs_the_setting_the_consent_and_a_real_image(client, queve, monkeypatch, settings):
    """Whether a model of video takes an image is of the core (`admits` of its model in the catalog of compute, with
    VIDEO_IMAGE_INPUT of the deployment): the service reads it (JOBS_LONG_MODELS)."""
    import copy

    from media import conf

    settings.JOBS_LONG_MODELS = copy.deepcopy(conf.platform("JOBS_LONG_MODELS"))
    queve.feature("jobs_video")
    monkeypatch.setenv("MEDIA_REVIEW", "false")
    image = {"image": ("foto.png", "image/png", point_png())}
    settings.JOBS_LONG_MODELS["video-480p"]["admits"]["image_input"] = False
    answer = order(client, queve, "video_montage", {"prompt": "La foto cobra vida", "image_consent": "true"}, files=image)
    assert answer["refused"]["error"]["code"] == "image_not_allowed"
    # Without it, the page has no field for it.
    assert "file" not in [f["name"] for f in page(client, queve, "video").json()["fields"]]
    settings.JOBS_LONG_MODELS["video-480p"]["admits"]["image_input"] = True
    answer = order(client, queve, "video_montage", {"prompt": "La foto cobra vida"}, files=image)
    assert answer["refused"]["error"]["code"] == "image_consent_required"
    answer = order(client, queve, "video_montage", {"prompt": "La foto cobra vida", "image_consent": "true"},
                   files={"image": ("foto.gif", "image/gif", b"GIF89a....")})
    assert answer["refused"]["error"]["code"] == "invalid_image"
    job = later(client, queve, "video", {"text": "Un faro", "image_consent": "on",
                                          "file": SimpleUploadedFile("foto.png", point_png(), content_type="image/png")})
    assert queve.files[job["id"]][kinds.IMAGE] == point_png() and queve.jobs[job["id"]]["params"]["image"] is True
    [run] = queve.parts[job["id"]]
    assert json.loads(queve.files[job["id"]][run["input"]])["image"]


def test_what_is_not_valid_is_refused_before_ordering(client, queve):
    queve.feature("jobs_music")
    music = page(client, queve, "music", {"mode": "later", "text": "jazz", "seconds": "999"})
    assert music.status_code == 400 and music.json()["error"]["code"] in ("invalid_seconds", "invalid_fields")
    # By the API of the jobs (POST /api/queve/v1/jobs, which queve sends to its `order`): the refusal, with its code.
    answer = order(client, queve, "music_montage", {"style": "", "seconds": 30})
    assert answer["refused"]["error"]["code"] == "missing_style"
    assert not queve.jobs


def order(client, queve, type_: str, fields: dict, estimate_only: bool = False, files: dict | None = None):
    """POST /api/queve/v1/jobs with a type of media, as queve passes it on to its hook `create`: its files uploaded to
    queve and given by their reference (Double.order)."""
    return queve.order(type_, fields, files, estimate_only=estimate_only)


def test_a_job_by_the_api_of_the_jobs_and_its_estimates(client, queve):
    """POST /api/queve/v1/jobs with a type of media: queve asks its `order` (create.py), which orders it by the public
    API on behalf of the person; its estimate, the parts that it would order, which queve prices."""
    audio = wav(1.0)
    made = order(client, queve, "transcription", {"language": "es"}, files={"file": ("clase.wav", "audio/wav", audio)})
    assert queve.jobs[made["job"]]["type"] == "transcription", made
    assert queve.jobs[made["job"]]["title"] == "clase.wav"
    # The audio, by its reference: queve links it into the job; the service reads it (its duration) but does not send
    # its bytes again (docs/service-development-guide.md, 13.4).
    assert queve.files[made["job"]]["input/source"] == audio
    assert queve.jobs[made["job"]]["params"]["duration"] == pytest.approx(1.0, abs=0.1)
    # The estimate of the page: by its quantity (characters, seconds) and the other fields of its form.
    speech = order(client, queve, "speech", {"quantity": "100"}, True)["parts"]
    assert speech == [{"kind": "speech.run", "resource": "tts", "units": 100}, {"kind": "speech.merge",
                                                                               "resource": "cpu"}]
    queve.feature("jobs_music")
    found = order(client, queve, "video_montage", {"quantity": "1", "model": "video-720p", "narration": "70",
                                                    "music": "1"}, True)["parts"]
    assert [p["kind"] for p in found] == ["video.split", "video.run", "speech.run", "music.run", "video.merge"]
    assert found[1]["params"]["model"] == "video-720p" and found[2]["units"] == 70
    # Without a quantity: that of what it would order.
    assert [p["kind"] for p in order(client, queve, "music_montage", {"style": "jazz", "seconds": 20},
                                     True)["parts"]] == [
        "music.split", "music.run", "music.merge"]


def test_each_type_needs_its_service_in_the_project_and_its_feature(client, queve):
    queve.manifest = {**queve.manifest, "service": [s for s in queve.manifest["service"] if s["id"] != "speech"]}
    assert page(client, queve, "speech").status_code == 404
    queve.feature("jobs_video", False)
    assert page(client, queve, "video").status_code == 404


# -- What it adds to queve, and its data -------------------------------------------------------------------------------

def test_its_buttons_in_the_services_of_the_project(client, queve):
    for name in ("jobs", "batch_api", "jobs_speech", "jobs_transcription"):
        queve.feature(name)
    queve.feature("jobs_video", False)
    queve.feature("jobs_music", False)
    found = hook(client, queve, "contributions", {"point": "service-buttons", "project": queve.project})
    assert [(b["id"], b["page"], b["note"]) for b in found["items"]] == [
        ("image", "project_images", "Al momento o cuando se pueda"),
        ("speech", "project_speech", "Al momento o cuando se pueda"),
        ("transcription", "project_transcription", "Audios y vídeos largos, en diferido")]
    queve.feature("batch_api", False)
    queve.feature("jobs_video")
    found = hook(client, queve, "contributions", {"point": "service-buttons", "project": queve.project},
                 delivery="b2")
    assert [(b["id"], b["note"]) for b in found["items"]][0] == ("image", "Al momento")
    assert "video" in [b["id"] for b in found["items"]]


def test_its_files_go_with_the_project_by_its_call_back(client, queve):
    page(client, queve, "images", {"mode": "now", "text": "Un plano", "quantity": "2"})
    assert hook(client, queve, "remaining", {"project": queve.project}) == {"remaining": 2}
    event = {"id": "e1", "type": "project.deleting", "project": queve.project, "data": {"slug": queve.project},
             "created_at": "2026-12-14T00:00:00Z"}
    hook(client, queve, "events", event, delivery="e1")
    hook(client, queve, "events", event, delivery="e1-again")
    assert queve.deletions[0] == {"project": queve.project, "event": "e1"}
    assert hook(client, queve, "remaining", {"project": queve.project}, delivery="r2") == {"remaining": 0}


def test_its_periodic_task_deletes_what_was_made_at_once_after_its_setting(client, queve, monkeypatch):
    monkeypatch.setenv("MEDIA_GENERATED_FILES_MINUTES", "1")
    assert generate.keep_seconds() == 60
    page(client, queve, "speech", {"mode": "now", "text": "Hola", "voice": "ef_dora"})
    r = client.post("/internal/media/v1/hooks/periodic/generated-files", b"{}", content_type="application/json",
                    HTTP_X_QUEVE_SERVICE_TOKEN=queve.credential, HTTP_X_QUEVE_DELIVERY="p1")
    assert r.status_code == 200, r.content
    assert generate.delete_old(time.time() + 30) == 0
    assert generate.delete_old(time.time() + 61) == 1


def test_its_code_registers_what_its_manifest_names():
    """The manifest in the format of the contract names no code: what answers each call back, its code registers it."""
    from queve_service.capabilities import manifest_of

    assert media_service.receiver.problems(manifest_of("media")) == []


def test_the_notice_of_a_job_ordered_says_its_cost_and_its_end_as_queve_says_them():
    from datetime import timedelta

    from django.utils import timezone

    from media.api import ordered_message
    soon = timezone.localtime().replace(hour=23, minute=59, second=0, microsecond=0)
    assert ordered_message({"priority": "normal", "estimated_cost": "1500.50", "estimated_end": int(soon.timestamp())}) \
        == "Encargado. Coste estimado: 1.500,5 créditos; fin estimado hoy hacia las 23:59. Te avisaremos al terminar."
    later = soon + timedelta(days=1)
    assert "mañana hacia las 23:59" in ordered_message({"estimated_cost": "0.00", "estimated_end": int(later.timestamp())})
    assert ordered_message({"estimated_cost": "0.004"}).startswith("Encargado. Coste estimado: menos de 0,01 créditos.")
    assert "prioridad muy baja" in ordered_message({"priority": "very_low", "estimated_cost": "2.00"})


def test_without_prices_nor_notices_nor_marks_nothing_promises_them(client, queve, settings):
    """Another platform (docs/design/platform-adapter.md): what it lacks is not shown, or it is said."""
    queve.lack("prices@1", "notices@1", "marking@1")
    settings.JOBS_TTS_VOICES, settings.JOBS_TTS_DEFAULT_VOICE = [("vivian", "Vivian")], "vivian"
    said = {kind: page(client, queve, kind).json() for kind in ("images", "speech")}
    for found in said.values():
        assert "sin ninguna marca" in found["notice"] and found["remaining"] is None and found["now"]["unit_cost"] == 0
        assert "no se ven" not in json.dumps(found, ensure_ascii=False)
    fields = {kind: {f["name"]: f for f in found["fields"]} for kind, found in said.items()}
    assert "visible_label" not in fields["images"] and fields["speech"]["visible_label"]["help"] == "Opcional."
    assert fields["speech"]["voice"]["choices"] == [["vivian", "Vivian"]] and fields["speech"]["voice"]["value"] == "vivian"
    made = later(client, queve, "speech", {"text": "Hola"})
    assert made["message"] == "Encargado. Puedes salir de la página: lo tendrás en «Trabajos»."
    # A model of speech whose voices nobody says: its own one.
    settings.JOBS_TTS_VOICES = []
    assert "voice" not in {f["name"] for f in page(client, queve, "speech").json()["fields"]}


def test_a_transcription_for_later_may_name_a_file_of_queve(client, queve):
    """`file_id` instead of the file (docs/service-development-guide.md, 7): only one of the person who calls."""
    queve.feature("jobs_transcription")
    audio = wav(3.0)
    mine = queve.upload(audio, "clase.wav", "audio/wav")["id"]
    job = later(client, queve, "transcription", {"file_id": mine, "language": "es"})
    assert job["params"]["duration"] == pytest.approx(3, abs=0.1) and queve.files[job["id"]]["input/source"] == audio
    queve.join("otra")
    theirs = queve.upload(audio, "clase.wav", person="otra")["id"]
    jobs = len(queve.jobs)
    refused = page(client, queve, "transcription", {"mode": "later", "file_id": theirs})
    assert refused.status_code == 404 and refused.json()["error"]["code"] == "file_not_found" and len(queve.jobs) == jobs


def test_the_subtitles_go_by_sentences():
    """Of a short recording, Whisper gives one segment with everything; of a long one, one each few seconds."""
    from media.kinds import CUE, cues, subtitles

    found = cues([{"start": 0, "end": 7, "text": " Buenos días a todos. Hoy hablamos de los bigramas. ¿Alguna pregunta? No."},
                  {"start": 9.5, "end": 12, "text": " Seguimos."}])
    assert [cue["text"] for cue in found] == ["Buenos días a todos.", "Hoy hablamos de los bigramas.", "¿Alguna pregunta? No.", "Seguimos."]
    assert (found[0]["start"], found[2]["end"], found[3]["start"], found[3]["end"]) == (0, 7, 9.5, 12)
    assert all(before["end"] <= after["start"] for before, after in zip(found, found[1:]))
    assert subtitles(found, vtt=False).startswith("1\n00:00:00,000 --> 00:00:02,0")
    long = "La probabilidad de una palabra dada la anterior se estima con suavizado de Laplace, donde V es el tamaño del vocabulario, y olvidarlo es un error."
    pieces = [cue["text"] for cue in cues([{"start": 0, "end": 9, "text": long}])]
    assert " ".join(pieces) == long and len(pieces) == 2 and all(len(piece) <= CUE for piece in pieces) and pieces[0].endswith(",")
    assert all(len(cue["text"]) <= CUE for cue in cues([{"start": 0, "end": 30, "text": "palabra " * 60}]))
    assert cues([{"start": 0, "end": 1, "text": " "}]) == []
    crossed = cues([{"start": 0, "end": 2.04, "text": "Una frase entera."}, {"start": 2.027, "end": 4, "text": "Y otra frase entera."}])
    assert crossed[0]["end"] == crossed[1]["start"] == 2.027
