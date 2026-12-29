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


def run_with_a_terminal(directory: Path, answers: str = "") -> tuple[str, str]:
    """What `install` says, and what it asks Docker for."""
    shutil.copy(ROOT / "queve-nano", directory)
    docker = directory / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(DOCKER.format(version="2.24.0"), encoding="utf-8")
    docker.chmod(0o755)
    log = directory / "log"
    environment = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}", "LOG": str(log)}
    done = subprocess.run(
        ["/usr/bin/script", "-qec", f"{directory}/queve-nano install", "/dev/null"],
        input=answers, env=environment, capture_output=True, text=True, check=False,
    )  # fmt: skip
    return done.stdout, log.read_text(encoding="utf-8") if log.exists() else ""


def test_a_trial_also_asks_for_the_edition(tmp_path: Path) -> None:
    _, asked = run_with_a_terminal(tmp_path, "y\nmodels-api\n")
    assert "--deployment trial --edition models-api" in asked


def test_with_a_configuration_it_does_not_ask(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("DEPLOYMENT=trial\nEDITION=models-api\n", encoding="utf-8")
    said, asked = run_with_a_terminal(tmp_path)
    assert "Install a trial?" not in said
    assert asked.strip().endswith(" init")


def test_it_does_not_install_twice(tmp_path: Path) -> None:
    for name in (".env", "compose.yaml"):
        (tmp_path / name).touch()
    said, asked = run_with_a_terminal(tmp_path)
    assert "already installed" in said
    assert not asked


@pytest.mark.parametrize(
    ("version", "said"), [("--help", "Write a version"), ("9.9.9", "does not exist")]
)
def test_an_upgrade_to_nothing_does_not_copy_anything(
    tmp_path: Path, version: str, said: str
) -> None:
    (tmp_path / ".env").write_text("DEPLOYMENT=trial\n")
    (tmp_path / "compose.yaml").write_text("services: {}\n")
    shutil.copy(ROOT / "queve-nano", tmp_path)
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(DOCKER.format(version="2.24.0"), encoding="utf-8")
    docker.chmod(0o755)
    log = tmp_path / "log"
    environment = {**os.environ, "PATH": f"{docker.parent}:{os.environ['PATH']}", "LOG": str(log)}
    done = subprocess.run(
        [tmp_path / "queve-nano", "upgrade", version],
        env=environment, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode != 0
    assert said in done.stderr
    asked = log.read_text(encoding="utf-8") if log.exists() else ""
    assert "exec" not in asked
    assert not (tmp_path / "backups").exists()
