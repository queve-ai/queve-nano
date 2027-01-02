"""The time stamp of what queve signs (queve_common.marking.stamps; docs/design/content-marking.md, 4.1), with the authority
of tests (marking/tsa_double.py) answering well and in every wrong way: a content is never lost nor kept waiting for it, what
has no stamp is counted, and only a stamp of trust keeps «signed by queve» after the leaf expires."""

from __future__ import annotations

import base64
import json
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

for _needed in ("c2pa", "numpy", "PIL", "av"):
    pytest.importorskip(_needed)

from queve_common import marking  # noqa: E402
from queve_common.marking import Origin, certs, stamps, tsa_double, verify  # noqa: E402
from queve_common.marking.testing import use_test_signer  # noqa: E402
from queve_common.marking.verify import check  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="without openssl")
ORIGIN = Origin("z-image-turbo")
NOBODY = "http://127.0.0.1:1/"          # an address where nobody listens


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def png() -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (32, 32), (10, 120, 200)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def authority(tmp_path):
    """An authority of tests, listening: its address, `url`, and how it answers, `way`."""
    server = tsa_double.Server(("127.0.0.1", 0), tsa_double.make(tmp_path / "tsa"))
    server.url = f"http://127.0.0.1:{server.server_port}/"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def signing(tmp_path, monkeypatch):
    for name in ("CONTENT_MARKING_ENABLED", "CONTENT_WATERMARK_ENABLED", "CONTENT_SIGNING_DIR", "CONTENT_SIGNING_CHAIN",
                 "CONTENT_SIGNING_KEY", "CONTENT_SIGNING_TSA_URL", "CONTENT_SIGNING_TSA_SECONDS", "CONTENT_SIGNING_TSA_ROOTS",
                 "CONTENT_SIGNING_ROOTS", "CONTENT_SIGNING_RETIRED"):
        monkeypatch.setenv(name, "")
    root = use_test_signer(tmp_path / "signing")
    monkeypatch.setenv("CONTENT_SIGNING_ROOTS", b64(root.read_bytes()))
    yield tmp_path / "signing"
    marking.reset()


@pytest.fixture
def ask(monkeypatch, authority):
    """The deployment asks these addresses for its stamps, and trusts the authority of tests. With time to spare for one that
    answers, since a busy machine takes long; the tests of one that does not answer give it less (hurry)."""
    def configure(*urls: str, seconds: float = 10) -> None:
        monkeypatch.setenv("CONTENT_SIGNING_TSA_URL", " ".join(urls))
        monkeypatch.setenv("CONTENT_SIGNING_TSA_SECONDS", str(seconds))
        monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", b64((authority.folder / "root.pem").read_bytes()))
        marking.reset()
    return configure


def hurry(monkeypatch, seconds: float = 0.5) -> None:
    """From now on, before an authority that is not going to answer."""
    monkeypatch.setenv("CONTENT_SIGNING_TSA_SECONDS", str(seconds))


def seen(data: bytes, tmp_path) -> dict:
    """What the public validator reads in it."""
    path = tmp_path / "file.png"
    path.write_bytes(data)
    return check.manifest_of(path, "image/png")


def counted(line: str) -> int:
    return next(int(text.rsplit(" ", 1)[1]) for text in marking.metrics().splitlines() if text.startswith(line))


def without() -> int:
    return counted('queve_marking_signatures_total{stamped="false"}')


# -- The stamp ----------------------------------------------------------------------------------------------------------------

def test_a_signature_has_the_stamp_of_the_authority(authority, ask, tmp_path):
    ask(authority.url)
    found = seen(marking.mark(png(), ORIGIN), tmp_path)
    assert verify.outcome_of(found) == "queve" and found["signed_at"]
    assert counted('queve_marking_signatures_total{stamped="true"}') == 1 and without() == 0
    assert counted("queve_marking_last_unstamped") == 0 and counted("queve_marking_authorities") == 1


