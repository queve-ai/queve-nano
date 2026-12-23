import stat
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "init_env.py"


def run(path):
    subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True)
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line)


def test_generates_different_secrets_only_readable_by_the_owner(tmp_path):
    values = run(tmp_path / ".env")
    assert values["LITELLM_MASTER_KEY"].startswith("sk-")
    assert all(len(value) >= 32 for value in values.values())
    assert len(set(values.values())) == len(values)
    assert len(bytes.fromhex(values["CHAT_CREDS_KEY"])) == 32
    assert len(bytes.fromhex(values["CHAT_CREDS_IV"])) == 16
    assert run(tmp_path / "other.env") != values
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600


def test_keeps_what_exists_and_adds_what_is_missing(tmp_path):
    path = tmp_path / ".env"
    path.write_text("HTTP_PORT=9000\nLITELLM_MASTER_KEY=sk-mine", encoding="utf-8")
    values = run(path)
    assert values["HTTP_PORT"] == "9000"
    assert values["LITELLM_MASTER_KEY"] == "sk-mine"
    assert "POSTGRES_PASSWORD" in values
    assert run(path) == values
