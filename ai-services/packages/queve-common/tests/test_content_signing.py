"""The chain of production of the signature of the content (scripts/content-signing.sh; docs/design/content-marking.md, 4.2),
with a throwaway root made here, whose name says that it is of tests, by the commands of the minutes of the ceremony: that
root-request makes no key, that the intermediate of any other root needs people, that the leaves are what C2PA asks and
sign what the validator trusts, and their renewal."""

from __future__ import annotations

import datetime
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from queve_common import marking
from queve_common.marking import Origin, certs
from queve_common.marking.testing import use_test_signer

pytest.importorskip("c2pa")
ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/content-signing.sh"
pytestmark = pytest.mark.skipif(not SCRIPT.is_file() or not shutil.which("openssl"), reason="needs the repository and openssl")
TESTS = "queve (pruebas, no válido)"
SECRET = {"CONTENT_SIGNING_CA_PASS": "env:SECRET_OF_TESTS", "SECRET_OF_TESTS": "de-pruebas"}


def run(*args, ok: bool = True, cwd: Path | None = None, **env) -> str:
    done = subprocess.run([str(a) for a in args], cwd=cwd, env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True)
    assert (done.returncode == 0) is ok, done.stdout + done.stderr
    return done.stdout + done.stderr


def script(*args, **options) -> str:
    return run("bash", SCRIPT, *args, **options)


def make_root(folder: Path) -> None:
    """The commands of the minutes that make a root, as they are, without the password (nobody is at the terminal)."""
    minutes = (folder / "acta.md").read_text()
    commands = [line.replace(" -aes-256-cbc", "") for line in minutes.splitlines() if line.startswith("openssl ")]
    assert len(commands) == 3 and "-aes-256-cbc" in minutes
    for command in commands:
        run("bash", "-c", command, cwd=folder)


@pytest.fixture(scope="module")
def ca(tmp_path_factory) -> Path:
    """What leaves a ceremony, with a root of tests; its intermediate, with a password."""
    folder = tmp_path_factory.mktemp("ceremony") / "kit"
    script("root-request", folder, TESTS)
    make_root(folder)
    run("bash", "content-signing.sh", "intermediate", ".", cwd=folder, **SECRET)
    return folder


def load(path: Path):
    return certs.load_chain(path.read_bytes())


# -- The ceremony ---------------------------------------------------------------------------------------------------------

def test_the_request_of_a_root_makes_no_key_and_signs_nothing(tmp_path):
    folder = tmp_path / "kit"
    said = script("root-request", folder, "Proyecto de ejemplo (piloto)")
    assert "No key has been made" in said
    assert sorted(p.name for p in folder.iterdir()) == ["acta.md", "content-signing.sh", "root.cnf"]
    assert not any("PRIVATE KEY-----" in p.read_text() or "BEGIN CERTIFICATE-----" in p.read_text() for p in folder.iterdir())
    minutes, profile = (folder / "acta.md").read_text(), (folder / "root.cnf").read_text()
    assert "Proyecto de ejemplo (piloto)" in minutes and "O = Proyecto de ejemplo (piloto)\n" in profile
    assert not re.search(r"@[A-Z_]+@", minutes)
    assert run("sha256sum", folder / "root.cnf").split()[0] in minutes
    # Never over what is there, nor told to go on by itself.
    assert "not empty" in script("root-request", folder, "Otro", ok=False)
    for args in ((tmp_path / "x",), (tmp_path / "x", "--yes"), ("--run", tmp_path / "x"), (tmp_path / "x", "Otro", "--run"),
                 (tmp_path / "x", ""), (tmp_path / "x", "a\nCN = b")):
        script("root-request", *args, ok=False)
    assert not (tmp_path / "x").exists()


def test_the_intermediate_of_a_root_that_is_not_of_tests_needs_people(tmp_path):
    """Without a terminal, nothing is signed. What is there is not a root of queve, nor says its name: a certificate of a
    day, which is enough to see that the script does not take it for one of tests."""
    folder = tmp_path / "kit"
    folder.mkdir()
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-noenc", "-keyout",
        folder / "root.key", "-subj", "/CN=otra cosa", "-days", 1, "-out", folder / "root.pem")
    assert "not encrypted" in script("intermediate", folder, ok=False, **SECRET)
    run("openssl", "pkey", "-in", folder / "root.key", "-aes-256-cbc", "-passout", "pass:x", "-out", folder / "root.key")
    assert "signed by people" in script("intermediate", folder, ok=False, **SECRET)
    assert not (folder / "intermediate.pem").exists() and not (folder / "intermediate.key").exists()