def test_the_authority_gets_a_hash_and_nothing_else(authority, ask):
    ask(authority.url)
    marking.mark(png(), Origin("un-modelo"))
    (query,) = authority.asked
    assert len(query) < 100 and b"modelo" not in query and b"queve" not in query


def test_without_an_authority_it_signs_and_counts_it(tmp_path):
    marking.reset()
    found = seen(marking.mark(png(), ORIGIN), tmp_path)
    assert verify.outcome_of(found) == "queve" and found["signed_at"] is None
    assert without() == 1 and counted("queve_marking_last_unstamped") == 1 and counted("queve_marking_authorities") == 0


# -- It never stops a content -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("way, reason", [("error", "http"), ("redirect", "http"), ("garbage", "invalid"),
                                         ("replay", "invalid"), ("other-hash", "invalid"), ("hang", "timeout"),
                                         ("drips", "timeout")])
def test_whatever_the_authority_does_the_content_leaves_soon_and_signed(authority, ask, tmp_path, monkeypatch, way, reason):
    ask(authority.url)
    marking.mark(png(), ORIGIN)                     # a stamp to replay
    authority.way = way
    if reason == "timeout":
        hurry(monkeypatch)
    started = time.monotonic()
    found = seen(marking.mark(png(), ORIGIN), tmp_path)
    assert time.monotonic() - started < 9           # 31 s, and no signature, without the settings of stamps.py
    assert verify.outcome_of(found) == "queve" and found["signed_at"] is None
    assert without() == 1 and counted("queve_marking_last_unstamped") == 1
    assert counted(f'queve_marking_stamp_failures_total{{authority="127.0.0.1",reason="{reason}"}}') == 1


def test_an_authority_that_is_not_there(ask, tmp_path):
    ask(NOBODY)
    assert verify.outcome_of(seen(marking.mark(png(), ORIGIN), tmp_path)) == "queve"
    assert counted('queve_marking_stamp_failures_total{authority="127.0.0.1",reason="unreachable"}') == 1


def test_the_fallback_stamps_what_the_first_one_does_not(authority, ask, tmp_path):
    ask(NOBODY, authority.url)
    assert seen(marking.mark(png(), ORIGIN), tmp_path)["signed_at"]
    assert without() == 0 and len(authority.asked) == 1


def test_a_stamp_that_the_validator_would_not_trust_is_a_failure_now_not_in_90_days(authority, ask, tmp_path, monkeypatch):
    ask(authority.url)
    monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", "")
    for _ in range(2):
        assert seen(marking.mark(png(), ORIGIN), tmp_path)["signed_at"] is None
    assert without() == 2 and len(authority.asked) == 1         # it rests at once: its next stamp would be the same
    assert counted('queve_marking_stamp_failures_total{authority="127.0.0.1",reason="untrusted"}') == 1


def test_the_error_of_a_content_is_not_of_the_authority(authority, ask):
    import c2pa

    ask(authority.url)
    with pytest.raises(c2pa.C2paError):
        marking.sign(b"\x89PNG\r\n\x1a\n not a picture", ORIGIN, "image/png")
    assert stamps.authorities()[0].failures == 0 and without() == 0


def test_a_slow_authority_does_not_keep_the_other_signatures_waiting(authority, ask):
    ask(authority.url, seconds=1)
    authority.way = "hang"
    with ThreadPoolExecutor(8) as pool:
        started = time.monotonic()
        assert all(marking.is_marked(d) for d in pool.map(lambda _: marking.mark(png(), ORIGIN), range(8)))
    assert time.monotonic() - started < 5           # one after another, 8 s


# -- The rest of an authority that fails ----------------------------------------------------------------------------------------

