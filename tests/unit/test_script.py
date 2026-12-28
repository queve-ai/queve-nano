"""What the script checks before doing anything, with a Docker that is not real."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
DOCKER = """#!/bin/sh
case "$*" in
  info*) ;;
  "compose version --short") echo {version} ;;
  *) echo "docker $*" >> "$LOG"; exit 1 ;;
esac
"""


@pytest.mark.parametrize(
    ("version", "accepted"),
    [("1.29.2", False), ("v2.9.0", False), ("2.23.3", False), ("2.24.0", True), ("5.8.1", True)],
)
def test_the_version_of_docker_compose(tmp_path: Path, version: str, *, accepted: bool) -> None:
    shutil.copy(ROOT / "queve-nano", tmp_path)
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(DOCKER.format(version=version), encoding="utf-8")
    docker.chmod(0o755)
    log = tmp_path / "log"
    environment = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}", "LOG": str(log)}
    done = subprocess.run(
        [tmp_path / "queve-nano", "install", "--deployment", "trial"],
        env=environment, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode != 0
    assert ("too old: use 2.24 or newer" in done.stderr) != accepted
    # Nothing has been started, nor written.
    assert log.exists() == accepted
    assert not (tmp_path / ".env").exists()


def test_a_trial_also_asks_for_the_edition(tmp_path: Path) -> None:
    shutil.copy(ROOT / "queve-nano", tmp_path)
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(DOCKER.format(version="2.24.0"), encoding="utf-8")
    docker.chmod(0o755)
    log = tmp_path / "log"
    environment = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}", "LOG": str(log)}
    subprocess.run(
        ["/usr/bin/script", "-qec", f"{tmp_path}/queve-nano install", "/dev/null"],
        input="y\nmodels-api\n", env=environment, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert "--deployment trial --edition models-api" in log.read_text(encoding="utf-8")
