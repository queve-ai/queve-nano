"""The local data of a donated GPU (queve_common/local_data.py; docs/design/custom-services.md, 2.14): the references, the files where
they are opened, the request with them in it, and that nothing of a file is in what queve is told."""

import base64
import hashlib
import io
import json
import os
from pathlib import Path

import pytest

from queve_common import local_data as local
from queve_common.local_data import Folder, Invalid, Problem, Reading

SECRET = "La paciente María Quevedo, historia 4711"
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def corpus(tmp_path) -> Path:
    root = tmp_path / "corpus"
    (root / "a" / "b").mkdir(parents=True)
    (root / "a" / "b" / "nota.txt").write_text(SECRET)
    (root / "foto.png").write_bytes(PNG)
    (tmp_path / "fuera.txt").write_text("outside")
    return root


def reading(corpus: Path, *files: str, inline: int = 10_000, file: int = 10_000) -> Reading:
    return Reading("gpu", {"corpus": corpus}, list(files), file, inline)


# -- The references ------------------------------------------------------------------------------------------------------------

def test_a_reference_is_a_runner_a_folder_and_a_path_as_they_are_written():
    ref = local.parse("runner://gpu-vision/corpus/a/b c/ñ%2F1.txt")
    assert (ref.runner, ref.folder, ref.path) == ("gpu-vision", "corpus", "a/b c/ñ%2F1.txt")
    assert str(ref) == "runner://gpu-vision/corpus/a/b c/ñ%2F1.txt"
    assert str(local.parse("runner://gpu/salidas/", folder=True)) == "runner://gpu/salidas"
    assert str(local.parse("runner://gpu/salidas/x/", folder=True)) == "runner://gpu/salidas/x"


@pytest.mark.parametrize("wrong", [
    "runner://gpu/corpus/../x", "runner://gpu/corpus/a/../../x", "runner://gpu/corpus/..", "runner://gpu/corpus/./x",
    "runner://gpu/corpus//etc/passwd", "runner://gpu/corpus/a\\..\\x", "runner://gpu/corpus/a\0b", "runner://gpu/corpus/a\nb",
    "runner://gpu/corpus/", "runner://gpu/corpus", "runner://gpu", "runner:///corpus/x", "runner://gpu/../x", "runner://gpu/Corpus/x",
    "runner://g\0u/corpus/x", "runner://gpu/corpus/\ud800", "runner://gpu/corpus/" + "x" * 1025, "file-1", "/etc/passwd", None, 3, {}])
def test_what_is_not_a_reference(wrong):
    with pytest.raises(Invalid):
        local.parse(wrong)


def test_the_folders_that_whoever_starts_the_runner_declares():
    assert local.folders(" corpus=/local/corpus, audios=/local/b=c ,") == {
        "corpus": Path("/local/corpus"), "audios": Path("/local/b=c")}
    for wrong in ("corpus", "corpus=relative", "Corpus=/x", "a=/x,a=/y", "a=/x/../y", "a/b=/x", ",".join(f"a{i}=/x" for i in range(21))):
        with pytest.raises(Invalid):
            local.folders(wrong)


# -- Where a file is opened ------------------------------------------------------------------------------------------------------

def test_a_file_is_read_whole_with_its_sum(corpus):
    found = bytearray()
    assert Folder(corpus).whole("a/b/nota.txt", 1000, found.extend) == sha(SECRET.encode()) and found.decode() == SECRET


def traps(corpus: Path) -> None:
    outside = corpus.parent / "fuera.txt"
    (corpus / "enlace.txt").symlink_to(outside)
    (corpus / "dentro.txt").symlink_to("foto.png")
    (corpus / "carpeta").symlink_to(corpus.parent)
    os.link(outside, corpus / "duro.txt")
    os.mkfifo(corpus / "tubo")
    (corpus / "cero").symlink_to("/dev/zero")


@pytest.mark.parametrize("path", ["enlace.txt", "dentro.txt", "carpeta/fuera.txt", "duro.txt", "tubo", "cero", "a", "nada.txt", "../fuera.txt",
                                  "a/../../fuera.txt", "/etc/hostname"])
def test_nothing_but_a_file_of_the_folder_is_opened(corpus, path):
    """Neither a link, in or out, in any folder of the way, nor a hard one, a pipe, a device or a folder: all of them, «not there».
    Also with a path that nobody checked before."""
    traps(corpus)
    got = bytearray()
    with pytest.raises((Problem, Invalid)) as e:
        Folder(corpus).whole(path, 1000, got.extend, 3)
    assert not got
    if isinstance(e.value, Problem):
        assert str(e.value) == "local_data:not_there/3"


def test_a_link_put_after_the_job_was_ordered_is_not_followed(corpus):
    """The path was good when the job was created, and it is not when it is opened."""
    local.parse("runner://gpu/corpus/a/b/nota.txt")
    (corpus / "a" / "b" / "nota.txt").unlink()
    (corpus / "a" / "b").rmdir()
    (corpus / "a" / "b").symlink_to(corpus.parent)
    (corpus.parent / "nota.txt").write_text("outside")
    with pytest.raises(Problem, match="not_there"):
        Folder(corpus).whole("a/b/nota.txt", 1000, bytearray().extend)