def test_after_some_failures_it_is_not_asked_and_later_one_tries(authority, ask, tmp_path, monkeypatch):
    ask(authority.url)
    authority.way = "error"
    for _ in range(stamps.LIMIT + 4):
        marking.mark(png(), ORIGIN)
    assert len(authority.asked) == stamps.LIMIT and without() == stamps.LIMIT + 4
    # Its rest ends, and it still fails: one asks it, and it rests again.
    now = time.monotonic
    monkeypatch.setattr(stamps.time, "monotonic", lambda: now() + stamps.REST + 1)
    for _ in range(3):
        marking.mark(png(), ORIGIN)
    assert len(authority.asked) == stamps.LIMIT + 1
    # It works again: from the first one that tries, all have their stamp.
    authority.way = "ok"
    monkeypatch.setattr(stamps.time, "monotonic", lambda: now() + 2 * stamps.REST + 2)
    for _ in range(3):
        assert seen(marking.mark(png(), ORIGIN), tmp_path)["signed_at"]
    assert counted("queve_marking_last_unstamped") == 0


def test_only_one_signature_tries_an_authority_after_its_rest(authority, ask, monkeypatch):
    ask(authority.url)
    authority.way = "error"
    for _ in range(stamps.LIMIT):
        marking.mark(png(), ORIGIN)
    authority.way, now = "hang", time.monotonic
    hurry(monkeypatch)
    monkeypatch.setattr(stamps.time, "monotonic", lambda: now() + stamps.REST + 1)
    with ThreadPoolExecutor(6) as pool:         # those that come while it waits do not wait with it
        list(pool.map(lambda _: marking.mark(png(), ORIGIN), range(6)))
    assert len(authority.asked) == stamps.LIMIT + 1


def test_a_failure_now_and_then_does_not_rest_it(authority, ask):
    ask(authority.url)
    for _ in range(stamps.LIMIT + 1):
        for way in ("error", "ok"):
            authority.way = way
            marking.mark(png(), ORIGIN)
    assert len(authority.asked) == 2 * (stamps.LIMIT + 1)


def test_the_log_and_the_metrics_say_who_failed_and_nothing_else(ask, caplog):
    ask("http://someone:SECRET@127.0.0.1:1/path?token=SECRET")
    marking.mark(png(), Origin("un-modelo"))
    assert "127.0.0.1 failed (unreachable)" in caplog.text
    assert not any(word in caplog.text + marking.metrics() for word in ("SECRET", "un-modelo", "path"))


def test_every_series_is_there_from_the_start(ask):
    ask(NOBODY)
    said = marking.metrics()
    assert all(f'{{authority="127.0.0.1",reason="{r}"}} 0' in said for r in stamps.REASONS)
    assert 'stamped="false"} 0' in said and 'stamped="true"} 0' in said
    leaf = certs.load_chain((marking.Path(marking.os.environ["CONTENT_SIGNING_DIR"]) / "chain.pem").read_bytes())[0]
    assert counted("queve_marking_leaf_expires_timestamp_seconds") == int(leaf.not_valid_after_utc.timestamp())


# -- What the stamp is for: the validator, when the leaf has expired -------------------------------------------------------------

def test_only_a_stamp_of_trust_outlives_the_leaf(authority, ask, tmp_path, monkeypatch):
    short = tmp_path / "short"
    certs.make_test_chain(short, leaf_days=8 / 86400)
    monkeypatch.setenv("CONTENT_SIGNING_DIR", str(short))
    monkeypatch.setenv("CONTENT_SIGNING_ROOTS", b64((short / "root.pem").read_bytes()))
    ask(authority.url)
    stamped = marking.mark(png(), ORIGIN)
    ask()
    unstamped = marking.mark(png(), ORIGIN)
    broken = bytearray(stamped)
    broken[broken.rindex(b"IDAT") + 8] ^= 1
    assert verify.outcome_of(seen(unstamped, tmp_path)) == "queve"
    time.sleep(9)
    assert verify.outcome_of(seen(stamped, tmp_path)) == "queve"
    assert verify.outcome_of(seen(unstamped, tmp_path)) == "expired"
    assert verify.outcome_of(seen(bytes(broken), tmp_path)) == "altered"
    # The same stamp, of an authority that nobody trusts: it proves nothing. Nor does its root as that of a signer.
    monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", "")
    assert verify.outcome_of(seen(stamped, tmp_path)) == "expired" and seen(stamped, tmp_path)["signed_at"] is None
    # Another one with the same name, made by whoever wants to pass for it.
    forged = tsa_double.make(tmp_path / "forged")
    monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", b64((forged / "root.pem").read_bytes()))
    assert verify.outcome_of(seen(stamped, tmp_path)) == "expired"


