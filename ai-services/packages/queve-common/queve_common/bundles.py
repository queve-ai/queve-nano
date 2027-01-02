"""The manifest of a bundle of the runners (docs/design/custom-services.md, 2.14): its form and its signature, checked with the same
code by who runs it (worker/agent/runner/bundles.py), who builds it (worker/agent/runner/build.py) and the mirror of queve, which
serves it (portal/jobs/runners/bundles.py).

- **The manifest** (JSON) says the bundle: its name, its version, its kind, its architecture (and the GPUs that it was compiled for,
  and the major version of CUDA that it needs), its artifacts (each with its file name, its SHA-256, its size, its path in the
  mirror and its URL of origin), the command that starts its engine and the options that the command admits.
- **Its name is its digest,** the SHA-256 of its bytes: a recipe says the bundle by it.
- **Its signature,** apart: ECDSA P-256 with SHA-256 over its bytes, in base64, by a key among those that whoever checks it trusts.
  It is what `openssl dgst -sha256 -sign <key> <manifest> | base64 -w0` gives: who signs needs nothing of queve.

verify() checks the three before anything of the bundle is used. Its options, by type: a text, an int, a number, some choices, a
flag (without a value), a JSON object (one argument, as it is) and a file of the weights of the load (its place in the cache of
Hugging Face, wherever the recipe had it)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

SCHEMA = 1
KINDS = ("tarball", "uv")
ARCHITECTURES = ("amd64", "arm64")
SHA256 = re.compile(r"[0-9a-f]{64}")
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
# The file name of an artifact: a wheel, a tarball. Never a path.
FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,199}")
# The value of a text option: never something that the engine could read as another option.
TEXT = re.compile(r"[A-Za-z0-9_.:/@=+][A-Za-z0-9_.:/@=+-]{0,199}")
PLACEHOLDER = re.compile(r"\{([a-z0-9_-]+)\}")
# Those of the runner, not options: where the bundle is, its Python, the port and the local key of its engine.
OWN = ("bundle", "python", "port", "key")
OPTION_TYPES = ("text", "int", "number", "flag", "json", "weights")
# A file of the weights of a load, in the layout of the cache of Hugging Face: whatever the recipe had before it is of its machine.
WEIGHTS = re.compile(r"(?:.*/)?(models--([A-Za-z0-9][A-Za-z0-9._-]*?)--([A-Za-z0-9][A-Za-z0-9._-]*)/snapshots/([0-9a-f]{40})"
                     r"/((?:[A-Za-z0-9_][A-Za-z0-9_.+-]*/)*[A-Za-z0-9_][A-Za-z0-9_.+-]*))")
# One that comes in several files, named by the first one (llama.cpp).
SPLIT = re.compile(r"(.*)-00001-of-(\d{5})(\.gguf)")
GPU = re.compile(r"sm_\d{2,3}")
# Neither the manifest nor its signature are larger: a mirror that gives more gives something else.
MANIFEST_MAX = 4 << 20


class Refused(Exception):
    """The bundle is not run: its manifest, its signature or an artifact does not serve (the message says why)."""


def load_keys(pem: str) -> list:
    """The public keys that the runner trusts, from a PEM text with one or more of them (RUNNER_BUNDLE_KEYS, a file)."""
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    keys = []
    for block in re.findall(r"-----BEGIN PUBLIC KEY-----.+?-----END PUBLIC KEY-----", pem, re.S):
        keys.append(load_pem_public_key(block.encode()))
    return keys


def sign(raw: bytes, private_pem: bytes) -> str:
    """The signature of a manifest (the build of a bundle; the tests): ECDSA P-256 with SHA-256, in base64."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    key = load_pem_private_key(private_pem, password=None)
    return base64.b64encode(key.sign(raw, ec.ECDSA(hashes.SHA256()))).decode()


def signed(raw: bytes, signature: str | None, keys: list) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec

    if not signature or not keys:
        return False
    try:
        decoded = base64.b64decode(signature.strip(), validate=True)
    except (binascii.Error, ValueError):
        return False
    for key in keys:
        try:
            key.verify(decoded, raw, ec.ECDSA(hashes.SHA256()))
            return True
        except (InvalidSignature, TypeError, ValueError):
            continue
    return False


@dataclass(frozen=True)
class Artifact:
    file: str
    sha256: str
    size: int
    mirror: str = ""
    origin: str = ""