def test_the_chain_of_the_ceremony_is_that_of_ca1(ca):
    from cryptography import x509

    [root], [inter] = load(ca / "root.pem"), load(ca / "intermediate.pem")
    for cert, issuer, years, length in ((root, root, 20, 1), (inter, root, 5, 0)):
        basic = cert.extensions.get_extension_for_class(x509.BasicConstraints)
        assert basic.critical and basic.value.ca and basic.value.path_length == length
        assert cert.public_key().curve.name == "secp384r1" and cert.issuer == issuer.subject
        assert abs((cert.not_valid_after_utc - cert.not_valid_before_utc).days - years * 365.25) < 2
        assert {e.oid._name for e in cert.extensions}.isdisjoint({"authorityInfoAccess", "cRLDistributionPoints"})
    assert TESTS in root.subject.rfc4514_string().replace("\\", "") and "queve Claim Signing CA 1" in inter.subject.rfc4514_string()
    assert "ENCRYPTED PRIVATE KEY" in (ca / "intermediate.key").read_text()
    assert (ca / "intermediate.key").stat().st_mode & 0o077 == 0
    assert "custodians: tests" in (ca / "ceremony.txt").read_text()
    assert "already has an intermediate" in script("intermediate", ca, ok=False, **SECRET)


def test_an_intermediate_whose_key_stays_in_its_token(tmp_path):
    """Only its request comes to the ceremony, and the name and the profile are those of queve whatever it asks."""
    folder = tmp_path / "kit"
    script("root-request", folder, TESTS)
    make_root(folder)
    run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-384", "-noenc", "-keyout",
        tmp_path / "token.key", "-subj", "/CN=lo que diga el token", "-out", tmp_path / "token.csr")
    script("intermediate", folder, tmp_path / "token.csr")
    assert not (folder / "intermediate.key").exists()
    [inter] = load(folder / "intermediate.pem")
    assert "queve Claim Signing CA 1" in inter.subject.rfc4514_string() and "token" not in inter.subject.rfc4514_string()
    leaf = tmp_path / "leaf"
    script("leaf", "x", leaf, CONTENT_SIGNING_CA_DIR=str(folder), CONTENT_SIGNING_CA_KEY=str(tmp_path / "token.key"))
    script("check", leaf)
    # A request of another curve is not taken.
    (folder / "intermediate.pem").unlink()
    run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-noenc", "-keyout",
        tmp_path / "other.key", "-subj", "/CN=x", "-out", tmp_path / "other.csr")
    assert "P-384" in script("intermediate", folder, tmp_path / "other.csr", ok=False)


# -- The leaves -----------------------------------------------------------------------------------------------------------

def test_a_leaf_is_what_c2pa_asks_and_what_it_signs_is_trusted(ca, tmp_path, monkeypatch):
    folder = tmp_path / "signer"
    said = script("leaf", "servicios", folder, CONTENT_SIGNING_CA_DIR=str(ca), **SECRET)
    assert "a leaf for servicios" in said
    leaf, inter = load(folder / "chain.pem")
    assert certs.leaf_problems(leaf) == [] and (leaf.not_valid_after_utc - leaf.not_valid_before_utc).days == 90
    assert "queve content signer (servicios)" in leaf.subject.rfc4514_string() and leaf.issuer == inter.subject
    assert (folder / "key.pem").stat().st_mode & 0o077 == 0 and folder.stat().st_mode & 0o077 == 0
    assert sorted(p.name for p in folder.iterdir()) == ["chain.pem", "key.pem", "root.pem"]     # nothing left behind
    script("check", folder)
    monkeypatch.setenv("CONTENT_MARKING_ENABLED", "true")
    before = dict(os.environ)
    try:
        use_test_signer(folder)                 # it is there: it signs with it
        from test_marking import png

        reading = marking.read(marking.mark(png(), Origin("m")), anchors=(folder / "root.pem").read_text())
        assert reading.state == "Trusted" and reading.failures == []
    finally:
        os.environ.clear()
        os.environ.update(before)
        marking.reset()


