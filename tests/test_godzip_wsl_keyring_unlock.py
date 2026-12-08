"""GODZIP Foundry's WSL login-keyring unlock (``scripts/linux/wsl_keyring_unlock.py`` and ``wsl_run.sh``).

The helper runs against a real gnome-keyring on a test-owned private bus (``PrivateKeyring`` of
``test_linux_secret_service_real.py``; the operator's own bus and keyrings are never reached): it creates the login
collection the first time, unlocks it after a daemon restart, refuses a wrong password and leaves it locked, and the
password travels only inside an encrypted session. The run script hands the password to the helper's stdin and
never to the command it runs (Linux_Guide.md section 10).
"""
from __future__ import annotations

import os
import secrets
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts" / "linux" / "wsl_keyring_unlock.py"
RUN_SCRIPT = ROOT / "scripts" / "linux" / "wsl_run.sh"
LOGIN = "/org/freedesktop/secrets/collection/login"

posix_only = pytest.mark.skipif(os.name == "nt" or not shutil.which("sh"), reason="runs a POSIX sh script")
keyring_tools = pytest.mark.skipif(
    not sys.platform.startswith("linux")
    or not all(shutil.which(tool) for tool in ("gnome-keyring-daemon", "dbus-daemon", "dbus-monitor")),
    reason="needs Linux with gnome-keyring-daemon, dbus-daemon and dbus-monitor",
)


@pytest.fixture
def private_bus(tmp_path, monkeypatch):
    pytest.importorskip("secretstorage")
    from tests.test_linux_secret_service_real import PrivateKeyring

    bus = PrivateKeyring(tmp_path / "keyring")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus.address)
    try:
        bus.attach()
        yield bus
    finally:
        bus.close()


def _unlock(bus, password: bytes) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}  # no prompter anywhere
    env["DBUS_SESSION_BUS_ADDRESS"] = bus.address
    return subprocess.run([sys.executable, "-I", str(HELPER)], input=password, capture_output=True, timeout=60,
                          env=env)


@keyring_tools
def test_the_helper_creates_then_unlocks_the_login_keyring_and_refuses_a_wrong_password(private_bus):
    password = secrets.token_hex(32).encode("ascii")
    private_bus.start(unlock=False)
    assert private_bus.default_collection_state() == "absent"

    first = _unlock(private_bus, password)
    assert first.returncode == 0, first.stderr
    assert first.stdout.strip() == b"[GODZIP] WSL login keyring created"
    assert LOGIN in private_bus.collection_paths()
    assert private_bus.default_collection_state() == "unlocked"          # the default alias falls back to login
    assert _unlock(private_bus, password).stdout.strip() == b"[GODZIP] WSL login keyring already unlocked"

    private_bus.stop()
    private_bus.start(unlock=False)                                       # as after a WSL restart: locked again
    assert private_bus.default_collection_state() == "locked"
    wrong = _unlock(private_bus, secrets.token_hex(32).encode("ascii"))   # control: another password
    assert wrong.returncode == 1 and b"did not unlock" in wrong.stderr and not wrong.stdout
    assert private_bus.default_collection_state() == "locked"
    assert _unlock(private_bus, b"").returncode == 1                     # no password: nothing is sent

    right = _unlock(private_bus, password)
    assert right.returncode == 0, right.stderr
    assert right.stdout.strip() == b"[GODZIP] WSL login keyring unlocked"
    assert private_bus.default_collection_state() == "unlocked"

    calls = private_bus.calls()
    assert {"OpenSession", "CreateWithMasterPassword", "UnlockWithMasterPassword"} <= calls
    assert not calls & {"Unlock", "Prompt", "CreateCollection", "SetAlias"}
    for call in private_bus.method_calls("OpenSession"):
        assert '"plain"' not in call                                      # the encrypted (DH) session only
    assert password.decode("ascii") not in private_bus._log()


@posix_only
def test_the_run_script_feeds_the_helper_and_never_the_command(tmp_path):
    root = tmp_path / "checkout"
    script = root / "scripts" / "linux" / "wsl_run.sh"
    script.parent.mkdir(parents=True)
    script.write_bytes(RUN_SCRIPT.read_bytes())
    fake_python = root / ".venv-linux" / "bin" / "python"
    fake_python.parent.mkdir(parents=True)
    received = tmp_path / "received"
    fake_python.write_text(f'#!/bin/sh\necho "$@" > "{received}.args"\ncat > "{received}"\n', encoding="utf-8")
    fake_python.chmod(fake_python.stat().st_mode | stat.S_IXUSR)
    probe = 'echo "child=${GODZIP_WSL_KEYRING:-unset}"; exit 7'
    env = dict(os.environ, GODZIP_WSL_KEYRING="abc123")

    run = subprocess.run(["sh", str(script), "sh", "-c", probe], env=env, capture_output=True, timeout=30)

    assert run.returncode == 7                                            # the command's own exit status
    assert run.stdout.splitlines()[-1] == b"child=unset"
    assert received.read_bytes() == b"abc123"                             # on stdin, without a newline
    assert received.with_name("received.args").read_text().split() == [
        "-I", f"{root.resolve()}/scripts/linux/wsl_keyring_unlock.py"]
    # The verdict outlives the RUN's console: in logs/linux/godzip (SRPSS's fresh start clears only logs/linux's
    # own files), shown on the console too, never holding the password.
    verdict = root / "logs" / "linux" / "godzip" / "godzip_wsl_run.log"
    lines = verdict.read_text(encoding="utf-8").splitlines()
    assert lines[-1] == "helper exit 0" and len(lines) == 2              # the time, then the helper's exit status
    assert b"helper exit 0" in run.stdout and b"abc123" not in verdict.read_bytes()
    # Control: without the variable nothing is unlocked, no earlier verdict is left beside it, and the command runs.
    received.unlink()
    env.pop("GODZIP_WSL_KEYRING")
    assert subprocess.run(["sh", str(script), "true"], env=env, timeout=30).returncode == 0
    assert not received.exists() and not verdict.exists()