@dataclass(frozen=True)
class Manifest:
    digest: str
    name: str
    version: str
    kind: str
    arch: str
    artifacts: tuple[Artifact, ...]
    command_template: tuple[str, ...]
    options: dict = field(default_factory=dict)
    env: dict = field(default_factory=dict)
    python: str = ""
    # The file, among its artifacts, with that Python (a build of its own, without the system's); empty: one that uv has already.
    interpreter: str = ""
    cuda: str = ""
    # The GPUs that it was compiled for (sm_70…); empty: it does not say.
    gpus: tuple[str, ...] = ()
    # The path that answers 200 once its engine is ready (with its local key), as /v1/models; empty: none.
    ready: str = ""
    raw: bytes = b""

    def command(self, options: dict, port: int, folder: Path, key: str = "", weights: Path | str = "") -> list[str]:
        """The command of its engine with those options (those of a recipe), which have to be among those that it
        admits; its placeholders, filled. Any other option, or a value that is not of its kind, is refused. `weights`: the
        cache of Hugging Face of this machine."""
        values: dict[str, str | None] = {}
        for name, value in options.items():
            spec = self.options.get(name)
            if spec is None:
                raise Refused(f"the bundle {self.name} does not admit the option {name}")
            values[name] = _option(name, value, spec, weights)
        own = {"bundle": str(folder), "python": str(folder / "env" / "bin" / "python"), "port": str(port), "key": key}
        used: set[str] = set()

        def fill(text: str) -> str:
            def one(match):
                name = match.group(1)
                if name in own:
                    return own[name]
                if values.get(name) is None:
                    raise Refused(f"the bundle {self.name} needs the option {name}")
                used.add(name)
                return values[name]
            return PLACEHOLDER.sub(one, text)

        command = [fill(part) for part in self.command_template]
        for name in sorted(set(values) - used):
            command += [f"--{name}"] if values[name] is None else [f"--{name}", values[name]]
        return command

    def weights_files(self, options: dict) -> dict[tuple[str, str], tuple[str, ...]]:
        """The files that those options name, by repository and commit: a repository with its weights in many formats is not
        brought whole. One in several pieces, all of them."""
        found: dict[tuple[str, str], set[str]] = {}
        for name, value in options.items():
            if (self.options.get(name) or {}).get("type") == "weights":
                _, org, repository, commit, file = _weights(name, value)
                split = SPLIT.fullmatch(file)
                files = [f"{split[1]}-{i:05d}-of-{split[2]}{split[3]}" for i in range(1, int(split[2]) + 1)] if split else [file]
                found.setdefault((f"{org}/{repository}", commit), set()).update(files)
        return {k: tuple(sorted(v)) for k, v in found.items()}

    def environment(self, port: int, folder: Path, key: str = "") -> dict[str, str]:
        """The variables that its manifest gives its engine, with the placeholders of the runner filled."""
        own = {"bundle": str(folder), "python": str(folder / "env" / "bin" / "python"), "port": str(port), "key": key}
        return {name: PLACEHOLDER.sub(lambda m: own.get(m.group(1), m.group(0)), value)
                for name, value in self.env.items()}


def _weights(name: str, value) -> tuple[str, ...]:
    match = WEIGHTS.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise Refused(f"option {name}: a file of the weights (models--<org>--<name>/snapshots/<commit>/<file>)")
    return match.groups()


def _option(name: str, value, spec: dict, weights: Path | str = "") -> str | None:
    """Its value as the argument of the engine; None: a flag, which has none."""
    if "choices" in spec:
        if value not in spec["choices"]:
            raise Refused(f"option {name}: one of {', '.join(spec['choices'])}")
        return str(value)
    if spec.get("type") == "flag":
        if value not in (True, "true"):
            raise Refused(f"option {name}: a flag, without a value")
        return None
    if spec.get("type") == "json":
        try:
            found = json.loads(value)
        except (TypeError, ValueError):
            found = None
        if not isinstance(found, dict):
            raise Refused(f"option {name}: a JSON object")
        return json.dumps(found, separators=(",", ":"))
    if spec.get("type") == "weights":
        path = _weights(name, value)[0]
        if not weights:
            raise Refused(f"option {name}: this runner has no weights")
        return str(Path(weights) / path)
    if spec.get("type") == "int":
        if isinstance(value, bool) or not isinstance(value, int) and not (isinstance(value, str) and value.isdigit()):
            raise Refused(f"option {name}: an integer")
        return str(int(value))
    if spec.get("type") == "number":
        try:
            return repr(float(value))
        except (TypeError, ValueError):
            raise Refused(f"option {name}: a number") from None
    if not isinstance(value, str) or not TEXT.fullmatch(value):
        raise Refused(f"option {name}: a text without spaces that does not start with -")
    return value


