"""What is large without having it whole in memory: spool.py, forms.py and peek.py (docs/design/software-architecture.md, 2.3)."""

import errno
import io
import json
import os
import threading
import tracemalloc

import pytest

from queve_common import forms, peek
from queve_common.spool import BLOCK, Joined, NoRoom, OnDisk, Section, Spool, edited

MB = 1024 * 1024
KIND = 'multipart/form-data; boundary="limite"'


def form(*parts: tuple[str, bytes], end: bytes = b"--limite--\r\n") -> bytes:
    """`parts`: the rest of the Content-Disposition of each one, and its content."""
    return b"".join(b"--limite\r\nContent-Disposition: form-data; " + head.encode() + b"\r\n\r\n" + data + b"\r\n"
                    for head, data in parts) + end


def on_disk(data: bytes, tmp_path) -> Spool:
    found = Spool(0, str(tmp_path))
    found.write(data)
    assert found.on_disk
    return found


# -- The spool -----------------------------------------------------------------------------------------------------------

def test_it_is_in_memory_up_to_its_size_and_then_on_disk_in_a_file_without_a_name(tmp_path):
    spool = Spool(10, str(tmp_path))
    spool.write(b"0123456789")                          # exactly what fits
    assert not spool.on_disk and spool.read_at(8, 5) == b"89"
    spool.write(b"a")                                   # one byte more
    assert spool.on_disk and spool.size == 11 and spool.read_at(0, 100) == b"0123456789a"
    assert os.listdir(tmp_path) == []                   # nobody else can open it, and nothing has to clean it
    spool.close()
    for asked in (lambda: spool.read_at(0, 1), lambda: spool.write(b"x")):
        with pytest.raises(ValueError):
            asked()


def test_a_write_left_half_done_never_touches_the_file_of_another(tmp_path):
    """The request is cancelled while a thread writes: close() waits for that write, and the next one does not find the
    descriptor, which may be already that of another file."""
    spool = on_disk(b"x", tmp_path)
    failed = []

    def writes():
        try:
            for _ in range(10_000):
                spool.write(b"mine" * 1000)
        except ValueError:
            failed.append(True)

    thread = threading.Thread(target=writes)
    thread.start()
    spool.close()
    with open(tmp_path / "other", "w+b") as other:
        thread.join()
        assert failed and other.read() == b""


def test_a_full_disk_says_it(tmp_path, monkeypatch):
    spool = Spool(0, str(tmp_path), reserve=1 << 60)
    with pytest.raises(NoRoom):
        spool.write(b"x")
    real = os.statvfs
    monkeypatch.setattr(os, "statvfs", lambda fd: (_ for _ in ()).throw(OSError(errno.ENOSPC, "full")))
    with pytest.raises(NoRoom):
        spool.write(b"x")
    monkeypatch.setattr(os, "statvfs", real)
    spool.close()


@pytest.mark.parametrize("disk", (False, True))
def test_a_section_is_a_file_of_its_own(disk, tmp_path):
    data = bytes(range(256)) * 10
    spool = on_disk(data, tmp_path) if disk else Spool.of(data)
    one, other = spool.section(10, 300), spool.section(290)
    assert one.read(5) == data[10:15] and other.read(5) == data[290:295] and one.read(5) == data[15:20]
    assert one.seek(0, os.SEEK_END) == 290 == one.size and one.read(1) == b"" and one.seek(-1, os.SEEK_CUR) == 289
    assert one.seek(0) == 0 and one.read() == data[10:300] and io.BufferedReader(one).seekable()
    assert spool.find(data[250:270], 5) == 250 and spool.find(b"nothing like it") == -1


def test_what_is_looked_for_between_two_blocks_is_found(tmp_path):
    spool = on_disk(b"a" * (BLOCK - 3) + b"needle" + b"b" * BLOCK, tmp_path)
    assert spool.find(b"needle") == BLOCK - 3 and spool.find(b"needle", BLOCK - 2) == -1


def test_edited_changes_some_pieces_and_copies_nothing(tmp_path):
    spool = on_disk(b"the model is A, twice A", tmp_path)
    found = edited(spool, [(22, 23, b"C"), (13, 14, [b"BB", Section(Spool.of(b"xyz"), 1, 2)])])
    assert found.whole() == b"the model is BBy, twice C" and found.size == 25 and found.on_disk
    assert not Joined([b"a", b""]).on_disk and Joined([]).whole() == b""