def test_a_file_too_large_or_that_changes_meanwhile(corpus):
    with pytest.raises(Problem, match="too_large/1"):
        Folder(corpus).whole("a/b/nota.txt", 5, bytearray().extend, 1)
    big = corpus / "big"
    big.write_bytes(b"x" * (3 * local.BLOCK))
    for change in (lambda: os.truncate(big, 10), lambda: big.open("ab").write(b"more")):
        big.write_bytes(b"x" * (3 * local.BLOCK))
        with pytest.raises(Problem, match="changed/2"):
            Folder(corpus).whole("big", 1 << 30, lambda chunk, change=change: change(), 2)


# -- The request ---------------------------------------------------------------------------------------------------------------------

NOTE, PHOTO = "runner://gpu/corpus/a/b/nota.txt", "runner://gpu/corpus/foto.png"


def chat(*parts) -> dict:
    return {"model": "m", "messages": [{"role": "system", "content": "Resume."}, {"role": "user", "content": list(parts)}]}


def text(ref):
    return {"type": "file", "file": {"file_id": ref}}


def image(ref):
    return {"type": "image_url", "image_url": {"url": ref, "detail": "low"}}


def test_where_a_request_names_local_files():
    body = chat({"type": "text", "text": NOTE}, text(NOTE), image(PHOTO), {"type": "image_url", "image_url": PHOTO}, text("file-1"))
    assert [(p.reference, p.kind) for p in local.in_body("chat/completions", body)] == [
        (NOTE, "text"), (PHOTO, "image"), (PHOTO, "image")]
    assert local.in_body("embeddings", {"input": NOTE}) == [] == local.in_body("chat/completions", {"messages": "x"})


def composed(source: bytes, found: Reading) -> bytes:
    out = io.BytesIO()
    local.compose(io.BytesIO(source), out, found)
    return out.getvalue()


def test_a_chat_has_the_text_and_the_image_in_their_place(corpus):
    head = {"method": "POST", "path": "/v1/chat/completions", "json": chat(text(NOTE), image(PHOTO))}
    found = reading(corpus, PHOTO, NOTE)
    made = json.loads(composed(json.dumps(head).encode() + b"\n", found))
    assert made["json"]["messages"][1]["content"] == [
        {"type": "text", "text": SECRET},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(PNG).decode(), "detail": "low"}}]
    assert found.digests() == [sha(PNG), sha(SECRET.encode())]


def test_a_transcription_has_its_audio_after_its_line_as_if_it_had_been_uploaded(corpus):
    line = {"custom_id": "1", "url": "/v1/audio/transcriptions", "body": {"model": "stt"},
            "files": [{"field": "file", "name": "nota.txt", "content_type": "audio/wav", "size": 0, "local": NOTE}]}
    other = {**line, "custom_id": "2", "files": [{"field": "file", "name": "b", "content_type": "audio/wav", "size": 3}]}
    made = composed(json.dumps(line).encode() + b"\n" + json.dumps(other).encode() + b"\nabc", reading(corpus, NOTE))
    first, rest = made.split(b"\n", 1)
    n = len(SECRET.encode())
    assert json.loads(first)["files"] == [{"field": "file", "name": "nota.txt", "content_type": "audio/wav", "size": n}]
    assert rest == SECRET.encode() + json.dumps(other, ensure_ascii=False).encode() + b"\nabc"


def test_only_the_files_that_the_part_names_of_its_runner_and_its_folders(corpus):
    head = json.dumps({"path": "/v1/chat/completions", "json": chat(text(NOTE))}).encode() + b"\n"
    with pytest.raises(Problem, match="mismatch/0"):            # the request names one that the service did not give the part
        composed(head, reading(corpus, PHOTO))
    with pytest.raises(Problem, match="mismatch/2"):            # and one that it gave, which nobody read
        found = reading(corpus, NOTE, PHOTO)
        composed(head, found)
        found.digests()
    with pytest.raises(Problem, match="mismatch/1"):
        composed(head, Reading("another", {"corpus": corpus}, [NOTE], 1000, 1000))
    with pytest.raises(Problem, match="folder/1"):
        composed(head, Reading("gpu", {"other": corpus}, [NOTE], 1000, 1000))


def test_a_file_named_twice_is_the_same_both_times(corpus):
    """Two lines of a batch: one sum for the reference, so what each one read has to be it."""
    found = reading(corpus, NOTE)
    head = json.dumps({"path": "/v1/chat/completions", "json": chat(text(NOTE))}).encode() + b"\n"
    composed(head, found)
    composed(head, found)
    (corpus / "a" / "b" / "nota.txt").write_text("other")
    with pytest.raises(Problem, match="changed/1"):
        composed(head, found)


@pytest.mark.parametrize("content,kind,code", [(b"\xff\xfe" + SECRET.encode(), "text", "not_text"), (SECRET.encode(), "image", "not_image"),
                                               (b"x" * 600, "text", "too_large")])