def test_a_leaf_that_cannot_be_made_changes_nothing(ca, tmp_path):
    folder = tmp_path / "signer"
    script("leaf", "x", folder, CONTENT_SIGNING_CA_DIR=str(ca), **SECRET)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    wrong = {**SECRET, "SECRET_OF_TESTS": "otra"}
    script("leaf", "x", folder, ok=False, CONTENT_SIGNING_CA_DIR=str(ca), **wrong)
    script("leaf", "Con Espacios", folder, ok=False, CONTENT_SIGNING_CA_DIR=str(ca), **SECRET)
    assert "CONTENT_SIGNING_CA_DIR" in script("leaf", "x", folder, ok=False, CONTENT_SIGNING_CA_DIR="")
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def short_leaf(ca: Path, folder: Path, days: int) -> None:
    """A leaf of a folder with fewer days left."""
    key = subprocess.run(["openssl", "pkey", "-in", ca / "intermediate.key", "-passin", "pass:de-pruebas"],
                         capture_output=True, check=True).stdout
    (folder / "ca.key").write_bytes(key)
    leaf = load(folder / "chain.pem")[0]
    run("openssl", "req", "-new", "-key", folder / "key.pem", "-subj", "/CN=x", "-out", folder / "x.csr")
    names = {a.oid._name: a.value for a in leaf.subject}
    run("openssl", "x509", "-req", "-in", folder / "x.csr", "-CA", ca / "intermediate.pem", "-CAkey", folder / "ca.key",
        "-set_subject", f"/O={names['organizationName']}/OU=queve/CN={names['commonName']}", "-days", days, "-out", folder / "x.pem")
    (folder / "chain.pem").write_text((folder / "x.pem").read_text() + (ca / "intermediate.pem").read_text())
    for name in ("ca.key", "x.csr", "x.pem"):
        (folder / name).unlink()


def test_the_renewal_is_at_sixty_days_and_gives_it_to_who_signs(ca, tmp_path):
    folder, given = tmp_path / "signer", tmp_path / "given"
    env = {"CONTENT_SIGNING_CA_DIR": str(ca), **SECRET}
    script("leaf", "example", folder, **env)
    first = load(folder / "chain.pem")[0].serial_number
    assert "nothing to renew" in script("renew", folder, "touch", given, **env)
    assert load(folder / "chain.pem")[0].serial_number == first and not given.exists()
    short_leaf(ca, folder, 29)
    # The command fails: the leaf is new, and the command is run again the next time.
    assert "is renewed, but" in script("renew", folder, "false", ok=False, **env)
    leaf = load(folder / "chain.pem")[0]
    assert leaf.serial_number != first and "(example)" in leaf.subject.rfc4514_string() and certs.leaf_problems(leaf) == []
    left = leaf.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc)
    assert 89 <= left.days <= 90
    script("renew", folder, "touch", given, **env)
    assert given.exists() and load(folder / "chain.pem")[0].serial_number == leaf.serial_number
    given.unlink()
    script("renew", folder, "touch", given, **env)
    assert not given.exists()


def test_a_leaf_that_nobody_renews_is_warned(ca, tmp_path):
    folder = tmp_path / "signer"
    script("leaf", "x", folder, CONTENT_SIGNING_CA_DIR=str(ca), **SECRET)
    assert "WARNING" not in script("check", folder)
    short_leaf(ca, folder, 20)
    run("openssl", "x509", "-in", folder / "chain.pem", "-noout", "-checkend", 0)
    assert "nobody has renewed it" in script("check", folder, ok=False)          # and this one has no profile either


def test_a_new_root_goes_before_the_one_of_before(ca, tmp_path):
    folder, other = tmp_path / "signer", tmp_path / "other"
    script("root-request", other, TESTS)
    make_root(other)
    script("intermediate", other, **SECRET)
    script("leaf", "x", folder, CONTENT_SIGNING_CA_DIR=str(ca), **SECRET)
    for _ in range(2):              # once, however many times
        script("leaf", "x", folder, CONTENT_SIGNING_CA_DIR=str(other), **SECRET)
        assert [c.serial_number for c in load(folder / "root.pem")] == [load(f / "root.pem")[0].serial_number for f in (other, ca)]


def test_a_leaf_does_not_outlive_its_intermediate(ca, tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    for name in ("root.pem", "root.key", "intermediate.key"):
        shutil.copy(ca / name, old / name)
    run("openssl", "req", "-new", "-key", old / "intermediate.key", "-passin", "pass:de-pruebas", "-subj", "/O=pruebas/CN=x",
        "-out", old / "x.csr")
    run("openssl", "x509", "-req", "-in", old / "x.csr", "-CA", old / "root.pem", "-CAkey", old / "root.key", "-days", 60,
        "-out", old / "intermediate.pem")
    assert "time for a new one" in script("leaf", "x", tmp_path / "signer", ok=False, CONTENT_SIGNING_CA_DIR=str(old), **SECRET)
