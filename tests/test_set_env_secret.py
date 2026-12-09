"""scripts/set_env_secret.ps1: hidden key, BOM-free git-ignored .env, other lines kept, the key never printed.

Runs the real script with PowerShell (pwsh in CI, Windows PowerShell locally) against a temporary git repository.
The fake key is built at run time and passed through an environment variable, never on a command line.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "set_env_secret.ps1"
SHELL = shutil.which("pwsh") or shutil.which("powershell")
FAKE_KEY = "-".join(["sk", "ant", "s18test"]) + "x" * 24

pytestmark = pytest.mark.skipif(SHELL is None or shutil.which("git") is None, reason="needs PowerShell and git")


def repo(tmp_path: Path, ignored: bool = True) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    if ignored:
        (tmp_path / ".gitignore").write_text(".env\n", encoding="utf-8")
    return tmp_path / ".env"


def run(env_path: Path, cap: str = "2.00", key: str = FAKE_KEY) -> subprocess.CompletedProcess:
    command = (
        "$k = ConvertTo-SecureString $env:S18_TEST_KEY -AsPlainText -Force; "
        f"& '{SCRIPT}' -Cap '{cap}' -EnvPath '{env_path}' -Key $k"
    )
    return subprocess.run(
        [SHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
        text=True,
        env={**os.environ, "S18_TEST_KEY": key},
        timeout=60,
    )


def test_writes_settings_keeps_other_lines_no_bom_key_never_printed(tmp_path):
    env = repo(tmp_path)
    env.write_bytes(b"\xef\xbb\xbfS18_PORT=19000\r\nANTHROPIC_API_KEY=old\r\n# a comment\r\nS18_SPEND_CAP_USD=9\r\n")
    r = run(env)
    assert r.returncode == 0, r.stderr
    raw = env.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" not in raw
    lines = raw.decode("utf-8").splitlines()
    assert lines[:4] == ["S18_PORT=19000", f"ANTHROPIC_API_KEY={FAKE_KEY}", "# a comment", "S18_SPEND_CAP_USD=2.00"]
    assert {"S18_PROVIDER_MODE=live", "AIP_PROVIDER_MODE=live", "AIP_SPEND_CAP_USD=2.00"} <= set(lines)
    assert sum(line.startswith("ANTHROPIC_API_KEY=") for line in lines) == 1
    assert FAKE_KEY not in r.stdout + r.stderr and "set (value hidden)" in r.stdout


def test_creates_the_file_when_missing(tmp_path):
    env = repo(tmp_path)
    assert run(env, cap="1.5").returncode == 0
    assert "S18_SPEND_CAP_USD=1.50" in env.read_text(encoding="utf-8").splitlines()


def test_refuses_when_env_is_not_git_ignored(tmp_path):
    env = repo(tmp_path, ignored=False)
    r = run(env)
    assert r.returncode != 0 and "not git-ignored" in r.stdout + r.stderr
    assert not env.exists()


@pytest.mark.parametrize("cap", ["11", "0", "abc"])
def test_refuses_a_cap_outside_the_stage_limit(tmp_path, cap):
    env = repo(tmp_path)
    r = run(env, cap=cap)
    assert r.returncode != 0 and "Cap must be" in r.stdout + r.stderr
    assert not env.exists()


def test_refuses_something_that_is_not_a_key_and_changes_nothing(tmp_path):
    env = repo(tmp_path)
    env.write_text("S18_PORT=19000\n", encoding="utf-8")
    r = run(env, key="not a key")
    assert r.returncode != 0 and "doesn't look like an Anthropic key" in r.stdout + r.stderr
    assert env.read_text(encoding="utf-8") == "S18_PORT=19000\n"
    assert "not a key" not in r.stdout + r.stderr
