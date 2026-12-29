"""What a computer that is going to be lent is told, with a Docker and a GPU that are not real."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
DOCKER = """#!/bin/sh
case "$*" in
  "info --format"*) echo / ;;
  info*) {info} ;;
  "compose version --short") echo {compose} ;;
  run*) {run} ;;
esac
"""
CARD = "NVIDIA RTX PRO 4000 Blackwell, 24467 MiB, 580.95.05, 12.0"
SMI = """#!/bin/sh
case "$*" in
  *memory.used*) echo "{used}" ;;
  *query-gpu*) echo "{card}" ;;
  *) echo "{busy}" ;;
esac
"""


def check(directory: Path, *arguments: str, smi: bool = True, **changes: str) -> tuple[int, str]:
    texts = {
        "info": ":",
        "compose": "2.40.0",
        "run": ":",
        "card": CARD,
        "busy": "",
        "ports": "",
        "used": "812 MiB",
    }
    texts |= changes
    programs = {
        "docker": DOCKER.format(**texts),
        "ss": f"#!/bin/sh\necho 'LISTEN 0 4096 {texts['ports']} 0.0.0.0:*'\n",
        "df": "#!/bin/sh\necho header\necho '/dev/a 1 1 500000000 1% /'\n",
        "curl": '#!/bin/sh\ncase "$*" in\n'
        f"  *:2376*) echo {texts.get('docker_port', '200')} ;;\n"
        f"  *) echo {texts.get('answer', '101')} ;;\nesac\n",
    }
    if smi:
        programs["nvidia-smi"] = SMI.format(**texts)
    for name, text in programs.items():
        (directory / name).write_text(text, encoding="utf-8")
        (directory / name).chmod(0o755)
    done = subprocess.run(
        ["/bin/sh", ROOT / "check-gpu.sh", *arguments],
        env={"PATH": f"{directory}:{os.environ['PATH']}"},
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    return done.returncode, done.stdout + done.stderr


def test_a_computer_that_is_ready(tmp_path: Path) -> None:
    code, said = check(tmp_path, "https://ai.example.org/")
    assert code == 0, said
    assert CARD in said
    assert "It reaches the platform, https://ai.example.org\n" in said
    assert "❌" not in said
    assert "⚠️" not in said
    assert "This computer can be lent.\n" in said


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"info": "echo 'permission denied' >&2; exit 1"}, "usermod -aG docker"),
        ({"info": "echo 'Cannot connect' >&2; exit 1"}, "systemctl start docker"),
        ({"run": "echo 'could not select device driver' >&2; exit 125"}, "Container Toolkit"),
        ({"ports": "0.0.0.0:2375"}, "does not ask for a certificate"),
        ({"ports": "0.0.0.0:2376"}, "does not ask for a certificate"),
        ({"answer": "000"}, "It does not reach"),
        ({"answer": "403"}, "does not allow WebSocket"),
    ],
)
def test_what_is_missing(tmp_path: Path, changes: dict[str, str], expected: str) -> None:
    code, said = check(tmp_path, "https://ai.example.org", **changes)
    assert code == 1
    assert expected in said
    assert "Not yet" in said


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"compose": "2.23.0"}, "and not 2.23.1 or later"),
        ({"card": "Tesla V100S-PCIE-32GB, 32768 MiB, 580.95.05, 7.0"}, "old GPU"),
        ({"busy": "4242"}, "using the GPU now: 812 MiB"),
        ({"card": "NVIDIA GB10, [N/A], 580.95.05, 12.1"}, "MiB, shared with the computer, 580"),
        ({"ports": "0.0.0.0:2376", "docker_port": "000"}, "which is right"),
    ],
)
def test_what_is_good_to_know(tmp_path: Path, changes: dict[str, str], expected: str) -> None:
    code, said = check(tmp_path, "https://ai.example.org", **changes)
    assert code == 0, said
    assert expected in said


def test_without_the_address(tmp_path: Path) -> None:
    assert "The connection has not been tried" in check(tmp_path)[1]
    assert check(tmp_path, "ai.example.org")[0] == 2