def test_the_root_of_an_authority_does_not_sign_contents(tmp_path, monkeypatch):
    other = certs.make_test_chain(tmp_path / "other")
    monkeypatch.setenv("CONTENT_SIGNING_TSA_ROOTS", b64((other / "root.pem").read_bytes()))
    monkeypatch.setenv("CONTENT_SIGNING_DIR", str(other))
    marking.reset()
    assert verify.outcome_of(seen(marking.mark(png(), ORIGIN), tmp_path)) == "unknown"


def test_a_retired_certificate_that_signed_before_with_a_stamp_still_counts(authority, ask, signing, tmp_path, monkeypatch):
    ask(authority.url)
    stamped = marking.mark(png(), ORIGIN)
    ask()
    unstamped = marking.mark(png(), ORIGIN)
    serial = f"{certs.load_chain((signing / 'chain.pem').read_bytes())[0].serial_number:X}"

    def retired(at: str) -> None:
        monkeypatch.setenv("CONTENT_SIGNING_RETIRED", b64(json.dumps([{"serial": serial, "retired_at": at}]).encode()))

    retired("2199-01-01T00:00:00Z")
    assert verify.outcome_of(seen(stamped, tmp_path)) == "queve"
    assert verify.outcome_of(seen(unstamped, tmp_path)) == "retired"
    retired("2020-01-01T00:00:00Z")
    assert verify.outcome_of(seen(stamped, tmp_path)) == "retired"


# -- Each place where it is counted: the marking proxy and the executors ----------------------------------------------------------

def test_the_executors_give_what_they_count(ask, tmp_path):
    import httpx

    from queve_common.executors.server import Executor, make_server

    ask(NOBODY)
    server = make_server(("127.0.0.1", 0), Executor(str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        marking.mark(png(), ORIGIN)
        said = httpx.get(f"http://127.0.0.1:{server.server_port}/metrics/marking").text
    finally:
        server.shutdown()
        server.server_close()
    assert 'queve_marking_signatures_total{stamped="false"} 1' in said


def test_the_proxy_stamps_what_it_signs_and_gives_what_it_counts(authority, ask, tmp_path, monkeypatch):
    from http.server import ThreadingHTTPServer

    import httpx
    from test_marking import Engine

    from queve_common.marking.proxy import make_server

    ask(authority.url)
    engine = ThreadingHTTPServer(("127.0.0.1", 0), Engine)
    front = make_server(("127.0.0.1", 0), f"http://127.0.0.1:{engine.server_port}", "image")
    for server in (engine, front):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{front.server_port}", timeout=20) as client:
            r = client.post("/v1/images/generations", json={"model": "z-image-turbo", "prompt": "x"})
            image = base64.b64decode(r.json()["data"][0]["b64_json"])
            authority.way = "hang"
            hurry(monkeypatch)
            started = time.monotonic()
            speech = client.post("/v1/audio/speech", json={"model": "kokoro-82m", "input": "x", "response_format": "wav"})
            took = time.monotonic() - started
            said = client.get("/metrics/marking").text
    finally:
        for server in (front, engine):
            server.shutdown()
            server.server_close()
    assert seen(image, tmp_path)["signed_at"]
    assert speech.status_code == 200 and marking.is_marked(speech.content) and took < 9
    assert 'queve_marking_signatures_total{stamped="false"} 1' in said