def test_what_goes_wrong_is_a_code_without_anything_of_the_file(corpus, content, kind, code):
    (corpus / "x").write_bytes(content)
    ref = "runner://gpu/corpus/x"
    head = json.dumps({"path": "/v1/chat/completions", "json": chat(text(ref) if kind == "text" else image(ref))}).encode() + b"\n"
    with pytest.raises(Problem) as e:
        composed(head, reading(corpus, ref, inline=500))
    assert str(e.value) == f"local_data:{code}/1" and e.value.__cause__ is None
    assert local.problem_of(f"Permanent: {e.value}").code == code


def test_all_the_files_of_a_request_fit_together_in_it(corpus):
    (corpus / "x").write_bytes(b"x" * 300)
    (corpus / "y").write_bytes(b"y" * 300)
    refs = ["runner://gpu/corpus/x", "runner://gpu/corpus/y"]
    head = json.dumps({"path": "/v1/chat/completions", "json": chat(*map(text, refs))}).encode() + b"\n"
    with pytest.raises(Problem, match="too_large/2"):
        composed(head, reading(corpus, *refs, inline=500))


def test_only_the_problems_that_there_are_are_read_from_an_error():
    assert local.problem_of("local_data:not_there/3").number == 3
    for said in ("local_data:whatever/1", f"local_data:not_there/1 {SECRET}", f"{SECRET}: local_data:not_there/1", "", None):
        assert local.problem_of(said) is None


# -- What an engine refused --------------------------------------------------------------------------------------------------------------

def cleaned(tmp_path, kind: str, status: int, data: bytes) -> bytes:
    path, out = tmp_path / "output", bytearray()
    path.write_bytes(data)
    local.without_words(kind, status, path, out.extend)
    return bytes(out)


def record(custom_id: str, status: int, body, error=None) -> bytes:
    return json.dumps({"id": "r", "custom_id": custom_id, "response": {"status_code": status, "request_id": "q", "body": body},
                       "error": error}).encode() + b"\n"


def test_the_answer_of_a_call_that_the_engine_refused_does_not_repeat_the_file(tmp_path):
    refused = json.dumps({"error": {"message": f"input too long: {SECRET}"}}).encode()
    said = cleaned(tmp_path, "call.model", 400, refused)
    assert SECRET.encode() not in said and "4711" not in said.decode() and json.loads(said)["error"]["code"] == local.REFUSED
    assert cleaned(tmp_path, "call.model", 200, refused) == refused


@pytest.mark.parametrize("whole", [local.WHOLE, 1000])
def test_nor_do_the_lines_of_a_batch(tmp_path, monkeypatch, whole):
    monkeypatch.setattr(local, "WHOLE", whole)
    monkeypatch.setattr(local, "BLOCK", 300)
    long = SECRET * 100
    well = record("uno", 200, {"text": long})
    wrong = record("dos", 400, {"error": {"message": long}}, {"code": "request_failed", "message": long})
    large = json.dumps({"id": "r", "custom_id": "tres", "response": None, "error": {"code": "response_too_large", "message": "m"}}).encode() + b"\n"
    said = cleaned(tmp_path, "batch.run", 200, well + wrong + well + large)
    lines = said.splitlines(keepends=True)
    assert lines[0] == well == lines[2] and len(lines) == 4
    bad = json.loads(lines[1])
    assert "4711" not in lines[1].decode() and (bad["custom_id"], bad["error"]["code"]) == ("dos", local.REFUSED)
    assert json.loads(lines[3])["error"] == {"code": "response_too_large", "message": "m"}


# -- A result that stays --------------------------------------------------------------------------------------------------------------------

def test_a_result_stays_whole_in_its_folder_and_a_part_repeated_takes_the_place_of_its_own(tmp_path):
    made, out = tmp_path / "made", tmp_path / "salidas"
    out.mkdir()
    for content in (b"first", b"second"):
        made.write_bytes(content)
        (out / "x").mkdir(exist_ok=True)
        (out / "x" / ".job_1.json.partial").write_bytes(b"cut")
        local.keep(made, out, "x/y/job_1.json")
        assert (out / "x" / "y" / "job_1.json").read_bytes() == content
    assert [p.name for p in (out / "x" / "y").iterdir()] == ["job_1.json"]


def test_a_result_never_leaves_its_folder(tmp_path):
    made, out, outside = tmp_path / "made", tmp_path / "salidas", tmp_path / "fuera"
    made.write_bytes(b"result")
    out.mkdir()
    outside.mkdir()
    (out / "x").symlink_to(outside)
    (outside / "victim").write_bytes(b"mine")
    with pytest.raises(Problem, match="not_kept"):
        local.keep(made, out, "x/job_1.json")
    with pytest.raises(Invalid):
        local.keep(made, out, "../fuera/job_1.json")
    (out / "job_1.json").symlink_to(outside / "victim")          # the link goes, not what it names
    (out / ".job_1.json.partial").symlink_to(outside / "victim")
    local.keep(made, out, "job_1.json")
    assert (outside / "victim").read_bytes() == b"mine" and (out / "job_1.json").read_bytes() == b"result"
    assert not (out / "job_1.json").is_symlink() and sorted(p.name for p in outside.iterdir()) == ["victim"]