def test_the_input_of_a_part_by_its_sections(tmp_path):
    (tmp_path / "input").write_bytes(b"first line\nthe audio")
    with OnDisk(tmp_path / "input") as source:
        assert source.section(11).read() == b"the audio" and source.size == 20


# -- The forms --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("disk", (False, True))
def test_the_fields_of_a_form_by_where_they_are(disk, tmp_path):
    audio = b"\r\n--limit" + os.urandom(3 * MB) + b"\r\n--limites\r\n"     # what looks like the boundary, and is not
    body = form(('name="model"', b"stt"), ('name="file"; filename="a \xc3\xb1.wav"\r\nContent-Type: audio/wav'.encode("latin-1")
                                           .decode("latin-1"), audio), ("name=empty", b""))
    source = on_disk(body, tmp_path) if disk else Spool.of(body)
    model, file, empty = forms.fields(source, KIND)
    assert forms.value(source, model) == b"stt" and model.name == model.plain == "model" and model.filename is None
    assert file.content_type == "audio/wav" and forms.content(source, file).read() == audio and file.size == len(audio)
    assert empty.name == "empty" and forms.value(source, empty) == b""
    assert source.read_at(file.head, 19) == b"Content-Disposition"
    changed = edited(source, [(model.start, model.end, b"whisper")]).whole()
    assert changed == body.replace(b"stt", b"whisper", 1)


@pytest.mark.parametrize("body", (
    b"", b"nothing", form(('name="a"', b"1"), end=b""), form(('name="a"', b"1"))[:-20], b"--limite\r\nContent-Disp",
    b"--limite and more\r\n\r\n", b"--limite\r\nX: " + b"a" * 20_000 + b"\r\n\r\n1\r\n--limite--"))
def test_a_form_that_is_not_whole_is_refused(body):
    with pytest.raises(forms.Malformed):
        forms.fields(Spool.of(body), KIND)


def test_the_limits_of_a_form(monkeypatch):
    monkeypatch.setattr(forms, "FIELD_MAX", 3)
    source = Spool.of(form(('name="a"', b"123"), ('name="b"', b"1234")))
    a, b = forms.fields(source, KIND)
    assert forms.value(source, a) == b"123"
    with pytest.raises(forms.Malformed):
        forms.value(source, b)
    monkeypatch.setattr(forms, "FIELDS_MAX", 1)
    with pytest.raises(forms.Malformed):
        forms.fields(source, KIND)
    assert forms.boundary_of("application/json") is None and forms.boundary_of("multipart/form-data") is None


def test_two_readers_that_disagree_about_the_name_of_a_field_are_seen():
    [found] = forms.fields(Spool.of(form(("name*=utf-8''model", b"x"))), KIND)
    assert (found.name, found.plain) == ("model", "")


def test_the_headers_of_a_file_do_not_let_its_name_out():
    head = forms.file_part("file", 'a"\r\nX-Other: 1.wav', "audio/wav\r\nX: 1")
    assert head == (b'Content-Disposition: form-data; name="file"; filename="a%22%0D%0AX-Other: 1.wav"\r\n'
                    b"Content-Type: application/octet-stream\r\n\r\n")


# -- The first level of a JSON ----------------------------------------------------------------------------------------------

ANSWERS = [
    {"model": "a", "choices": [{"message": {"content": 'ends in a bar \\', "tool_calls": [{"model": "not this"}]}}],
     "usage": {"prompt_tokens": 3, "details": {"cached": [1, 2]}}, "created": 1.5, "x": None, "y": True},
    {"object": "list", "data": [{"embedding": [0.1, -2e-5], "index": 0}, {"embedding": [1], "index": 1}],
     "model": 'a "quoted" \\ ñ', "usage": {"prompt_tokens": 7}},
    {"created": 1, "data": [{"b64_json": "A" * 50}] * 4}, {}, {"text": "hola", "duration": 3.5, "segments": [[], "a", 1]}]


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("indent", (None, 2))
@pytest.mark.parametrize("block", (1, 7, BLOCK))
def test_the_first_level_of_a_json(answer, indent, block, monkeypatch):
    monkeypatch.setattr(peek, "BLOCK", block)
    raw = json.dumps(answer, indent=indent, ensure_ascii=False).encode()
    found = peek.summary(Spool.of(raw))
    sizes = {k: sum(isinstance(x, (dict, list, str)) for x in v) if isinstance(v, list) else v for k, v in answer.items()}
    assert found.data == sizes
    if "model" in answer:
        assert json.loads(raw[slice(*found.model)]) == answer["model"]
    else:
        assert found.model is None


