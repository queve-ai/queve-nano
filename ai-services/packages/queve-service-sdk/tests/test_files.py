"""What queve has and a service reads by its reference (files.Remote; docs/service-development-guide.md, 13.4): the files of a
job, its results and the files of the person who calls (ctx.files), by pieces and by ranges; and what a service sends, from
anything that can be read."""

import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile, TemporaryUploadedFile

from queve_common.objects import NotFound
from queve_service import QueveError, Refused, files

from test_sdk import conn, ctx_of, double  # noqa: F401 - the fixtures

AUDIO = bytes(range(256)) * 100


@pytest.fixture
def job(conn):  # noqa: F811
    return ctx_of(conn).api.jobs.create("greetings", parts=[], hold=True)["id"]


class NoSeek:
    """What only can be read, as the stream of something of queve."""

    def __init__(self, data: bytes):
        self.f = io.BytesIO(data)

    def read(self, n: int = -1) -> bytes:
        return self.f.read(n)


def test_a_file_of_a_job_by_pieces_and_by_ranges(conn, job):  # noqa: F811
    jobs = conn.api().jobs
    jobs.write(job, "input/audio.wav", AUDIO)
    file = jobs.file(job, "input/audio.wav")
    with file.open() as f:
        assert f.read(10) == AUDIO[:10] and f.read(300) == AUDIO[10:310] and f.read() == AUDIO[310:] and f.read(5) == b""
    assert file.open(10, 19).read() == AUDIO[10:20] and file.open(25_590).read() == AUDIO[25_590:]
    with file.local() as path:
        assert path.suffix == ".wav" and path.read_bytes() == AUDIO
    assert not path.exists()
    with pytest.raises(NotFound):
        jobs.file(job, "input/other").open()


def test_what_is_written_from_anything_that_can_be_read(conn, job, tmp_path):  # noqa: F811
    jobs = conn.api().jobs
    (tmp_path / "a").write_bytes(AUDIO)
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as z:
        z.writestr("a", AUDIO)
    half = io.BytesIO(AUDIO)
    half.seek(7)
    large = TemporaryUploadedFile("a", "audio/wav", len(AUDIO), None)
    large.write(AUDIO)
    jobs.write(job, "input/first", AUDIO)
    with zipfile.ZipFile(packed) as z, z.open("a") as entry:
        for data in (AUDIO, tmp_path / "a", io.BytesIO(AUDIO), half, SimpleUploadedFile("a", AUDIO), large, NoSeek(AUDIO), entry,
                     jobs.file(job, "input/first")):
            jobs.write(job, "input/x", data)
            assert jobs.read(job, "input/x") == AUDIO, data
    jobs.write(job, "input/x", "ñ")
    assert jobs.read(job, "input/x") == "ñ".encode()


def test_the_answer_of_a_view_with_something_of_queve(conn, job, rf):  # noqa: F811
    jobs = conn.api().jobs
    jobs.write(job, "result/a.wav", AUDIO)
    file = jobs.file(job, "result/a.wav")
    whole = file.response(rf.get("/"), content_type="audio/wav")
    assert (whole.status_code, whole["Content-Length"], whole["Content-Type"]) == (200, str(len(AUDIO)), "audio/wav")
    assert b"".join(whole.streaming_content) == AUDIO and 'filename="a.wav"' in whole["Content-Disposition"]
    part = file.response(rf.get("/", HTTP_RANGE="bytes=5-9"))
    assert part.status_code == 206 and b"".join(part.streaming_content) == AUDIO[5:10]
    assert part["Content-Range"] == f"bytes 5-9/{len(AUDIO)}" and part["Content-Length"] == "5"
    with pytest.raises(Refused) as beyond:
        file.response(rf.get("/", HTTP_RANGE="bytes=999999-"))
    assert (beyond.value.status, beyond.value.code) == (416, "invalid_range")


def test_the_result_of_a_job_by_pieces(conn, double, job):  # noqa: F811
    conn.api().jobs.write(job, "result/all.txt", b"hola")
    double.finish(job)
    jobs = ctx_of(conn).api.jobs
    assert jobs.result_file(job, "txt").open(1, 2).read() == b"ol" and jobs.result_file(job).read() == b"hola"


def test_the_files_of_the_person_who_calls(conn, double):  # noqa: F811
    ctx = ctx_of(conn)
    mine = ctx.files.keep(SimpleUploadedFile("clase.wav", AUDIO, content_type="audio/wav"))
    assert (mine.name, mine.size, mine.content_type) == ("clase.wav", len(AUDIO), "audio/wav") and mine.id.startswith("file-")
    again = ctx.files.get(mine.id)
    assert (again.name, again.size) == ("clase.wav", len(AUDIO)) and again.read() == AUDIO and again.open(0, 3).read() == AUDIO[:4]
    # It goes into a job by its reference, without its bytes.
    made = ctx.api.jobs.create("greetings", parts=[], inputs={"input/source": again})
    assert double.files[made["id"]]["input/source"] == AUDIO
    # Another person's, or none: as if it did not exist.
    double.join("otra")
    theirs = double.upload(b"x", person="otra")["id"]
    for file_id in (theirs, "file-nothing", "../x"):
        with pytest.raises(QueveError) as e:
            ctx.files.get(file_id)
        assert (e.value.status, e.value.code) == (404, "file_not_found")


def test_what_a_form_brings_or_names(conn, rf):  # noqa: F811
    ctx = ctx_of(conn)
    named = ctx.files.keep(AUDIO, "named.wav").id
    for request, name in ((rf.post("/", {"file": SimpleUploadedFile("brought.wav", AUDIO)}), "brought.wav"),
                          (rf.post("/", {"file_id": named}), "named.wav")):
        [file] = ctx.files.given(request)
        assert (file.name, file.size, file.read()) == (name, len(AUDIO), AUDIO)
        assert file.open(5, 9).read() == AUDIO[5:10]
        with file.local() as path:
            assert path.read_bytes() == AUDIO
    assert ctx.files.given(rf.post("/", {})) == []
    with pytest.raises(QueveError) as both:
        ctx.files.given(rf.post("/", {"file_id": named, "file": SimpleUploadedFile("a", b"x")}))
    assert both.value.status == 400
    with pytest.raises(QueveError) as nobody:
        ctx.files.given(rf.post("/", {"file_id": "file-of-another"}))
    assert nobody.value.status == 404


def test_the_length_of_what_is_sent_is_always_known():
    for data in (b"abc", "abc", io.BytesIO(b"abc"), NoSeek(b"abc")):
        with files.sized(data) as (content, size):
            assert size == 3 and (content if isinstance(content, bytes) else content.read()) == b"abc"