def _artifact(value, i: int) -> Artifact:
    if not isinstance(value, dict):
        raise Refused(f"artifacts[{i}]: an object")
    file, sha, size = value.get("file"), value.get("sha256"), value.get("size")
    if not isinstance(file, str) or not FILE.fullmatch(file) or ".." in file:
        raise Refused(f"artifacts[{i}].file: a file name")
    if not isinstance(sha, str) or not SHA256.fullmatch(sha):
        raise Refused(f"artifacts[{i}].sha256: 64 hexadecimal digits")
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise Refused(f"artifacts[{i}].size: a positive integer")
    mirror, origin = value.get("mirror") or "", value.get("origin") or ""
    if mirror and mirror != f"sha256/{sha}":
        raise Refused(f"artifacts[{i}].mirror: sha256/<its sum>")
    if origin and urlparse(origin).scheme != "https":
        raise Refused(f"artifacts[{i}].origin: an https URL")
    if not mirror and not origin:
        raise Refused(f"artifacts[{i}]: in the mirror, at its origin or both")
    return Artifact(file, sha, size, mirror, origin)


def _spec(spec: dict) -> bool:
    if "choices" in spec:
        return isinstance(spec["choices"], list) and bool(spec["choices"])
    return spec.get("type", "text") in OPTION_TYPES


def verify(raw: bytes, signature: str | None, keys: list, digest: str | None = None,
           check_signature: bool = True) -> Manifest:
    """The manifest of a bundle, if it is the one named (its digest), its signature is of a key that whoever asks
    trusts, and its form is valid. Refused otherwise; nothing is downloaded before. Without check_signature, only that
    of an installed bundle (its signature was checked when it was installed, and its folder is read-only), by its
    digest."""
    found = hashlib.sha256(raw).hexdigest()
    if digest is not None and found != digest:
        raise Refused(f"the manifest is not the one named: its digest is {found}, not {digest}")
    if check_signature and not signed(raw, signature, keys):
        raise Refused("the manifest has no valid signature of a key that this runner trusts")
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, ValueError):
        raise Refused("the manifest is not JSON") from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise Refused(f"the manifest is not of schema {SCHEMA}")
    name, version, kind, arch = data.get("name"), data.get("version"), data.get("kind"), data.get("arch", "any")
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise Refused("name: lower case, digits, dots and dashes")
    if not isinstance(version, str) or not TEXT.fullmatch(version):
        raise Refused("version: a text without spaces")
    if kind not in KINDS:
        raise Refused(f"kind: one of {', '.join(KINDS)}")
    if arch not in ("any", *ARCHITECTURES):
        raise Refused("arch: any, amd64 or arm64")
    artifacts = data.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise Refused("artifacts: a list of at least one")
    parsed = tuple(_artifact(a, i) for i, a in enumerate(artifacts))
    if len({a.file for a in parsed}) != len(parsed):
        raise Refused("artifacts: two with the same file name")
    command = data.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(c, str) and c for c in command):
        raise Refused("command: a list of texts")
    options = data.get("options") or {}
    if not isinstance(options, dict) or not all(isinstance(k, str) and NAME.fullmatch(k) and k not in OWN
                                                and isinstance(v, dict) and _spec(v) for k, v in options.items()):
        raise Refused("options: by name, each one with its type or its choices")
    env = data.get("env") or {}
    if not isinstance(env, dict) or not all(isinstance(k, str) and re.fullmatch(r"[A-Z_][A-Z0-9_]*", k)
                                            and isinstance(v, str) for k, v in env.items()):
        raise Refused("env: variables in upper case with their text")
    python = data.get("python") or ""
    if kind == "uv" and not (isinstance(python, str) and re.fullmatch(r"3\.\d{1,2}(\.\d{1,2})?", python)):
        raise Refused("python: the version of Python of its environment (3.13)")
    interpreter = data.get("interpreter") or ""
    if interpreter and (kind != "uv" or interpreter not in {a.file for a in parsed} or not str(interpreter).endswith(".tar.gz")):
        raise Refused("interpreter: one of its artifacts (.tar.gz), in one of uv")
    gpus = data.get("gpus") or []
    if not isinstance(gpus, list) or not all(isinstance(g, str) and GPU.fullmatch(g) for g in gpus):
        raise Refused("gpus: a list of architectures of GPU (sm_70…)")
    cuda = data.get("cuda") or ""
    if not isinstance(cuda, str) or (cuda and not re.fullmatch(r"\d{1,3}", cuda)):
        raise Refused("cuda: the major version of CUDA that it needs, or none")
    ready = data.get("ready") or ""
    if not isinstance(ready, str) or (ready and not re.fullmatch(r"/[A-Za-z0-9/_.-]{0,99}", ready)):
        raise Refused("ready: a path, as /v1/models")
    return Manifest(found, name, version, kind, arch, parsed, tuple(command), options, env, python, interpreter, cuda,
                    tuple(gpus), ready, raw)
