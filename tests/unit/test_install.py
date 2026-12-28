"""The command that downloads the script and installs, with a download that is not real."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]
CURL = """#!/bin/sh
echo "$*" >> "$LOG"
cat > queve-nano <<'SCRIPT'
#!/bin/sh
read -r answer
echo "$PWD: $*: $answer"
SCRIPT
"""


def install(directory: Path, *command: str, answer: str = "") -> subprocess.CompletedProcess[str]:
    curl = directory / "bin" / "curl"
    curl.parent.mkdir(exist_ok=True)
    curl.write_text(CURL, encoding="utf-8")
    curl.chmod(0o755)
    path = f"{curl.parent}:{os.environ['PATH']}"
    return subprocess.run(
        command, cwd=directory, input=answer, capture_output=True, text=True, check=False,
        start_new_session=True, env={**os.environ, "PATH": path, "LOG": str(directory / "log")},
    )  # fmt: skip


def test_it_asks_in_the_terminal(tmp_path: Path) -> None:
    command = f"cat {ROOT}/install.sh | sh"
    done = install(tmp_path, "script", "-qec", command, "/dev/null", answer="yes\n")
    assert done.returncode == 0, done.stdout
    assert f"{tmp_path}/queve-nano: install: yes" in done.stdout
    assert "releases/latest/download/queve-nano" in (tmp_path / "log").read_text(encoding="utf-8")


def test_without_a_terminal_it_does_not_ask(tmp_path: Path) -> None:
    command = f"cat {ROOT}/install.sh | sh -s -- --deployment trial"
    done = install(tmp_path, "sh", "-c", command)
    assert done.stderr == ""
    assert f"{tmp_path}/queve-nano: install --deployment trial: \n" in done.stdout


def test_another_version(tmp_path: Path) -> None:
    install(tmp_path, "sh", "-c", f"cat {ROOT}/install.sh | QUEVE_NANO_VERSION=0.8.0 sh")
    assert "releases/download/v0.8.0/queve-nano" in (tmp_path / "log").read_text(encoding="utf-8")


def test_it_only_works_on_linux(tmp_path: Path) -> None:
    uname = tmp_path / "bin" / "uname"
    uname.parent.mkdir()
    uname.write_text("#!/bin/sh\necho Darwin\n", encoding="utf-8")
    uname.chmod(0o755)
    done = install(tmp_path, "sh", "-c", f"cat {ROOT}/install.sh | sh")
    assert done.returncode != 0
    assert "only works on Linux" in done.stderr
    assert not (tmp_path / "queve-nano").exists()


def test_it_does_not_touch_an_installation(tmp_path: Path) -> None:
    (tmp_path / "queve-nano").mkdir()
    (tmp_path / "queve-nano" / "compose.yaml").touch()
    done = install(tmp_path, "sh", "-c", f"cat {ROOT}/install.sh | sh")
    assert done.returncode != 0
    assert "already installed" in done.stderr
    assert not (tmp_path / "log").exists()


def test_it_uses_the_configuration_that_is_there(tmp_path: Path) -> None:
    (tmp_path / "queve-nano").mkdir()
    (tmp_path / "queve-nano" / ".env").write_text("EDITION=models-api\n", encoding="utf-8")
    done = install(tmp_path, "sh", "-c", f"cat {ROOT}/install.sh | sh")
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "queve-nano" / ".env").read_text(encoding="utf-8") == "EDITION=models-api\n"