@pytest.mark.parametrize("raw", (b"", b"null", b"[1]", b'"a"', b'{"a": [1', b'{"a": "b', b'{"a": {"b": 1}', b"not json", b"}{"))
def test_what_is_not_a_whole_object_says_nothing(raw):
    assert peek.summary(Spool.of(raw)) == peek.Summary()


def test_a_long_text_of_the_first_level_is_not_kept(monkeypatch):
    monkeypatch.setattr(peek, "TEXT_MAX", 10)
    assert peek.summary(Spool.of(b'{"text": "12345678", "more": "123456789", "n": 1}')).data == {
        "text": "12345678", "more": "", "n": 1}


def test_256_mb_with_a_bounded_memory(tmp_path):
    """The memory of Python meanwhile: a few blocks."""
    piece = os.urandom(MB)
    head, tail = form(('name="model"', b"stt"), ('name="file"; filename="a.wav"', b""), end=b"")[:-2], b"\r\n--limite--\r\n"
    tracemalloc.start()
    with Spool(10 * MB, str(tmp_path)) as source:
        source.write(head)
        for _ in range(256):
            source.write(piece)
        source.write(tail)
        tracemalloc.reset_peak()
        model, file = forms.fields(source, KIND)
        sent = sum(map(len, edited(source, [(model.start, model.end, b"whisper")]).blocks()))
        assert file.size == 256 * MB and sent == source.size + 4
        scanned = tracemalloc.get_traced_memory()[1]
    with Spool(10 * MB, str(tmp_path)) as answer:
        answer.write(b'{"data": [{"b64_json": "')
        for _ in range(256):
            answer.write(b"A" * MB)
        answer.write(b'"}], "model": "x", "usage": {"prompt_tokens": 4}}')
        tracemalloc.reset_peak()
        assert peek.summary(answer).data == {"data": 1, "model": "x", "usage": {"prompt_tokens": 4}}
        peeked = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert scanned < 8 * MB and peeked < 8 * MB, (scanned // MB, peeked // MB)


# -- Where the texts of an array are (the images of an answer) ------------------------------------------------------------------

def test_where_each_text_of_an_array_is():
    """As json reads them, whatever is around, and also across the pieces that are read."""
    items = [{"b64_json": "a" * (BLOCK + 7), "url": None, "revised_prompt": 'un "faro" {[,:]} \\'}, {}, {"index": 1, "b64_json": "b\\/", "x": {"b64_json": "no", "y": ["{"]}}]
    for given in ({"created": 1, "data": items, "usage": {"data": [{"b64_json": "no"}]}, "model": "m"}, {"data": items}):
        for text in (json.dumps(given), json.dumps(given, indent=2), json.dumps(given, separators=(",", ":"), ensure_ascii=False)):
            source = Spool.of(text.encode())
            found = peek.texts(source, "data")
            assert [{k: json.loads(source.read_at(s, e - s)) for k, (s, e) in one.items()} for one in found] \
                == [{k: v for k, v in item.items() if isinstance(v, str)} for item in items]


@pytest.mark.parametrize("text, wanted", [
    ("{}", []), ('{"data": []}', []), ('{"data": 3}', []), ('{"data": ["a", 1, [{"b": "c"}]]}', []), ('[{"data": [{"a": "b"}]}]', []),
    ('{"other": [{"a": "b"}], "x": {"data": [{"a": "b"}]}}', []),
    ('{"data": [{"a": "b"}]', None), ('{"data": [{"a": "b"]}', None), ('{"data": [{"a": "b', None), ("", None), ("no", None),
    ('{"data": [{"a": "b", "a": "c"}]}', None), ('{"data": [{"a": "b"}], "data": [{"a": "c"}]}', None), ('{"data": {"a": "b"}}', None)])
def test_what_two_readers_would_read_differently_is_not_read(text, wanted):
    source = Spool.of(text.encode())
    if wanted is None:
        with pytest.raises(ValueError):
            peek.texts(source, "data")
    else:
        assert [one for one in peek.texts(source, "data") if one] == wanted
