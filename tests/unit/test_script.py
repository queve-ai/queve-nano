"""What the script checks before doing anything, with a Docker that is not real."""

import os
import re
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
    ("version", "said"), [("--now", "Write a version"), ("9.9.9", "does not exist")]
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


# It has an entry until somebody stops it, and reads whatever arrives, as the real one.
RUNNING = """#!/bin/sh
echo "docker $*" >> "$LOG"
case "$*" in
  "compose version --short") echo 2.24.0 ;;
  "compose ps --quiet caddy") grep -q "stop caddy" "$LOG" || echo entry ;;
  info*) ;;
  *) cat > /dev/null ;;
esac
"""


def installed(directory: Path, certificate: str) -> dict[str, str]:
    shutil.copy(ROOT / "queve-nano", directory)
    (directory / "compose.yaml").touch()
    options = f"RELEASE=test\nCERTIFICATE={certificate}\nBASE_URL=https://ai.example.org\n"
    (directory / ".env").write_text(options, encoding="utf-8")
    docker = directory / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(RUNNING, encoding="utf-8")
    docker.chmod(0o755)
    path = f"{docker.parent}:{os.environ['PATH']}"
    return {**os.environ, "PATH": path, "LOG": str(directory / "log")}


@pytest.mark.parametrize("certificate", ["files", "internal"])
def test_the_entry_is_replaced_the_last_one(tmp_path: Path, certificate: str) -> None:
    """And by itself: with the others, it stops until all of them have started."""
    environment = installed(tmp_path, certificate)
    subprocess.run([tmp_path / "queve-nano", "start"], env=environment, check=True, input="")
    done = (tmp_path / "log").read_text(encoding="utf-8").splitlines()
    assert "docker compose stop caddy" not in done
    entry = done.index("docker compose up --detach --wait --no-deps caddy")
    assert entry < done.index("docker compose up --detach --wait --remove-orphans")


@pytest.mark.parametrize(
    "command",
    ["start", "connect status", "connect --help", "disconnect https://ai.example.org"],
)
def test_the_rest_of_a_script_that_arrives_by_the_input(tmp_path: Path, command: str) -> None:
    environment = installed(tmp_path, "internal")
    script = f"{tmp_path}/queve-nano {command}\necho the rest\n"
    done = subprocess.run(
        ["/bin/bash", "-s"],
        env=environment,
        check=True,
        input=script,
        capture_output=True,
        text=True,
    )
    assert "the rest" in done.stdout


@pytest.mark.parametrize("command", ["uninstall", "upgrade", "restore", "start"])
def test_asking_for_help_changes_nothing(tmp_path: Path, command: str) -> None:
    environment = installed(tmp_path, "internal")
    done = subprocess.run(
        [tmp_path / "queve-nano", command, "--help"],
        env=environment, check=True, input="", capture_output=True, text=True,
    )  # fmt: skip
    assert "Usage:" in done.stdout
    log = (tmp_path / "log").read_text(encoding="utf-8")
    assert not {" up ", " down ", " run "} & set(re.findall(r" \w+ ", log))


@pytest.mark.parametrize("command", ["start", "upgrade", "uninstall"])
def test_two_commands_at_once(tmp_path: Path, command: str) -> None:
    environment = installed(tmp_path, "internal")
    with subprocess.Popen(
        ["/usr/bin/flock", tmp_path, "sh", "-c", "echo ready; read end"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as other:  # fmt: skip
        assert other.stdout
        other.stdout.readline()
        done = subprocess.run(
            [tmp_path / "queve-nano", command],
            env=environment, check=False, input="", capture_output=True, text=True,
        )  # fmt: skip
        other.communicate(b"\n")
    assert done.returncode == 1
    assert "Another command is changing this platform" in done.stderr
    log = (tmp_path / "log").read_text(encoding="utf-8")
    assert not {" up ", " down ", " run "} & set(re.findall(r" \w+ ", log))


def test_an_upgrade_goes_on_with_the_new_script(tmp_path: Path) -> None:
    """It takes the place of the one before, which had said that it was changing the platform."""
    environment = installed(tmp_path, "internal")
    script = f"exec 9< {tmp_path}; flock --nonblock 9; exec {tmp_path}/queve-nano start"
    subprocess.run(["/bin/bash", "-c", script], env=environment, check=True, input="", text=True)
