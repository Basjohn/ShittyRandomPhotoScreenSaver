"""GODZIP Foundry's Linux RUN (WSL2 Debian): path and command mapping, the Linux LOGZIP series, and the RUN
switches it no longer offers (Linux_Guide.md section 10, Tooling.md section 9)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import godzip_foundry_core as core  # noqa: E402
import godzip_logzip_retention as retention  # noqa: E402

windows_only = pytest.mark.skipif(os.name != "nt", reason="a Linux RUN is launched from Windows through wsl.exe")


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (("init",), ("config", "user.email", "foundry@example.invalid"), ("config", "user.name", "Foundry")):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    (repo / "tracked.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "base"], check=True, capture_output=True)
    (repo / "main.py").write_text(
        "def parse_screensaver_args():\n"
        "    _filtered = {'--debug', '-d', '--fresh'}\n"
        "    return _filtered\n",
        encoding="utf-8",
    )
    return repo


def _add_run_script(repo: Path) -> None:
    script = repo / core.WSL_RUN_SCRIPT
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes((REPO_ROOT / core.WSL_RUN_SCRIPT).read_bytes())


def test_wsl_path_maps_drive_paths_only():
    assert core.wsl_path(r"F:\Programming\Apps\SRPSS") == "/mnt/f/Programming/Apps/SRPSS"
    assert core.wsl_path("C:/Users/x/") == "/mnt/c/Users/x"
    assert core.wsl_path("D:\\") == "/mnt/d"
    for bad in (r"\\server\share\repo", "/home/user/repo", "relative/repo"):
        with pytest.raises(core.GodzipError, match="drive-letter"):
            core.wsl_path(bad)


@windows_only
def test_linux_run_command_goes_through_wsl_with_the_gpu_route_and_linux_logs(tmp_path):
    repo = _repo(tmp_path)
    with pytest.raises(core.GodzipError, match=r"\.venv-linux is missing"):
        core.build_run_command(repo, "main.py", ["--debug"], linux=True)
    (repo / ".venv-linux").mkdir()
    (repo / ".venv-linux" / "pyvenv.cfg").write_text("version = 3.14\n", encoding="utf-8")
    with pytest.raises(core.GodzipError, match=r"wsl_run\.sh is missing"):
        core.build_run_command(repo, "main.py", ["--debug"], linux=True)
    _add_run_script(repo)
    linux_root = core.wsl_path(repo.resolve())

    command = core.build_run_command(repo, "main.py", ["-d", "--debug"], linux=True)

    assert command == (
        "wsl.exe", "-d", "Debian", "--cd", linux_root, "--exec", "/bin/sh", f"{linux_root}/scripts/linux/wsl_run.sh",
        "/usr/bin/env", "GALLIUM_DRIVER=d3d12", f"{linux_root}/.venv-linux/bin/python", "main.py", "--debug",
        f"--log-dir={linux_root}/logs/linux",
    )
    with pytest.raises(core.GodzipError, match="not accepted"):
        core.build_run_command(repo, "main.py", ["--vulkan"], linux=True)
    # Off, RUN stays on the Windows venv.
    python_exe = core.repo_venv_python(repo)
    python_exe.parent.mkdir(parents=True)
    python_exe.write_bytes(b"fixture")
    assert core.build_run_command(repo, "main.py", ["--debug"])[0] == str(python_exe)


@windows_only
def test_the_wsl_keyring_password_is_made_once_and_kept_sealed(tmp_path):
    seal = tmp_path / "seal" / "wsl_Debian_login_keyring.dpapi"

    first = core.wsl_keyring_password(seal)

    assert len(first) == 64 and int(first, 16) >= 0           # 256 random bits, hex: safe on any stdin
    assert core.wsl_keyring_password(seal) == first           # a sealed password is never replaced
    assert first.encode("ascii") not in seal.read_bytes()     # sealed by DPAPI, not stored
    assert not list(seal.parent.glob(".*.new"))
    other = tmp_path / "other.dpapi"
    assert core.wsl_keyring_password(other) != first
    seal.write_bytes(b"not a DPAPI blob")                     # control: a blob this user cannot open is reported
    with pytest.raises(core.GodzipError, match="no longer opens"):
        core.wsl_keyring_password(seal)


@windows_only
def test_the_users_seal_is_never_made_or_read_past_a_packaged_apps_private_copy(tmp_path, monkeypatch):
    # 8 Dec: an agent inside the Claude desktop app (a packaged app, whose AppData writes Windows keeps under
    # Packages/<family>/LocalCache) made the keyring with its private seal; every Foundry RUN after it was refused.
    local = tmp_path / "Local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    seal = core.wsl_keyring_seal_path()
    private = local / "Packages" / "Claude_test" / "LocalCache" / "Local" / seal.relative_to(local)
    private.parent.mkdir(parents=True)
    private.write_bytes(b"a packaged app's own seal")

    with pytest.raises(core.GodzipError, match="packaged app wrote") as refused:
        core.wsl_keyring_password()
    assert str(private) in str(refused.value)
    assert not seal.exists()
    # Control: without the private copy the user's seal is made once and kept.
    private.unlink()
    first = core.wsl_keyring_password()
    assert seal.exists() and core.wsl_keyring_password() == first


@windows_only
def test_a_redirected_first_write_never_becomes_the_seal(tmp_path, monkeypatch):
    local = tmp_path / "Local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    seal = core.wsl_keyring_seal_path()
    real = core._package_private_copies
    # The write lands in a packaged app's private store: only the new temporary file has a copy there.
    monkeypatch.setattr(core, "_package_private_copies",
                        lambda path: [Path("private")] if Path(path).name.endswith(".new") else real(path))

    with pytest.raises(core.GodzipError, match="runs inside a packaged app"):
        core.wsl_keyring_password()
    assert not seal.exists() and not list(seal.parent.glob(".*.new"))
    # An explicit seal (a test's) is never judged.
    assert len(core.wsl_keyring_password(tmp_path / "explicit.dpapi")) == 64


@windows_only
def test_a_linux_run_carries_the_keyring_password_in_its_environment_never_its_command(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    (repo / ".venv-linux").mkdir()
    (repo / ".venv-linux" / "pyvenv.cfg").write_text("version = 3.14\n", encoding="utf-8")
    _add_run_script(repo)
    seal = tmp_path / "seal.dpapi"
    monkeypatch.setattr(core, "wsl_keyring_seal_path", lambda: seal)
    monkeypatch.setenv("WSLENV", "KEEP/p:GODZIP_WSL_KEYRING")
    monkeypatch.delenv(core.WSL_KEYRING_ENV, raising=False)
    calls: list[tuple[list[str], dict]] = []

    class FakeProcess:
        pid = 7

    monkeypatch.setattr(core.subprocess, "Popen", lambda command, **kwargs: calls.append((list(command), kwargs))
                        or FakeProcess())

    for keep_open in (False, True):
        core.launch_run_command(repo, "main.py", ["--debug"], keep_console_open=keep_open, linux=True)
    password = core.wsl_keyring_password(seal)

    for command, kwargs in calls:
        env = kwargs["env"]
        assert env[core.WSL_KEYRING_ENV] == password
        assert env["WSLENV"].split(":") == ["KEEP/p", "GODZIP_WSL_KEYRING/u"]   # forwarded into WSL only, once
        assert not any(password in part for part in command)
    assert core.WSL_KEYRING_ENV not in os.environ                         # Foundry's own environment is untouched
    assert calls[1][0][:3] == ["cmd.exe", "/d", "/k"]
    # Windows RUNs never carry it.
    python_exe = core.repo_venv_python(repo)
    python_exe.parent.mkdir(parents=True)
    python_exe.write_bytes(b"fixture")
    core.launch_run_command(repo, "main.py", ["--debug"])
    assert "env" not in calls[-1][1]


def test_run_offers_the_filtered_switches_only(tmp_path):
    flags = core.discover_run_flags(_repo(tmp_path))
    assert flags == ("--debug", "--fresh")
    assert "--vulkan" not in core.RUN_FLAG_DESCRIPTIONS and "--devsteam" not in core.RUN_FLAG_DESCRIPTIONS


def test_the_backend_is_chosen_by_graphics_backend_not_a_run_switch():
    # The Qt Quick backend of a start is the Graphics Backend setting or ``--graphics-backend=<name>``.
    assert "graphics_backend_request()" in (REPO_ROOT / "rendering/quick/bootstrap.py").read_text(encoding="utf-8")


def test_linux_logzip_takes_logs_linux_with_its_own_prefixed_series(tmp_path):
    repo = _repo(tmp_path)
    (repo / "logs" / "linux").mkdir(parents=True)
    (repo / "logs" / "screensaver.log").write_text("windows\n", encoding="utf-8")
    (repo / "logs" / "linux" / "screensaver.log").write_text("linux\n", encoding="utf-8")
    (repo / "logs" / "linux" / "screensaver_perf.log").write_text("perf\n", encoding="utf-8")
    (repo / "logs" / "linux" / "godzip").mkdir()                          # the RUN's keyring verdict (wsl_run.sh)
    (repo / "logs" / "linux" / "godzip" / "godzip_wsl_run.log").write_text("helper exit 0\n", encoding="utf-8")
    (repo / "logs" / "godzip").mkdir()                                    # control: Windows logs take no subfolder
    (repo / "logs" / "godzip" / "stray.log").write_text("no\n", encoding="utf-8")
    head = core.git_head(repo)[:10]

    assert [p.name for p in core.collect_log_files(repo)] == ["screensaver.log"]
    with pytest.raises(core.GodzipError, match="no selection"):
        core.create_logzip(repo, ["screensaver.log"], linux=True)

    windows = retention.create_chest_logzip(repo)
    linux = [retention.create_chest_logzip(repo, linux=True) for _ in range(6)]

    assert windows.zip_path.name == f"logs{head}.zip"
    assert linux[0].zip_path.name == f"Linux_logs{head}.zip"
    assert linux[0].files == ("godzip_wsl_run.log", "screensaver.log", "screensaver_perf.log")
    chest = retention.logzip_chest(repo)
    kept = sorted(p.name for p in chest.iterdir())
    # Five Linux archives kept; the Windows series of the same HEAD is untouched.
    assert f"logs{head}.zip" in kept
    assert sum(name.startswith("Linux_logs") for name in kept) == 5
    assert linux[-1].zip_path.exists()
