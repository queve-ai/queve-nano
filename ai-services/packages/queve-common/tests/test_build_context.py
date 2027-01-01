"""What enters the build context "common" of the images (.dockerignore of this package): the package, its
pyproject.toml and the dependencies of its extras "marking" and "watermark" with their sums, never the bytecode, the caches or the tests. A file of the working tree that is not in git (the bytecode
that a Python on the host writes carries the time of its source) would change the step that installs the package, and
the doubles of the models, the door, the worker and the rest would be built and recreated again at each scripts/up.sh
from another working tree."""

import re
import subprocess
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent


def patterns() -> list[str]:
    lines = (PACKAGE / ".dockerignore").read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def regex(pattern: str) -> re.Pattern:
    """A pattern of .dockerignore as Docker reads it (filepath.Match, with ** for any number of folders)."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out)


def excluded(path: str, rules: list[str]) -> bool:
    """The last rule that matches the path or one of its folders decides, as in Docker."""
    parts = path.split("/")
    prefixes = ["/".join(parts[:n]) for n in range(1, len(parts) + 1)]
    result = False
    for rule in rules:
        negated = rule.startswith("!")
        if any(regex(rule.lstrip("!")).fullmatch(p) for p in prefixes):
            result = not negated
    return result


def context(files: list[str]) -> set[str]:
    rules = patterns()
    return {f for f in files if not excluded(f, rules)}


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "."], cwd=PACKAGE, capture_output=True, text=True, check=True).stdout
    return out.split()


def test_only_the_package_and_its_project_enter():
    files = tracked()
    # The dependencies of the extras "marking" and "watermark" by their sums, which the images that mark install before
    # the package, and those of the stage that makes the tools of the watermark (docs/design/content-marking.md, 3).
    expected = {"pyproject.toml", "requirements-marking.txt", "requirements-watermark.txt",
                "requirements-watermark-build.txt"} | {f for f in files if f.startswith("queve_common/")}
    assert context(files) == expected


def test_what_the_host_leaves_in_the_folder_does_not_enter():
    junk = ["queve_common/__pycache__/__init__.cpython-313.pyc", "queve_common/engines/__pycache__/base.cpython-313.pyc",
            "queve_common/stray.pyc", ".pytest_cache/v/cache/nodeids", ".venv/bin/python", "build/lib/queve_common/x.py",
            "queve_common.egg-info/PKG-INFO", "tests/__pycache__/test_env.cpython-313.pyc", ".ruff_cache/x"]
    assert context(junk) == set()


def test_a_change_in_the_code_enters():
    assert context(["queve_common/new_module.py", "queve_common/engines/new.py"]) == {
        "queve_common/new_module.py", "queve_common/engines/new.py"}
